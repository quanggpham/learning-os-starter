"""Deterministic recommendations, overview, analytics and the agent Context Builder.

Recommendations are rule-based and every one carries a reason and evidence ids, so a learner or a fresh
agent can trace *why*. Agents may enrich them in conversation; they never need an AI call to exist.
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from . import requirements, review
from .db import dumps, row, rows, transaction, utcnow
from .learning import list_misconceptions, list_sessions, mastery, refresh_all_mastery

DONE = {"demonstrated", "demonstrated_independently"}
OK_FOR_PREREQ = DONE | {"requires_review"}  # minor retention issues do not block progression


def _lessons(conn) -> list[dict]:
    return rows(conn.execute("SELECT * FROM lessons WHERE active=1 ORDER BY position, id"))


def _status_by_lesson(conn) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for o in mastery(conn):
        out.setdefault(o["lesson_id"], []).append(o)
    return out


def recommendations(conn, limit: int = 5, persist: bool = False) -> list[dict]:
    recs: list[dict] = []

    def add(kind, title, reason, evidence=(), target=None):
        recs.append({"kind": kind, "title": title, "reason": reason, "evidence": list(evidence), "target": target or {}})

    pending = rows(conn.execute("SELECT id FROM evaluations WHERE status='pending' ORDER BY created_at LIMIT 10"))
    if pending:
        add("process_evaluations", f"Ask your learning agent to evaluate {len(pending)} saved response(s)",
            "Open-ended answers are waiting for rubric-based evaluation; your learner model cannot change until then.",
            [p["id"] for p in pending], {"type": "agent"})

    for s in list_sessions(conn, state="active,paused", limit=2):
        if s["lesson_id"]:
            add("resume", f"Resume {s['kind']}: {_lesson_title(conn, s['lesson_id'])}",
                f"This session is {s['state']} and has unfinished work.", [s["id"]],
                {"type": "lesson", "id": s["lesson_id"], "session_id": s["id"]})

    due = review.due_items(conn, limit=100)
    mis_due = [d for d in due if d["kind"] == "misconception"]
    if mis_due:
        add("misconception_review", f"Re-check {len(mis_due)} misconception(s)",
            "A delayed check shows whether a misconception is really corrected; it is prioritised over new material.",
            [d["misconception_id"] for d in mis_due], {"type": "review"})
    other_due = [d for d in due if d["kind"] != "misconception"]
    if other_due:
        add("review", f"Review {len(other_due)} due item(s)",
            "Retrieval at the scheduled time strengthens retention more than re-reading.",
            [d["id"] for d in other_due[:10]], {"type": "review"})

    by_lesson = _status_by_lesson(conn)
    open_mis = {m["concept_id"]: m for m in list_misconceptions(conn) if m["status"] != "resolved"}
    for o in [o for objs in by_lesson.values() for o in objs if o["status"] == "requires_review"][:2]:
        add("reassess", f"Reassess: {o['description']}", o["rationale"], o["evidence"],
            {"type": "lesson", "id": o["lesson_id"], "objective_id": o["id"]})
    for o in [o for objs in by_lesson.values() for o in objs if o["status"] == "developing"][:2]:
        evidence = list(o["evidence"])
        reason = f"Not yet demonstrated ({o['bloom']}): {o['rationale']}"
        if o["concept_id"] in open_mis:
            m = open_mis[o["concept_id"]]
            evidence.append(m["id"])
            reason += f" Open misconception {m['id']}: {m['description']}"
        practice = row(conn.execute("SELECT a.id FROM assessments a WHERE a.lesson_id=? AND a.mode='practice'",
                                    (o["lesson_id"],)))
        add("practice", f"Targeted practice: {o['description']}", reason, evidence,
            {"type": "practice" if practice else "lesson", "id": o["lesson_id"],
             "assessment_id": practice["id"] if practice else None, "objective_id": o["id"]})

    lessons = _lessons(conn)
    studied = {r[0] for r in conn.execute("SELECT DISTINCT lesson_id FROM sessions WHERE lesson_id IS NOT NULL")}
    for lesson in lessons:
        objs = by_lesson.get(lesson["id"], [])
        if lesson["id"] in studied:
            unassessed = [o for o in objs if o["status"] in ("unassessed", "insufficient_evidence")]
            if unassessed:
                summative = row(conn.execute("SELECT id FROM assessments WHERE lesson_id=? AND mode='summative'",
                                             (lesson["id"],)))
                add("assessment", f"Show what you can do: {lesson['title']}",
                    f"You studied this lesson, but {len(unassessed)} objective(s) have no sufficient evidence yet "
                    f"(completing a lesson is not the same as demonstrating it).",
                    [o["id"] for o in unassessed],
                    {"type": "assessment" if summative else "lesson", "id": lesson["id"],
                     "assessment_id": summative["id"] if summative else None})
            continue
        blockers = _unmet_prerequisites(conn, lesson, by_lesson)
        if blockers:
            continue
        manifest = json.loads(conn.execute("SELECT manifest_json FROM lesson_versions WHERE lesson_id=? AND version=?",
                                           (lesson["id"], lesson["current_version"])).fetchone()[0])
        prereq = manifest.get("prerequisites", [])
        add("start_lesson", f"Start: {lesson['title']}",
            ("Prerequisites are in place (" + ", ".join(prereq) + ")." if prereq else "No prerequisites; a good next step.")
            + f" Targets: {', '.join(sorted({o['bloom'] for o in objs}))}.",
            prereq, {"type": "lesson", "id": lesson["id"]})
        break

    if not recs and lessons:
        assisted = [o for objs in by_lesson.values() for o in objs if o["status"] == "demonstrated"]
        if assisted:
            o = assisted[0]
            add("independent_practice", f"Try it without hints: {o['description']}",
                "Demonstrated with assistance; an unassisted, transfer-style task shows independent competence.",
                o["evidence"], {"type": "lesson", "id": o["lesson_id"], "objective_id": o["id"]})
        else:
            add("extend", "Plan the next part of your curriculum with your learning agent",
                "All registered objectives are demonstrated independently.", [], {"type": "agent"})
    if not lessons:
        add("initialize", "Ask your learning agent to set up your curriculum",
            "No lessons are registered yet. Say what you want to learn; the agent will diagnose and plan.", [],
            {"type": "agent"})

    recs = recs[:limit]
    if persist and recs:
        with transaction(conn):
            for r in recs:
                conn.execute("INSERT INTO recommendations (kind, title, reason, evidence_json, target_json, created_at)"
                             " VALUES (?,?,?,?,?,?)", (r["kind"], r["title"], r["reason"], dumps(r["evidence"]),
                                                      dumps(r["target"]), utcnow()))
    return recs


def _unmet_prerequisites(conn, lesson, by_lesson) -> list[str]:
    manifest = json.loads(conn.execute("SELECT manifest_json FROM lesson_versions WHERE lesson_id=? AND version=?",
                                       (lesson["id"], lesson["current_version"])).fetchone()[0])
    unmet = []
    for p in manifest.get("prerequisites", []):
        objs = by_lesson.get(p) or [o for objs in by_lesson.values() for o in objs if o["concept_id"] == p]
        # A concept nobody teaches here is assumed prior knowledge (the diagnostic can check it).
        if objs and not all(o["status"] in OK_FOR_PREREQ for o in objs):
            unmet.append(p)
    return unmet


def _lesson_title(conn, lesson_id) -> str:
    r = conn.execute("SELECT title FROM lessons WHERE id=?", (lesson_id,)).fetchone()
    return r[0] if r else lesson_id


# ---------------------------------------------------------------- overview & curriculum

def learner(conn) -> dict:
    l = row(conn.execute("SELECT * FROM learner WHERE id=1")) or {}
    if l:
        l["preferences"] = json.loads(l.pop("preferences_json"))
    l["goals"] = rows(conn.execute("SELECT * FROM learning_goals ORDER BY created_at"))
    return l


def progress(conn) -> list[dict]:
    by_lesson = _status_by_lesson(conn)
    modules = rows(conn.execute("SELECT * FROM modules ORDER BY position"))
    lessons = _lessons(conn)
    groups = [(m, [l for l in lessons if l["module_id"] == m["id"]]) for m in modules]
    orphan = [l for l in lessons if l["module_id"] not in {m["id"] for m in modules}]
    if orphan:
        groups.append(({"id": None, "title": "Other lessons"}, orphan))
    out = []
    for m, ls in groups:
        counts: dict[str, int] = {}
        for l in ls:
            for o in by_lesson.get(l["id"], []):
                counts[o["status"]] = counts.get(o["status"], 0) + 1
        out.append({"module_id": m["id"], "title": m["title"], "lessons": [l["id"] for l in ls],
                    "objective_status": counts, "objectives": sum(counts.values())})
    return out


def overview(conn) -> dict:
    refresh_all_mastery(conn)  # time-based signals (overdue reassessments) change without new events
    recent = list_sessions(conn, limit=5)
    current = next((s["lesson_id"] for s in recent if s["lesson_id"]), None)
    module = None
    if current:
        module = row(conn.execute("SELECT m.* FROM modules m JOIN lessons l ON l.module_id=m.id WHERE l.id=?", (current,)))
    attention = []
    for o in mastery(conn):
        if o["status"] in ("developing", "requires_review"):
            attention.append({"concept_id": o["concept_id"], "objective_id": o["id"], "status": o["status"],
                              "description": o["description"], "reason": o["rationale"]})
    return {
        "learner": learner(conn),
        "current_module": module,
        "recommendations": recommendations(conn),
        "progress": progress(conn),
        "attention": attention[:8],
        "open_misconceptions": [{"id": m["id"], "concept_id": m["concept_id"], "description": m["description"],
                                 "severity": m["severity"], "status": m["status"]}
                                for m in list_misconceptions(conn) if m["status"] != "resolved"][:5],
        "reviews_due": len(review.due_items(conn, limit=500)),
        "reviews_next_7_days": review.upcoming(conn),
        "recent_sessions": recent,
        "recent_evaluations": rows(conn.execute(
            "SELECT e.id, e.objective_id, e.outcome, e.evaluator_type, e.independent, e.finalized_at, o.description"
            " FROM evaluations e LEFT JOIN objectives o ON o.id=e.objective_id WHERE e.status='final'"
            " ORDER BY e.finalized_at DESC LIMIT 6")),
        "pending_evaluations": conn.execute("SELECT COUNT(*) FROM evaluations WHERE status='pending'").fetchone()[0],
    }


def curriculum(conn) -> dict:
    lessons = _lessons(conn)
    by_lesson = _status_by_lesson(conn)
    out_lessons = []
    for l in lessons:
        manifest = json.loads(conn.execute("SELECT manifest_json FROM lesson_versions WHERE lesson_id=? AND version=?",
                                           (l["id"], l["current_version"])).fetchone()[0])
        out_lessons.append({
            **l, "description": manifest.get("description", ""), "prerequisites": manifest.get("prerequisites", []),
            "estimated_minutes": manifest.get("estimated_minutes"),
            "artifacts": [{"type": a["type"], "path": a["path"], "title": a.get("title"), "description": a.get("description")}
                          for a in manifest.get("artifacts", []) if a["type"] not in ("assessment", "flashcards")],
            "sources": manifest.get("sources", []), "limitations": manifest.get("limitations", ""),
            "objectives": by_lesson.get(l["id"], []),
            "assessments": rows(conn.execute("SELECT id, title, mode, current_version FROM assessments WHERE lesson_id=?",
                                             (l["id"],))),
            "unmet_prerequisites": _unmet_prerequisites(conn, l, by_lesson),
        })
    return {
        "modules": rows(conn.execute("SELECT * FROM modules ORDER BY position")),
        "concepts": rows(conn.execute("SELECT * FROM concepts ORDER BY id")),
        "relationships": rows(conn.execute("SELECT * FROM concept_relationships")),
        "lessons": out_lessons,
    }


# ---------------------------------------------------------------- analytics

def analytics(conn) -> dict:
    objs = mastery(conn)
    by_status: dict[str, int] = {}
    by_bloom: dict[str, dict[str, int]] = {}
    for o in objs:
        by_status[o["status"]] = by_status.get(o["status"], 0) + 1
        by_bloom.setdefault(o["bloom"], {}).setdefault(o["status"], 0)
        by_bloom[o["bloom"]][o["status"]] += 1
    met = rows(conn.execute("SELECT independent, assistance_level FROM evaluations WHERE status='final' AND outcome='met'"))
    hints = rows(conn.execute("SELECT level, COUNT(*) AS n FROM hints GROUP BY level ORDER BY level"))
    trend = rows(conn.execute(
        "SELECT substr(finalized_at,1,10) AS day, outcome, COUNT(*) AS n FROM evaluations WHERE status='final'"
        " GROUP BY day, outcome ORDER BY day"))
    ratings = rows(conn.execute("SELECT substr(reviewed_at,1,10) AS day, rating, COUNT(*) AS n FROM review_logs"
                                " GROUP BY day, rating ORDER BY day"))
    calib = rows(conn.execute(
        "SELECT r.confidence, e.outcome FROM responses r JOIN evaluations e ON e.response_id=r.id"
        " WHERE r.confidence IS NOT NULL AND e.status='final'"))
    calibration = None
    if calib:
        def avg(xs):
            return round(sum(xs) / len(xs), 2) if xs else None
        calibration = {
            "samples": len(calib),
            "avg_confidence_when_met": avg([c["confidence"] for c in calib if c["outcome"] == "met"]),
            "avg_confidence_when_not_met": avg([c["confidence"] for c in calib if c["outcome"] != "met"]),
            "overconfident": sum(1 for c in calib if c["confidence"] >= 4 and c["outcome"] == "not_met"),
            "underconfident": sum(1 for c in calib if c["confidence"] <= 2 and c["outcome"] == "met"),
        }
    recurring = rows(conn.execute(
        "SELECT m.id, m.concept_id, m.description, m.status, COUNT(o.id) AS observations FROM misconceptions m"
        " JOIN misconception_observations o ON o.misconception_id=m.id AND o.kind IN ('observed','reopened')"
        " GROUP BY m.id ORDER BY observations DESC LIMIT 10"))
    return {
        "objective_coverage": {"total": len(objs), "by_status": by_status, "by_bloom": by_bloom},
        "independence": {"met_evaluations": len(met), "independent": sum(1 for m in met if m["independent"]),
                         "rate": round(sum(1 for m in met if m["independent"]) / len(met), 2) if met else None},
        "hint_usage": hints,
        "assessment_trend": trend,
        "review_ratings": ratings,
        "review_adherence": review.adherence(conn),
        "calibration": calibration,
        "recurring_misconceptions": recurring,
        "note": "Time spent and number of interactions are deliberately not shown as measures of understanding.",
    }


# ---------------------------------------------------------------- context builder

def context(conn, ws, focus: str | None = None) -> dict:
    """A concise, traceable snapshot for any agent runtime. Raw evidence stays in SQLite; ids point to it."""
    refresh_all_mastery(conn)
    sessions = list_sessions(conn, limit=3)
    focus = focus or next((s["lesson_id"] for s in sessions if s["lesson_id"]), None)
    lesson = row(conn.execute("SELECT * FROM lessons WHERE id=?", (focus,))) if focus else None
    concept = None if lesson else (row(conn.execute("SELECT * FROM concepts WHERE id=?", (focus,))) if focus else None)
    if lesson:
        focus_objs = [o for o in mastery(conn) if o["lesson_id"] == lesson["id"]]
    elif concept:
        focus_objs = mastery(conn, concept["id"])
    else:
        focus_objs = [o for o in mastery(conn) if o["status"] != "unassessed"][:8]
    prereqs = []
    if lesson:
        manifest = json.loads(conn.execute("SELECT manifest_json FROM lesson_versions WHERE lesson_id=? AND version=?",
                                           (lesson["id"], lesson["current_version"])).fetchone()[0])
        for p in manifest.get("prerequisites", []):
            st = [o["status"] for o in mastery(conn) if o["lesson_id"] == p or o["concept_id"] == p]
            prereqs.append({"id": p, "statuses": sorted(set(st)) or ["not taught here"]})
    l = learner(conn)
    evidence = rows(conn.execute(
        "SELECT e.id AS evaluation_id, e.objective_id, e.outcome, e.independent, e.evaluator_type, e.finalized_at,"
        " r.id AS response_id, r.kind FROM evaluations e JOIN responses r ON r.id=e.response_id"
        " WHERE e.status='final' ORDER BY e.finalized_at DESC LIMIT 8"))
    req = requirements.current(conn)
    cur_file = ws.learning_dir / "curriculum.yaml"
    plan_from = (yaml.safe_load(cur_file.read_text(encoding="utf-8")) or {}).get("requirements_version")         if req and cur_file.is_file() else None
    return {
        "generated_at": utcnow(),
        "domain": ws.domain,
        "requirements": req and {
            "version": req["version"], "updated_at": req["created_at"], "last_change": req["change_reason"],
            "target_competencies": [f"{x['id']} ({x['bloom']}): {x['description']}"
                                    for x in req["spec"]["target_competencies"]],
            "gaps": [f"{x['id']}: {x['description']}" for x in req["spec"]["gaps"]],
            "non_goals": req["spec"]["non_goals"],
            "constraints": req["spec"]["constraints"],
            "open_questions": req["spec"]["open_questions"],
            "curriculum_built_from": plan_from,
        },
        "learner": {"name": l.get("display_name"), "language": l.get("language"), "weekly_minutes": l.get("weekly_minutes"),
                    "intended_outcomes": l.get("intended_outcomes"), "constraints": l.get("constraints_text"),
                    "preferences": l.get("preferences", {}),
                    "goals": [g["description"] for g in l.get("goals", []) if g["status"] == "active"]},
        "focus": {"lesson": lesson and {"id": lesson["id"], "title": lesson["title"]},
                  "concept": concept and {"id": concept["id"], "title": concept["title"]},
                  "prerequisites": prereqs},
        "objective_status": [{"id": o["id"], "bloom": o["bloom"], "status": o["status"], "why": o["rationale"],
                              "evidence": o["evidence"]} for o in focus_objs],
        "recent_evidence": evidence,
        "open_misconceptions": [{"id": m["id"], "concept_id": m["concept_id"], "description": m["description"],
                                 "severity": m["severity"], "status": m["status"]}
                                for m in list_misconceptions(conn) if m["status"] != "resolved"][:5],
        "due_reviews": {"count": len(review.due_items(conn, limit=500)),
                        "first": [{"id": d["id"], "kind": d["kind"], "prompt": d["prompt"][:120]}
                                  for d in review.due_items(conn, limit=5)]},
        "pending_evaluations": [r[0] for r in conn.execute(
            "SELECT id FROM evaluations WHERE status='pending' ORDER BY created_at LIMIT 10")],
        "open_sessions": [{"id": s["id"], "kind": s["kind"], "lesson_id": s["lesson_id"], "state": s["state"]}
                          for s in list_sessions(conn, state="active,paused,awaiting_assessment", limit=5)],
        "recommendations": recommendations(conn, persist=True),
        "strategies": [r["note"] for r in rows(conn.execute(
            "SELECT note FROM strategy_notes ORDER BY created_at DESC LIMIT 3"))],
        "more": {
            "evaluation packet": "los evaluate show <evaluation_id>",
            "objective evidence": "los mastery --concept <concept_id>",
            "session events": "los events --session <session_id>",
            "misconception history": "los misconceptions show <id>",
        },
    }


BANNER = ("<!-- Generated by Learning OS from memory/learning.db at {at}. Do not edit: changes here are not read back. "
          "Regenerate with `los context`. -->\n\n")


def render_context_md(ctx: dict) -> str:
    lines = [BANNER.format(at=ctx["generated_at"]), "# Learning context snapshot", ""]
    lr = ctx["learner"]
    lines += [f"- Domain: {ctx['domain'] or '(not set)'}", f"- Language: {lr['language']}",
              f"- Goals: {'; '.join(lr['goals']) or '(none recorded)'}", ""]
    rq = ctx["requirements"]
    if rq:
        lines += [f"## Learning requirements (v{rq['version']}, full spec: `los requirements show`)", ""]
        lines += [f"- Target: {t}" for t in rq["target_competencies"]] + [f"- Gap: {g}" for g in rq["gaps"]]
        lines += [f"- Not in scope: {'; '.join(rq['non_goals'])}"] if rq["non_goals"] else []
        lines += [f"- Open question: {q}" for q in rq["open_questions"]]
        if rq["curriculum_built_from"] != rq["version"]:
            lines.append(f"- **The curriculum was built from requirements v{rq['curriculum_built_from'] or '?'}**: "
                         "review it against `los requirements history` (curriculum skill, Workflow B).")
        lines.append("")
    else:
        lines += ["## Learning requirements", "", "- Not discovered yet (curriculum skill, Workflow A).", ""]
    f = ctx["focus"]
    if f["lesson"] or f["concept"]:
        target = f["lesson"] or f["concept"]
        lines += [f"## Focus: {target['title']} (`{target['id']}`)", ""]
        for p in f["prerequisites"]:
            lines.append(f"- Prerequisite `{p['id']}`: {', '.join(p['statuses'])}")
        lines.append("")
    lines += ["## Objective status", ""]
    for o in ctx["objective_status"] or []:
        ev = ", ".join(o["evidence"][:3])
        lines.append(f"- `{o['id']}` ({o['bloom']}): **{o['status']}** — {o['why']}" + (f" [evidence: {ev}]" if ev else ""))
    if not ctx["objective_status"]:
        lines.append("- No objectives with evidence yet.")
    lines += ["", "## Open misconceptions", ""]
    lines += [f"- {m['id']} [{m['severity']}, {m['status']}] `{m['concept_id']}`: {m['description']}"
              for m in ctx["open_misconceptions"]] or ["- None recorded."]
    lines += ["", "## Due and pending", "",
              f"- Reviews due: {ctx['due_reviews']['count']}",
              f"- Pending evaluations: {len(ctx['pending_evaluations'])}" +
              (f" ({', '.join(ctx['pending_evaluations'])})" if ctx["pending_evaluations"] else ""),
              f"- Open sessions: " + (", ".join(f"{s['id']} ({s['state']}, {s['lesson_id']})" for s in ctx["open_sessions"]) or "none"),
              "", "## Recommended next actions", ""]
    for i, r in enumerate(ctx["recommendations"], 1):
        lines.append(f"{i}. **{r['title']}** — {r['reason']}" + (f" Evidence: {', '.join(map(str, r['evidence'][:5]))}." if r["evidence"] else ""))
    if ctx["strategies"]:
        lines += ["", "## Strategies that helped (with evidence)", ""] + [f"- {s}" for s in ctx["strategies"]]
    lines += ["", "## Retrieve more", ""] + [f"- {k}: `{v}`" for k, v in ctx["more"].items()]
    return "\n".join(lines) + "\n"


def render_profile_md(conn, ws) -> str:
    l = learner(conn)
    lines = [BANNER.format(at=utcnow()), "# Learner profile", ""]
    if not l.get("created_at"):
        return "\n".join(lines + ["Not initialised yet. Run `los init` (your agent does this for you)."]) + "\n"
    lines += [f"- Name: {l['display_name']}", f"- Domain: {ws.domain}", f"- Language: {l['language']}",
              f"- Weekly time: {l['weekly_minutes'] or 'not stated'} minutes",
              f"- Intended outcomes: {l['intended_outcomes'] or '—'}", f"- Prior knowledge (self-reported): {l['prior_knowledge'] or '—'}",
              f"- Constraints: {l['constraints_text'] or '—'}",
              f"- Preferences: {', '.join(f'{k}: {v}' for k, v in l['preferences'].items()) or '—'}", "", "## Goals", ""]
    lines += [f"- [{g['status']}] {g['description']}" + (f" (target: {g['target_bloom']})" if g["target_bloom"] else "")
              for g in l["goals"]] or ["- none"]
    return "\n".join(lines) + "\n"


def render_progress_md(conn) -> str:
    lines = [BANNER.format(at=utcnow()), "# Progress", "",
             "Status per objective, derived from evaluated evidence (not from time spent or pages read).", ""]
    for m in progress(conn):
        lines += [f"## {m['title']}", ""]
        for lid in m["lessons"]:
            title = _lesson_title(conn, lid)
            lines.append(f"### {title} (`{lid}`)")
            for o in [o for o in mastery(conn) if o["lesson_id"] == lid]:
                lines.append(f"- {o['bloom']:<10} {o['status']:<27} {o['description']}")
            lines.append("")
    a = analytics(conn)
    lines += ["## Indicators", "", f"- Independence rate on met evidence: {a['independence']['rate']}",
              f"- Review adherence: {a['review_adherence']}", f"- Calibration: {a['calibration']}"]
    return "\n".join(lines) + "\n"


def write_memory_files(conn, ws, focus: str | None = None) -> dict:
    ctx = context(conn, ws, focus)
    ws.memory_dir.mkdir(parents=True, exist_ok=True)
    (ws.memory_dir / "CONTEXT.md").write_text(render_context_md(ctx), encoding="utf-8")
    (ws.memory_dir / "PROFILE.md").write_text(render_profile_md(conn, ws), encoding="utf-8")
    (ws.memory_dir / "PROGRESS.md").write_text(render_progress_md(conn), encoding="utf-8")
    (ws.memory_dir / "REQUIREMENTS.md").write_text(BANNER.format(at=ctx["generated_at"])
                                                   + requirements.render_md(requirements.current(conn)), encoding="utf-8")
    return ctx
