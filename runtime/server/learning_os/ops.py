"""Workspace operations: open/init, learner profile, backup/restore, export, deletion, upgrade, adapters."""
from __future__ import annotations

import csv
import io
import json
import re
import shutil
import sqlite3
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import __version__
from .config import Workspace, load_workspace
from .content import fingerprint, inside, load_tree, sync
from .db import connect, dumps, integrity_check, migrate, new_id, row, rows, schema_version, transaction, utcnow

LEARNER_TABLES = [  # child tables first (foreign keys)
    "misconception_observations", "review_logs", "recommendations", "strategy_notes", "objective_mastery",
    "review_items", "misconceptions", "evaluations", "hints", "responses", "attempts", "events", "sessions",
    "learning_requirements", "learning_goals", "learner",
]
EXPORT_TABLES = ["learner", "learning_goals", "learning_requirements", "sessions", "events", "attempts", "responses", "hints", "evaluations",
                 "objective_mastery", "misconceptions", "misconception_observations", "review_items", "review_logs",
                 "recommendations", "strategy_notes", "lessons", "lesson_versions", "objectives", "assessments",
                 "assessment_versions", "concepts", "concept_relationships", "modules"]
_last_fingerprint: dict[str, str] = {}


def open_workspace(root: Path | None = None, force_sync: bool = False) -> tuple[Workspace, sqlite3.Connection, dict | None]:
    """Open the database, apply migrations, and (re)register content when files changed."""
    ws = load_workspace(root)
    conn = connect(ws.db_path)
    migrate(conn)
    report = maybe_sync(ws, conn, force_sync)
    return ws, conn, report


def maybe_sync(ws: Workspace, conn, force: bool = False) -> dict | None:
    fp = fingerprint(ws.learning_dir)
    key = str(ws.db_path)
    if force or _last_fingerprint.get(key) != fp:
        report = sync(conn, ws.learning_dir)
        _last_fingerprint[key] = fp
        _last_fingerprint[key + ":report"] = dumps(report)
        return report
    return json.loads(_last_fingerprint.get(key + ":report", "null"))


# ---------------------------------------------------------------- init & learner

STARTER_CONFIG = {
    "schema_version": 1,
    "framework_version": __version__,
    "domain": {"name": "", "description": ""},
    "runtime": {"host": "127.0.0.1", "port": 8765},
    "evaluation": {"mode": "manual", "note": "Pending open-ended evaluations are processed when you ask your agent."},
}


def init_workspace(root: Path, profile: dict) -> dict:
    """Create or update the workspace configuration and learner profile. Idempotent; never deletes evidence."""
    root.mkdir(parents=True, exist_ok=True)
    cfg_path = root / "learning.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else json.loads(json.dumps(STARTER_CONFIG))
    if profile.get("domain"):
        cfg.setdefault("domain", {})["name"] = profile["domain"]
    if profile.get("domain_description"):
        cfg.setdefault("domain", {})["description"] = profile["domain_description"]
    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")
    (root / "learning").mkdir(exist_ok=True)
    roadmap = root / "learning" / "ROADMAP.md"
    if not roadmap.exists():
        roadmap.write_text("# Roadmap\n\nYour learning agent writes the plan for this domain here after diagnosing "
                           "your goals and prior knowledge.\n", encoding="utf-8")
    ws, conn, _ = open_workspace(root, force_sync=True)
    update_learner(conn, profile)
    from .insights import write_memory_files
    write_memory_files(conn, ws)
    conn.close()
    return {"workspace": str(root), "domain": cfg["domain"]["name"]}


LEARNER_FIELDS = {"display_name": "display_name", "language": "language", "weekly_minutes": "weekly_minutes",
                  "prior_knowledge": "prior_knowledge", "intended_outcomes": "intended_outcomes",
                  "constraints": "constraints_text"}


