"""Learning requirements specification: versioned in SQLite, traced by the curriculum.

The spec is what the learner needs (goals, target competencies, scope, constraints, diagnosed gaps).
Each change is a new version with a reason; old versions are kept as the history of decisions.
"""
from __future__ import annotations

import json

import yaml
from pydantic import ValidationError

from . import contracts as c
from .db import dumps, row, rows, transaction, utcnow


class RequirementsError(ValueError):
    pass


def _load(r: dict) -> dict:
    return {"version": r["version"], "created_at": r["created_at"], "change_reason": r["change_reason"],
            "origin": r["origin"], "spec": json.loads(r["spec_json"])}


def current(conn) -> dict | None:
    r = row(conn.execute("SELECT * FROM learning_requirements ORDER BY version DESC LIMIT 1"))
    return _load(r) if r else None


def history(conn) -> list[dict]:
    out, previous = [], None
    for r in rows(conn.execute("SELECT * FROM learning_requirements ORDER BY version")):
        entry = _load(r)
        entry["changes"] = changes(previous, entry["spec"]) if previous else ["first version"]
        previous = entry["spec"]
        out.append(entry)
    return out


def save(conn, spec: dict, change_reason: str = "", origin: str = "agent") -> dict:
    try:
        model = c.Requirements.model_validate(spec)
    except ValidationError as exc:
        raise RequirementsError("; ".join(f"{'.'.join(map(str, e['loc'])) or 'spec'}: {e['msg']}" for e in exc.errors())) from None
    missing = [e for e in sorted(model.evidence_ids()) if not conn.execute(
        "SELECT 1 FROM responses WHERE id=? UNION SELECT 1 FROM evaluations WHERE id=?", (e, e)).fetchone()]
    if missing:
        raise RequirementsError("unknown evidence ids (record the learner's answers first): " + ", ".join(missing))
    prev = current(conn)
    if prev and not change_reason.strip():
        raise RequirementsError("say why the requirements changed (--reason); the history explains later plan changes")
    data = model.model_dump(mode="json")
    if prev and prev["spec"] == data:
        return prev
    now = utcnow()
    with transaction(conn):
        version = (prev["version"] if prev else 0) + 1
        conn.execute("INSERT INTO learning_requirements VALUES (?,?,?,?,?)",
                     (version, dumps(data), change_reason.strip(), origin, now))
        # learning_goals mirrors the spec's goals so every view shows the same goals.
        ids = [g.id for g in model.goals]
        for g in model.goals:
            conn.execute("INSERT INTO learning_goals VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET"
                         " description=excluded.description, status='active', updated_at=excluded.updated_at",
                         (g.id, g.description, None, "active", now, now))
        conn.execute(f"UPDATE learning_goals SET status='dropped', updated_at=? WHERE status='active'"
                     f" AND id NOT IN ({','.join('?' * len(ids))})", (now, *ids))
    return current(conn)


def changes(old: dict, new: dict) -> list[str]:
    """Plain-language list of what changed between two spec versions."""
    out = []
    for key in ("goals", "target_competencies", "gaps"):
        before = {x["id"]: x["description"] for x in old.get(key, [])}
        after = {x["id"]: x["description"] for x in new.get(key, [])}
        label = key.replace("_", " ").rstrip("s")
        out += [f"added {label} '{i}': {after[i]}" for i in after if i not in before]
        out += [f"removed {label} '{i}'" for i in before if i not in after]
        out += [f"changed {label} '{i}'" for i in after if i in before and before[i] != after[i]]
    for key in ("scope", "non_goals", "success_criteria", "assumptions", "open_questions", "preferences"):
        added = [x for x in new.get(key, []) if x not in old.get(key, [])]
        removed = [x for x in old.get(key, []) if x not in new.get(key, [])]
        out += [f"{key.replace('_', ' ')} +: {x}" for x in added] + [f"{key.replace('_', ' ')} -: {x}" for x in removed]
    for key in ("motivation", "constraints", "current_capabilities", "diagnostic_evidence"):
        if old.get(key) != new.get(key):
            out.append(f"{key.replace('_', ' ')} changed")
    return out or ["no material change"]


