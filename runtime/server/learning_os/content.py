"""Discover, validate and register learning content from learning/ into SQLite."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import ValidationError

from . import contracts as c
from . import render, requirements, review
from .db import dumps, rows, transaction, utcnow

MANIFEST = "manifest.yaml"
CURRICULUM = "curriculum.yaml"
# Static assets a sandboxed lesson may load from its own folder (besides declared artifacts).
ASSET_EXTENSIONS = {".css", ".js", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp3", ".ogg", ".wav", ".woff2"}
TEXT_EXTENSIONS = {".md", ".txt", ".py", ".js", ".ts", ".sh", ".ps1", ".yaml", ".yml", ".json", ".toml", ".ini",
                   ".cfg", ".conf", ".sql", ".html", ".css", ".csv", ".abc", ".dockerfile", ""}
HIDDEN_DIRS = {"solutions", "solution", ".private"}


@dataclass
class LessonContent:
    manifest: c.LessonManifest
    folder: Path
    assessments: c.AssessmentFile | None = None
    flashcards: c.FlashcardFile | None = None
    position: int = 0


@dataclass
class ContentTree:
    curriculum: c.Curriculum | None = None
    lessons: dict[str, LessonContent] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def report(self) -> dict:
        return {"ok": not self.errors, "errors": self.errors, "warnings": self.warnings,
                "lessons": len(self.lessons), "curriculum": self.curriculum.id if self.curriculum else None}


def content_hash(model) -> str:
    return hashlib.sha256(dumps(model.model_dump(mode="json")).encode()).hexdigest()


def _load(path: Path):
    text = path.read_text(encoding="utf-8")
    return json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)


def _parse(model, path: Path, root: Path, errors: list[str]):
    rel = path.relative_to(root).as_posix()
    try:
        return model.model_validate(_load(path))
    except FileNotFoundError:
        errors.append(f"{rel}: file not found")
    except (yaml.YAMLError, json.JSONDecodeError) as exc:
        errors.append(f"{rel}: cannot parse ({exc.__class__.__name__}: {exc})")
    except ValidationError as exc:
        for err in exc.errors():
            loc = ".".join(str(p) for p in err["loc"])
            errors.append(f"{rel}: {loc}: {err['msg']}")
    return None


def inside(base: Path, target: Path) -> bool:
    try:
        target.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def find_cycle(graph: dict[str, list[str]]) -> list[str] | None:
    """Return one dependency cycle as a list of ids, or None. Iterative DFS (white/grey/black)."""
    state: dict[str, int] = {}
    for start in graph:
        if state.get(start):
            continue
        stack = [(start, iter(graph.get(start, [])))]
        path = [start]
        state[start] = 1
        while stack:
            node, children = stack[-1]
            nxt = next(children, None)
            if nxt is None:
                state[node] = 2
                stack.pop()
                path.pop()
            elif state.get(nxt) == 1:
                return path[path.index(nxt):] + [nxt]
            elif not state.get(nxt) and nxt in graph:
                state[nxt] = 1
                stack.append((nxt, iter(graph.get(nxt, []))))
                path.append(nxt)
    return None


def load_tree(learning_dir: Path) -> ContentTree:
    tree = ContentTree()
    root = learning_dir.parent
    if not learning_dir.exists():
        tree.warnings.append("learning/ folder does not exist yet")
        return tree
    if (learning_dir / CURRICULUM).exists():
        tree.curriculum = _parse(c.Curriculum, learning_dir / CURRICULUM, root, tree.errors)

    manifests = sorted(p for p in learning_dir.rglob(MANIFEST) if len(p.relative_to(learning_dir).parts) <= 4)
    for index, path in enumerate(manifests):
        if any(part in HIDDEN_DIRS for part in path.parts):
            continue
        manifest = _parse(c.LessonManifest, path, root, tree.errors)
        if not manifest:
            continue
        rel = path.relative_to(root).as_posix()
        if manifest.id in tree.lessons:
            tree.errors.append(f"{rel}: duplicate lesson id '{manifest.id}'")
            continue
        lesson = LessonContent(manifest=manifest, folder=path.parent, position=index)
        for art in manifest.artifacts:
            target = path.parent / art.path
            if not inside(path.parent, target):
                tree.errors.append(f"{rel}: artifact '{art.path}' escapes the lesson folder")
                continue
            if not target.exists():
                tree.errors.append(f"{rel}: artifact '{art.path}' does not exist")
                continue
            if art.type == "assessment":
                if lesson.assessments:
                    tree.errors.append(f"{rel}: only one assessment file per lesson")
                lesson.assessments = _parse(c.AssessmentFile, target, root, tree.errors)
            elif art.type == "flashcards":
                lesson.flashcards = _parse(c.FlashcardFile, target, root, tree.errors)
            elif art.type in c.BROWSER_ARTIFACTS - {"interactive_lesson", "playground"} and not art.description:
                tree.warnings.append(f"{rel}: visual artifact '{art.path}' has no description (text alternative)")
        lesson_yaml = path.parent / "lesson.yaml"
        if lesson_yaml.is_file():
            item_ids = (
                {i.id for a in lesson.assessments.assessments for i in a.items}
                if lesson.assessments
                else None
            )
            _, r_errors = render.validate_lesson_document(lesson_yaml, item_ids)
            for re_msg in r_errors:
                tree.errors.append(f"{path.parent.relative_to(root).as_posix()}/{re_msg}")
        tree.lessons[manifest.id] = lesson

    _check_references(tree)
    return tree


def _check_references(tree: ContentTree) -> None:
    err, warn = tree.errors.append, tree.warnings.append
    cur = tree.curriculum
    concepts = {}
    if cur:
        for kind, items in (("module", cur.modules), ("concept", cur.concepts), ("goal", cur.goals)):
            seen = set()
            for item in items:
                if item.id in seen:
                    err(f"curriculum: duplicate {kind} id '{item.id}'")
                seen.add(item.id)
        concepts = {k.id: k for k in cur.concepts}
        modules = {m.id for m in cur.modules}
        for k in cur.concepts:
            for p in k.prerequisites:
                if p not in concepts:
                    err(f"curriculum: concept '{k.id}' prerequisite '{p}' is not a known concept")
            for r in k.related:
                if r.target not in concepts:
                    err(f"curriculum: concept '{k.id}' relates to unknown concept '{r.target}'")
            if k.module and k.module not in modules:
                err(f"curriculum: concept '{k.id}' refers to unknown module '{k.module}'")
        cycle = find_cycle({k.id: k.prerequisites for k in cur.concepts})
        if cycle:
            err("curriculum: concept prerequisites form a cycle: " + " -> ".join(cycle))
        # Traceability: a concept belongs in the plan through its module, its own `serves`, or by being a
        # prerequisite of a concept that does.
        traced = {k.id for k in cur.concepts if k.serves or (k.module and k.module in modules)}
        stack = list(traced)
        while stack:
            for p in concepts[stack.pop()].prerequisites:
                if p in concepts and p not in traced:
                    traced.add(p)
                    stack.append(p)
        for k in cur.concepts:
            if k.id not in traced:
                err(f"curriculum: concept '{k.id}' is not traceable: give it a module, `serves`, or make it a "
                    "prerequisite of a concept that is")
        for m in cur.modules:
            for lid in m.lessons:
                if lid not in tree.lessons:
                    err(f"curriculum: module '{m.id}' lists unknown lesson '{lid}'")
    elif tree.lessons:
        warn("learning/curriculum.yaml is missing; concepts are registered from lesson objectives only")

    objective_ids: dict[str, str] = {}
    assessment_ids: set[str] = set()
    card_ids: set[str] = set()
    for lid, lesson in tree.lessons.items():
        m = lesson.manifest
        for o in m.objectives:
            if o.id in objective_ids:
                err(f"lesson '{lid}': objective id '{o.id}' already used by lesson '{objective_ids[o.id]}'")
            objective_ids[o.id] = lid
            if cur and o.concept_id not in concepts:
                err(f"lesson '{lid}': objective '{o.id}' refers to unknown concept '{o.concept_id}'")
        for p in m.prerequisites:
            if p not in tree.lessons and p not in concepts:
                err(f"lesson '{lid}': prerequisite '{p}' is neither a lesson nor a concept")
        if cur and m.module and m.module not in {x.id for x in cur.modules}:
            err(f"lesson '{lid}': unknown module '{m.module}'")

    for lid, lesson in tree.lessons.items():
        af = lesson.assessments
        if af:
            rubrics = {}
            for r in af.rubrics:
                if r.id in rubrics:
                    err(f"lesson '{lid}': duplicate rubric id '{r.id}'")
                rubrics[r.id] = r
                if r.objective_id not in objective_ids:
                    err(f"lesson '{lid}': rubric '{r.id}' targets unknown objective '{r.objective_id}'")
            for a in af.assessments:
                if a.id in assessment_ids:
                    err(f"lesson '{lid}': duplicate assessment id '{a.id}'")
                assessment_ids.add(a.id)
                item_ids = set()
                for item in a.items:
                    if item.id in item_ids:
                        err(f"assessment '{a.id}': duplicate item id '{item.id}'")
                    item_ids.add(item.id)
                    if item.objective_id not in objective_ids:
                        err(f"assessment '{a.id}': item '{item.id}' targets unknown objective '{item.objective_id}'")
                    if item.rubric_id and item.rubric_id not in rubrics:
                        err(f"assessment '{a.id}': item '{item.id}' uses unknown rubric '{item.rubric_id}'")
        if lesson.flashcards:
            for card in lesson.flashcards.cards:
                if card.id in card_ids:
                    err(f"lesson '{lid}': duplicate flashcard id '{card.id}'")
                card_ids.add(card.id)
                if card.objective_id and card.objective_id not in objective_ids:
                    err(f"lesson '{lid}': flashcard '{card.id}' targets unknown objective '{card.objective_id}'")

    lesson_graph = {lid: [p for p in l.manifest.prerequisites if p in tree.lessons] for lid, l in tree.lessons.items()}
    cycle = find_cycle(lesson_graph)
    if cycle:
        err("lesson prerequisites form a cycle: " + " -> ".join(cycle))


def fingerprint(learning_dir: Path) -> str:
    """Cheap change detector: names, sizes and mtimes of contract files."""
    if not learning_dir.exists():
        return "absent"
    parts = []
    for p in sorted(learning_dir.rglob("*")):
        if p.is_file() and (p.name in (MANIFEST, CURRICULUM) or p.suffix == ".json"):
            st = p.stat()
            parts.append(f"{p.as_posix()}:{st.st_size}:{st.st_mtime_ns}")
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def sync(conn, learning_dir: Path) -> dict:
    """Validate the tree and register it. Versioned records are never rewritten in place."""
    tree = load_tree(learning_dir)
    now = utcnow()
    root = learning_dir.parent
    with transaction(conn):
        if tree.curriculum:
            cur = tree.curriculum
            conn.execute("DELETE FROM modules")
            for pos, m in enumerate(cur.modules):
                conn.execute("INSERT INTO modules VALUES (?,?,?,?)", (m.id, m.title, m.description, pos))
            conn.execute("DELETE FROM concept_relationships")
            for k in cur.concepts:
                conn.execute(
                    "INSERT INTO concepts VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,"
                    " module_id=excluded.module_id, definition=excluded.definition, description=excluded.description",
                    (k.id, k.title, k.module, k.definition, k.description))
                for p in k.prerequisites:
                    conn.execute("INSERT OR IGNORE INTO concept_relationships VALUES (?,?,?)", (k.id, p, "prerequisite"))
                for r in k.related:
                    conn.execute("INSERT OR IGNORE INTO concept_relationships VALUES (?,?,?)", (k.id, r.target, r.type))

        lesson_module = {}
        if tree.curriculum:
            for m in tree.curriculum.modules:
                for lid in m.lessons:
                    lesson_module[lid] = m.id
        order = {lid: i for i, lid in enumerate(lid for m in (tree.curriculum.modules if tree.curriculum else [])
                                                 for lid in m.lessons)}
        conn.execute("UPDATE lessons SET active = 0")
        for lid, lesson in tree.lessons.items():
            m = lesson.manifest
            h = content_hash(m)
            known = conn.execute("SELECT content_hash FROM lesson_versions WHERE lesson_id=? AND version=?",
                                 (lid, m.version)).fetchone()
            if known and known[0] != h:
                tree.errors.append(f"lesson '{lid}': manifest changed but version {m.version} is already registered "
                                   f"with different content; bump 'version' so past evidence keeps its meaning")
                conn.execute("UPDATE lessons SET active = 1 WHERE id = ?", (lid,))
                continue
            path = lesson.folder.relative_to(root).as_posix()
            module = m.module or lesson_module.get(lid)
            conn.execute(
                "INSERT INTO lessons VALUES (?,?,?,?,?,?,1,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,"
                " module_id=excluded.module_id, path=excluded.path, current_version=excluded.current_version,"
                " position=excluded.position, active=1, updated_at=excluded.updated_at",
                (lid, m.title, module, path, m.version, order.get(lid, 1000 + lesson.position), now, now))
            if not known:
                conn.execute("INSERT INTO lesson_versions VALUES (?,?,?,?,?)",
                             (lid, m.version, h, dumps(m.model_dump(mode="json")), now))
            for o in m.objectives:
                if not tree.curriculum:
                    conn.execute("INSERT OR IGNORE INTO concepts (id, title) VALUES (?, ?)", (o.concept_id, o.concept_id))
                conn.execute(
                    "INSERT INTO objectives VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET lesson_id=excluded.lesson_id,"
                    " concept_id=excluded.concept_id, bloom=excluded.bloom, knowledge_type=excluded.knowledge_type,"
                    " description=excluded.description",
                    (o.id, lid, o.concept_id, o.bloom, o.knowledge_type, o.description))
            if lesson.assessments:
                rubrics = {r.id: r for r in lesson.assessments.rubrics}
                for a in lesson.assessments.assessments:
                    # Snapshot includes the rubrics the items use, so an evaluation can cite the exact version.
                    used = sorted({i.rubric_id for i in a.items if i.rubric_id})
                    definition = {"assessment": a.model_dump(mode="json"),
                                  "rubrics": {rid: rubrics[rid].model_dump(mode="json") for rid in used if rid in rubrics}}
                    ah = hashlib.sha256(dumps(definition).encode()).hexdigest()
                    known_a = conn.execute("SELECT content_hash FROM assessment_versions WHERE assessment_id=? AND version=?",
                                           (a.id, a.version)).fetchone()
                    if known_a and known_a[0] != ah:
                        tree.errors.append(f"assessment '{a.id}': changed but version {a.version} is already registered;"
                                           f" bump 'version' (old attempts stay linked to the old definition)")
                        continue
                    conn.execute(
                        "INSERT INTO assessments VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET lesson_id=excluded.lesson_id,"
                        " title=excluded.title, mode=excluded.mode, current_version=excluded.current_version",
                        (a.id, lid, a.title, a.mode, a.version))
                    if not known_a:
                        conn.execute("INSERT INTO assessment_versions VALUES (?,?,?,?,?)",
                                     (a.id, a.version, ah, dumps(definition), now))
            if lesson.flashcards:
                review.register_flashcards(conn, lid, lesson.flashcards.cards)
    trace_errors, trace_warnings = requirements.trace_check(requirements.current(conn), tree.curriculum)
    tree.errors += trace_errors
    tree.warnings += trace_warnings
    return tree.report()


# ---------------------------------------------------------------- read helpers

def assessment_definition(conn, assessment_id: str, version: int | None = None) -> dict | None:
    if version is None:
        r = conn.execute("SELECT current_version FROM assessments WHERE id=?", (assessment_id,)).fetchone()
        if not r:
            return None
        version = r[0]
    r = conn.execute("SELECT definition_json FROM assessment_versions WHERE assessment_id=? AND version=?",
                     (assessment_id, version)).fetchone()
    if not r:
        return None
    d = json.loads(r[0])
    d["version"] = version
    return d


def find_item(conn, lesson_id: str | None, question_id: str, assessment_id: str | None = None):
    """Locate an item by id: explicit assessment first, else any current assessment of the lesson."""
    if assessment_id and lesson_id:
        # A lesson's session may only use that lesson's assessments (same rule as start_attempt).
        owner = conn.execute("SELECT lesson_id FROM assessments WHERE id=?", (assessment_id,)).fetchone()
        if not owner or owner[0] != lesson_id:
            return None, None
    candidates = [assessment_id] if assessment_id else [
        r["id"] for r in rows(conn.execute("SELECT id FROM assessments WHERE lesson_id=? ORDER BY id", (lesson_id,)))]
    for aid in candidates:
        d = assessment_definition(conn, aid)
        if not d:
            continue
        for item in d["assessment"]["items"]:
            if item["id"] == question_id:
                return d, item
    return None, None


def public_assessment(definition: dict) -> dict:
    """Learner-facing view: no answers, explanations, hint text, feedback maps or rubric alternatives."""
    a = definition["assessment"]
    items = [{
        "id": i["id"], "type": i["type"], "objective_id": i["objective_id"], "prompt": i["prompt"],
        "choices": i.get("choices", []), "hint_count": len(i.get("hints", [])), "has_explanation": bool(i.get("explanation")),
        "rubric_id": i.get("rubric_id"), "transfer": i.get("transfer", False),
    } for i in a["items"]]
    rubrics = {rid: {"id": r["id"], "version": r["version"], "objective_id": r["objective_id"],
                     "expected_evidence": r["expected_evidence"], "criteria": r["criteria"],
                     "independence_requirements": r.get("independence_requirements", "")}
               for rid, r in definition.get("rubrics", {}).items()}
    return {"id": a["id"], "version": definition["version"], "title": a["title"], "mode": a["mode"],
            "description": a.get("description", ""), "instructions": a.get("instructions", ""),
            "success_criteria": a.get("success_criteria", []), "items": items, "rubrics": rubrics}


def lesson_folder(ws_root: Path, conn, lesson_id: str) -> Path | None:
    r = conn.execute("SELECT path FROM lessons WHERE id=?", (lesson_id,)).fetchone()
    if not r:
        return None
    folder = (ws_root / r[0]).resolve()
    return folder if inside(ws_root / "learning", folder) else None


def lesson_manifest(conn, lesson_id: str, version: int | None = None) -> dict | None:
    q = ("SELECT manifest_json FROM lesson_versions WHERE lesson_id=? AND version=COALESCE(?, "
         "(SELECT current_version FROM lessons WHERE id=?))")
    r = conn.execute(q, (lesson_id, version, lesson_id)).fetchone()
    return json.loads(r[0]) if r else None


def resolve_artifact(ws_root: Path, conn, lesson_id: str, rel_path: str) -> Path | None:
    """Map a requested lesson file to disk, or None if it is not a browser-loadable artifact."""
    folder = lesson_folder(ws_root, conn, lesson_id)
    manifest = lesson_manifest(conn, lesson_id)
    if not folder or not manifest or "\\" in rel_path or "\x00" in rel_path:
        return None
    target = (folder / rel_path).resolve()
    if not inside(folder, target) or not target.is_file():
        return None
    rel = target.relative_to(folder).as_posix()
    if any(part.lower() in HIDDEN_DIRS or part.startswith(".") for part in rel.split("/")):
        return None
    declared_hidden, declared_browser = [], []
    for art in manifest["artifacts"]:
        (declared_browser if art["type"] in c.BROWSER_ARTIFACTS else declared_hidden).append(art["path"].rstrip("/"))
    if any(rel == p or rel.startswith(p + "/") for p in declared_hidden):
        return None
    if any(rel == p or rel.startswith(p + "/") for p in declared_browser):
        return target
    return target if target.suffix.lower() in ASSET_EXTENSIONS else None


def practice_files(ws_root: Path, conn, lesson_id: str) -> list[dict]:
    """Learner-visible practice material (text only, solutions excluded). Never executed."""
    folder = lesson_folder(ws_root, conn, lesson_id)
    manifest = lesson_manifest(conn, lesson_id)
    if not folder or not manifest:
        return []
    out = []
    for art in manifest["artifacts"]:
        if art["type"] != "practice":
            continue
        base = (folder / art["path"]).resolve()
        if not inside(folder, base):
            continue
        files = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file())
        for p in files:
            rel = p.relative_to(folder).as_posix()
            if any(part.lower() in HIDDEN_DIRS or part.startswith(".") for part in rel.split("/")):
                continue
            if p.suffix.lower() not in TEXT_EXTENSIONS or p.stat().st_size > 200_000:
                out.append({"path": rel, "content": None, "note": "binary or large file: open it from the workspace"})
                continue
            out.append({"path": rel, "content": p.read_text(encoding="utf-8", errors="replace")})
    return out