def update_learner(conn, data: dict) -> dict:
    now = utcnow()
    with transaction(conn):
        if not conn.execute("SELECT 1 FROM learner WHERE id=1").fetchone():
            conn.execute("INSERT INTO learner (id, created_at, updated_at) VALUES (1, ?, ?)", (now, now))
        for key, column in LEARNER_FIELDS.items():
            if key in data and data[key] is not None:
                value = data[key]
                if key == "weekly_minutes":
                    value = int(value)
                    if not 0 <= value <= 10080:
                        raise ValueError("weekly_minutes must be between 0 and 10080")
                elif not isinstance(value, str) or len(value) > 5000:
                    raise ValueError(f"{key} must be text (max 5000 characters)")
                conn.execute(f"UPDATE learner SET {column}=?, updated_at=? WHERE id=1", (value, now))
        if "preferences" in data:
            if not isinstance(data["preferences"], dict) or len(dumps(data["preferences"])) > 10000:
                raise ValueError("preferences must be an object (max 10 KB)")
            current = json.loads(conn.execute("SELECT preferences_json FROM learner WHERE id=1").fetchone()[0])
            current.update(data["preferences"])
            conn.execute("UPDATE learner SET preferences_json=?, updated_at=? WHERE id=1", (dumps(current), now))
        for g in data.get("goals", []):
            g = {"description": g} if isinstance(g, str) else g
            gid = g.get("id") or re.sub(r"[^a-z0-9]+", "-", g["description"].lower()).strip("-")[:60] or new_id("goal")
            conn.execute("INSERT INTO learning_goals VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET"
                         " description=excluded.description, target_bloom=excluded.target_bloom, status=excluded.status,"
                         " updated_at=excluded.updated_at",
                         (gid, g["description"], g.get("target_bloom"), g.get("status", "active"), now, now))
    from .insights import learner
    return learner(conn)


# ---------------------------------------------------------------- knowledge

def knowledge(ws: Workspace, conn) -> dict:
    tree = load_tree(ws.learning_dir)
    notes, sources = [], []
    for lid, lesson in tree.lessons.items():
        for art in lesson.manifest.artifacts:
            if art.type == "notes":
                path = lesson.folder / art.path
                if inside(lesson.folder, path) and path.is_file() and path.stat().st_size < 500_000:
                    notes.append({"lesson_id": lid, "title": art.title or lesson.manifest.title, "path": art.path,
                                  "markdown": path.read_text(encoding="utf-8")})
        for s in lesson.manifest.sources:
            sources.append({"lesson_id": lid, **s.model_dump(exclude_none=True)})
    from .learning import list_misconceptions
    return {
        "concepts": rows(conn.execute("SELECT * FROM concepts ORDER BY title")),
        "relationships": rows(conn.execute("SELECT * FROM concept_relationships")),
        "notes": notes, "sources": sources,
        "misconceptions": [{k: m[k] for k in ("id", "concept_id", "description", "correction", "status", "severity",
                                              "first_observed_at", "last_observed_at")} for m in list_misconceptions(conn)],
    }


# ---------------------------------------------------------------- backup / restore

BACKUP_NAME = re.compile(r"^learning-\d{8}T\d{6}(\d{3})?Z(-[a-z0-9-]+)?\.db$")


def backup(ws: Workspace, conn, label: str = "") -> dict:
    """Consistent online copy via SQLite's backup API (safe with WAL; never copies the live file)."""
    ws.backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")[:-3] + "Z"
    label = re.sub(r"[^a-z0-9-]+", "-", label.lower()).strip("-")[:30]
    dest = ws.backups_dir / f"learning-{stamp}{'-' + label if label else ''}.db"
    target = sqlite3.connect(dest)
    try:
        conn.backup(target)
        problems = integrity_check(target)
    finally:
        target.close()
    if problems:
        dest.unlink(missing_ok=True)
        raise RuntimeError("backup failed integrity check: " + "; ".join(problems[:3]))
    return {"name": dest.name, "size": dest.stat().st_size, "path": str(dest)}


def list_backups(ws: Workspace) -> list[dict]:
    if not ws.backups_dir.exists():
        return []
    return [{"name": p.name, "size": p.stat().st_size,
             "created_at": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat()}
            for p in sorted(ws.backups_dir.glob("learning-*.db"), reverse=True)]


def restore(ws: Workspace, conn, source: Path) -> dict:
    """Verify the backup, snapshot the current state, then copy the backup into the live database."""
    if not source.is_file():
        raise FileNotFoundError(f"backup not found: {source}")
    src = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)
    try:
        problems = integrity_check(src)
        version = schema_version(src)
        if problems:
            raise RuntimeError("backup is damaged: " + "; ".join(problems[:3]))
        from .db import available_migrations
        if version > max(n for n, _, _ in available_migrations()):
            raise RuntimeError("backup comes from a newer Learning OS version; upgrade the framework first")
        safety = backup(ws, conn, "pre-restore")
        src.backup(conn)
    finally:
        src.close()
    migrate(conn)  # bring an older backup up to the current schema
    _last_fingerprint.pop(str(ws.db_path), None)
    sync(conn, ws.learning_dir)
    return {"restored_from": source.name, "safety_backup": safety["name"], "schema_version": schema_version(conn)}