def trace_check(spec: dict | None, cur: c.Curriculum | None) -> tuple[list[str], list[str]]:
    """Errors and warnings linking curriculum.yaml to the learner's requirements."""
    errors: list[str] = []
    warnings: list[str] = []
    if not cur:
        return errors, warnings
    known = {g.id for g in cur.goals}
    model = c.Requirements.model_validate(spec["spec"]) if spec else None
    if model:
        known |= model.trace_ids()
    served: set[str] = set()
    for kind, items in (("module", cur.modules), ("concept", cur.concepts)):
        for item in items:
            for sid in item.serves:
                served.add(sid)
                if sid not in known:
                    errors.append(f"curriculum: {kind} '{item.id}' serves unknown requirement '{sid}' "
                                  "(use a goal, competency or gap id from `los requirements show` or curriculum goals)")
    if not model:
        warnings.append("no learning requirements recorded yet: discover them with the learner (`los requirements set`)")
        return errors, warnings
    if cur.requirements_version is None:
        warnings.append(f"curriculum: requirements_version is not set; the plan should name the requirements "
                        f"version it was built from (current: {spec['version']})")
    elif cur.requirements_version < spec["version"]:
        warnings.append(f"curriculum: built from requirements v{cur.requirements_version}, but they are now "
                        f"v{spec['version']}: review the plan against the changes (`los requirements history`)")
    elif cur.requirements_version > spec["version"]:
        errors.append(f"curriculum: requirements_version {cur.requirements_version} does not exist "
                      f"(latest is v{spec['version']})")
    uncovered = [x.id for x in [*model.target_competencies, *model.gaps] if x.id not in served]
    if uncovered:
        warnings.append("curriculum: no module or concept serves " + ", ".join(uncovered))
    return errors, warnings


def render_md(spec: dict | None) -> str:
    if not spec:
        return ("# Learning requirements\n\nNot discovered yet. Tell your agent what you want to learn and why; "
                "it will ask a few questions and record them here.\n")
    s = spec["spec"]
    lines = [f"# Learning requirements (v{spec['version']}, {spec['created_at'][:10]})", ""]
    if spec["change_reason"]:
        lines += [f"Last change: {spec['change_reason']}", ""]

    def section(title, items):
        nonlocal lines
        if items:
            lines += [f"## {title}", ""] + [f"- {x}" for x in items] + [""]

    section("Goals", [f"`{g['id']}` {g['description']} ({g['horizon'].replace('_', '-')}"
                      + (", inferred: confirm" if g["basis"] == "inferred" else "") + ")" for g in s["goals"]])
    if s["motivation"]:
        lines += ["## Why", "", s["motivation"], ""]
    section("Target competencies", [f"`{x['id']}` {x['description']} ({x['bloom']})" for x in s["target_competencies"]])
    section("Current capabilities", [f"{x['description']} ({x['basis'].replace('_', ' ')}"
                                     + (f"; evidence {', '.join(x['evidence'])}" if x["evidence"] else "") + ")"
                                     for x in s["current_capabilities"]])
    section("Knowledge gaps", [f"`{x['id']}` {x['description']}" + (f" (evidence {', '.join(x['evidence'])})"
                                                                     if x["evidence"] else "") for x in s["gaps"]])
    section("In scope", s["scope"])
    section("Not in scope", s["non_goals"])
    k = s["constraints"]
    section("Constraints", ([f"{k['weekly_minutes']} minutes per week"] if k["weekly_minutes"] is not None else [])
            + ([f"Deadline {k['deadline']}"] if k["deadline"] else []) + k["notes"])
    section("Preferences", s["preferences"])
    section("Success looks like", s["success_criteria"])
    section("Diagnostic evidence", s["diagnostic_evidence"])
    section("Assumptions (to confirm)", s["assumptions"])
    section("Open questions", s["open_questions"])
    return "\n".join(lines)


def plan(conn, curriculum_file) -> dict:
    """Why the curriculum looks the way it does: the learner-facing part of the spec and the plan's links to it."""
    spec = current(conn)
    try:
        cur = c.Curriculum.model_validate(yaml.safe_load(curriculum_file.read_text(encoding="utf-8")))
    except Exception:  # missing or invalid: `los validate` reports the details
        cur = None
    s = spec["spec"] if spec else None
    return {
        "requirements": s and {"version": spec["version"], "updated_at": spec["created_at"],
                               "goals": [g["description"] for g in s["goals"]], "non_goals": s["non_goals"],
                               "success_criteria": s["success_criteria"], "open_questions": s["open_questions"]},
        "built_from": cur.requirements_version if cur else None,
        "excluded": [x.model_dump() for x in cur.excluded] if cur else [],
        "modules": {m.id: {"serves": m.serves, "rationale": m.rationale} for m in cur.modules} if cur else {},
    }