def backup_path(ws: Workspace, name: str) -> Path:
    if not BACKUP_NAME.match(name):
        raise ValueError("invalid backup name")
    return ws.backups_dir / name


# ---------------------------------------------------------------- export & deletion

def export_zip(ws: Workspace, conn) -> bytes:
    """Everything the learner owns, in open formats: JSON, JSONL, CSV and Markdown."""
    from .insights import render_context_md, context, render_profile_md, render_progress_md
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        data = {t: rows(conn.execute(f"SELECT * FROM {t}")) for t in EXPORT_TABLES}
        z.writestr("learning-data.json", json.dumps({"exported_at": utcnow(), "framework_version": __version__,
                                                     "schema_version": schema_version(conn), "tables": data},
                                                    ensure_ascii=False, indent=1))
        z.writestr("events.jsonl", "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in data["events"]))
        for t in ("evaluations", "objective_mastery", "review_logs", "misconceptions", "responses"):
            out = io.StringIO()
            if data[t]:
                w = csv.DictWriter(out, fieldnames=list(data[t][0].keys()))
                w.writeheader()
                w.writerows(data[t])
            z.writestr(f"{t}.csv", out.getvalue())
        z.writestr("PROFILE.md", render_profile_md(conn, ws))
        z.writestr("PROGRESS.md", render_progress_md(conn))
        z.writestr("CONTEXT.md", render_context_md(context(conn, ws)))
        z.writestr("README.txt", "Learning OS export. learning-data.json holds every table; events.jsonl is the raw "
                                 "evidence log; CSV files are for spreadsheets; Markdown files are readable summaries.\n")
    return buf.getvalue()


def delete_learner_data(ws: Workspace, conn, include_backups: bool = False) -> dict:
    """Erase personal learning records (keeps learning content and the workspace config)."""
    with transaction(conn):
        counts = {t: conn.execute(f"DELETE FROM {t}").rowcount for t in LEARNER_TABLES}
        conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('misconception_observations','recommendations','strategy_notes')")
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.execute("VACUUM")  # rewrite the file so deleted pages do not linger
    for name in ("CONTEXT.md", "PROFILE.md", "PROGRESS.md", "REQUIREMENTS.md"):
        (ws.memory_dir / name).unlink(missing_ok=True)
    removed = 0
    if include_backups and ws.backups_dir.exists():
        for p in ws.backups_dir.glob("learning-*.db"):
            p.unlink()
            removed += 1
    _last_fingerprint.pop(str(ws.db_path), None)
    sync(conn, ws.learning_dir)  # re-register flashcards as unstudied items
    return {"deleted_rows": counts, "backups_removed": removed}


def add_strategy(conn, note: str, evidence: list[str]) -> None:
    if not evidence:
        raise ValueError("a strategy note needs evidence ids (do not infer preferences from nothing)")
    with transaction(conn):
        conn.execute("INSERT INTO strategy_notes (note, evidence_refs_json, created_at) VALUES (?,?,?)",
                     (note, dumps(evidence), utcnow()))


# ---------------------------------------------------------------- upgrade & adapters

FRAMEWORK_PATHS = ["runtime/server", "runtime/portal", "runtime/sdk", "runtime/tests", "runtime/examples", "skills",
                   "docs", "AGENTS.md", "CLAUDE.md", "PEDAGOGY.md", "DESIGN.md", "ARCHITECTURE.md", "README.md",
                   "bootstrap.py", "package.json", "package-lock.json"]
NEVER_TOUCH = ["learning", "memory", "learning.yaml"]
SKIP = shutil.ignore_patterns("node_modules", ".venv", "__pycache__", "dist", "*.pyc", ".pytest_cache", "test-results",
                              "playwright-report")


def upgrade(dst: Path, src: Path, dry_run: bool = False) -> dict:
    """Apply a newer starter's framework files to this workspace. Learner state and content are untouched;
    replaced files are kept under memory/backups/upgrade-<time>/ so local edits are recoverable."""
    src, dst = src.resolve(), dst.resolve()
    if not (src / "runtime/server/learning_os/__init__.py").exists():
        raise ValueError(f"{src} does not look like a Learning OS Starter checkout")
    if src == dst:
        raise ValueError("source and destination are the same folder")
    new_version = re.search(r'__version__ = "([^"]+)"', (src / "runtime/server/learning_os/__init__.py").read_text()).group(1)
    plan = [p for p in FRAMEWORK_PATHS if (src / p).exists()]
    result = {"from_version": __version__, "to_version": new_version, "paths": plan, "untouched": NEVER_TOUCH}
    if dry_run:
        return result
    ws = load_workspace(dst)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    keep = ws.backups_dir / f"upgrade-{stamp}"
    if ws.db_path.exists():
        conn = connect(ws.db_path)
        result["db_backup"] = backup(ws, conn, "pre-upgrade")["name"]
        conn.close()
    for p in plan:
        s, d = src / p, dst / p
        if d.exists():
            (keep / p).parent.mkdir(parents=True, exist_ok=True)
            if d.is_dir():
                shutil.copytree(d, keep / p, ignore=SKIP)
                for child in d.iterdir():  # keep local-only build folders (node_modules, .venv) in place
                    if child.name in ("node_modules", ".venv", "dist"):
                        continue
                    shutil.rmtree(child) if child.is_dir() else child.unlink()
            else:
                shutil.copy2(d, keep / p)
        if s.is_dir():
            shutil.copytree(s, d, ignore=SKIP, dirs_exist_ok=True)
        else:
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, d)
    cfg_path = dst / "learning.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    cfg["framework_version"] = new_version
    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")
    result["replaced_copies"] = str(keep)
    result["adapters"] = sync_adapters(dst)
    result["note"] = "Reinstall dependencies and rebuild (python bootstrap.py), then run 'los doctor'."
    return result


STUB = """---
name: {name}
description: {description}
---

<!-- Generated by `los adapters sync` from skills/{name}/SKILL.md. Do not edit here. -->

This is a discovery stub. The canonical instructions for this skill live in
`skills/{name}/SKILL.md` at the repository root. Read that file now and follow it exactly.
"""
ADAPTER_DIRS = [".claude/skills", ".agents/skills"]


def _frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise ValueError(f"{path}: missing YAML frontmatter")
    meta = yaml.safe_load(m.group(1))
    if not meta.get("name") or not meta.get("description"):
        raise ValueError(f"{path}: frontmatter needs name and description")
    if meta["name"] != path.parent.name:
        raise ValueError(f"{path}: name must match its folder")
    if len(meta["description"]) > 1024:
        raise ValueError(f"{path}: description longer than 1024 characters")
    return meta


def expected_adapters(root: Path) -> dict[Path, str]:
    out = {}
    for skill in sorted((root / "skills").glob("*/SKILL.md")):
        meta = _frontmatter(skill)
        desc = json.dumps(meta["description"], ensure_ascii=False)  # JSON string is valid YAML, safely quoted
        for d in ADAPTER_DIRS:
            out[root / d / meta["name"] / "SKILL.md"] = STUB.format(name=meta["name"], description=desc)
    return out


def sync_adapters(root: Path) -> list[str]:
    written = []
    for path, content in expected_adapters(root).items():
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            written.append(path.relative_to(root).as_posix())
    return written


def check_adapters(root: Path) -> list[str]:
    problems = []
    expected = expected_adapters(root)
    for path, content in expected.items():
        if not path.exists():
            problems.append(f"missing {path.relative_to(root).as_posix()}")
        elif path.read_text(encoding="utf-8") != content:
            problems.append(f"out of date {path.relative_to(root).as_posix()}")
    for d in ADAPTER_DIRS:
        for p in (root / d).glob("*/SKILL.md"):
            if p not in expected:
                problems.append(f"orphan {p.relative_to(root).as_posix()}")
    return problems


def doctor(ws: Workspace, conn) -> dict:
    from .content import load_tree
    tree = load_tree(ws.learning_dir)
    portal = Path(__file__).resolve().parents[2] / "portal" / "dist" / "index.html"
    sdk = Path(__file__).resolve().parents[2] / "sdk" / "dist" / "learning-sdk.js"
    return {
        "framework_version": __version__, "workspace": str(ws.root), "schema_version": schema_version(conn),
        "database_integrity": integrity_check(conn) or "ok", "content": tree.report(),
        "portal_built": portal.exists(), "sdk_built": sdk.exists(),
        "adapters": check_adapters(ws.root) if (ws.root / "skills").exists() else "no skills folder",
        "gitignore_protects_memory": _gitignore_ok(ws.root),
    }


def _gitignore_ok(root: Path) -> bool:
    gi = root / ".gitignore"
    lines = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    return any(l.strip() in ("memory/*", "memory/", "memory/learning.db") for l in lines)
