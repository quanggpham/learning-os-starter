"""`los` — the command-line interface agents (and people) use to work with learner memory.

All commands work directly on memory/learning.db, so they do not need the portal to be running.
Data commands print JSON (easy for agents to parse); `status` and `context` print readable Markdown.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import webbrowser
from pathlib import Path

import yaml

from . import __version__, insights, learning, ops, render, requirements, review
from .db import rows, transaction


def out(data) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


def _read_json(value: str | None):
    if not value:
        return {}
    text = sys.stdin.read() if value == "-" else Path(value).read_text(encoding="utf-8")
    return json.loads(text)


def cmd_init(a):
    profile = _read_json(a.json)
    for key in ("domain", "domain_description", "display_name", "language", "prior_knowledge", "intended_outcomes",
                "constraints", "weekly_minutes"):
        if getattr(a, key, None) is not None:
            profile[key] = getattr(a, key)
    if a.goal:
        profile.setdefault("goals", []).extend(a.goal)
    if a.preferences:
        profile["preferences"] = json.loads(a.preferences)
    root = Path(a.workspace or ".").resolve()
    out(ops.init_workspace(root, profile))
    if (root / "skills").exists():
        ops.sync_adapters(root)


def cmd_serve(a):
    import uvicorn
    from .api import create_app
    ws, conn, report = ops.open_workspace(Path(a.workspace) if a.workspace else None, force_sync=True)
    conn.close()
    if report and report["errors"]:
        print("Content validation errors (fix them; valid lessons are still served):", file=sys.stderr)
        for e in report["errors"]:
            print("  -", e, file=sys.stderr)
    if ws.host not in ("127.0.0.1", "localhost", "::1"):
        print(f"Refusing to bind {ws.host}: the runtime is local-only by design.", file=sys.stderr)
        sys.exit(2)
    port = a.port or ws.port
    app = create_app(ws.root, port=port)
    url = f"http://127.0.0.1:{port}/"
    print(f"Learning OS {__version__} - portal at {url}  (Ctrl+C to stop)")
    if a.open:
        webbrowser.open(url)
    uvicorn.run(app, host=ws.host, port=port, log_level="warning")


def with_ws(fn):
    def run(a):
        ws, conn, report = ops.open_workspace(Path(a.workspace) if a.workspace else None)
        try:
            return fn(a, ws, conn)
        finally:
            conn.close()
    return run


@with_ws
def cmd_validate(a, ws, conn):
    report = ops.maybe_sync(ws, conn, force=True)
    out(report)
    sys.exit(0 if report["ok"] else 1)


@with_ws
def cmd_status(a, ws, conn):
    o = insights.overview(conn)
    if a.json:
        return out(o)
    print(f"# Learning OS — {ws.domain or 'workspace'}\n")
    goals = [g["description"] for g in o["learner"].get("goals", [])]
    print("Goals: " + ("; ".join(goals) or "none recorded"))
    print(f"Reviews due: {o['reviews_due']} · Pending evaluations: {o['pending_evaluations']}\n")
    for m in o["progress"]:
        print(f"- {m['title']}: " + (", ".join(f"{k} {v}" for k, v in m["objective_status"].items()) or "no objectives"))
    print("\nNext:")
    for i, r in enumerate(o["recommendations"], 1):
        print(f"{i}. {r['title']}\n   Why: {r['reason']}" + (f"\n   Evidence: {', '.join(map(str, r['evidence'][:5]))}" if r["evidence"] else ""))


@with_ws
def cmd_context(a, ws, conn):
    ctx = insights.write_memory_files(conn, ws, a.focus)
    if a.json:
        out(ctx)
    else:
        print(insights.render_context_md(ctx))


@with_ws
def cmd_curriculum(a, ws, conn):
    out(insights.curriculum(conn))


@with_ws
def cmd_mastery(a, ws, conn):
    out(learning.mastery(conn, a.concept))


@with_ws
def cmd_session(a, ws, conn):
    if a.action == "start":
        out(learning.create_session(conn, a.kind, a.lesson, origin="agent"))
    elif a.action == "list":
        out(learning.list_sessions(conn, a.state, a.lesson, a.limit))
    elif a.action == "set":
        out(learning.transition_session(conn, a.id, a.state, origin="agent"))
    elif a.action == "show":
        out(learning.get_session(conn, a.id))


@with_ws
def cmd_record(a, ws, conn):
    text = sys.stdin.read() if a.text == "-" else a.text
    out(learning.record_agent_response(conn, a.session, a.kind, text, a.objective, a.concept, a.question))


@with_ws
def cmd_pending(a, ws, conn):
    out(learning.pending_evaluations(conn, a.limit, a.offset))


@with_ws
def cmd_evaluate(a, ws, conn):
    if a.id == "show":
        return out(learning.evaluation_packet(conn, a.show_id))
    data = _read_json(a.json)
    misconceptions = data.pop("misconceptions", []) + [json.loads(m) for m in (a.misconception or [])]
    args = {"outcome": a.outcome, "rationale": a.rationale, "evaluator": a.evaluator, "objective_id": a.objective,
            "score": a.score, "limitations": a.limitations, "feedback": a.feedback, "assistance_level": a.assistance,
            "evaluator_type": a.evaluator_type}
    args = {**{k: v for k, v in args.items() if v is not None}, **data}
    out(learning.finalize_evaluation(conn, a.id, misconceptions=misconceptions, **args))


@with_ws
def cmd_misconceptions(a, ws, conn):
    if a.action == "list":
        out(learning.list_misconceptions(conn, a.status, a.concept))
    elif a.action == "show":
        out(learning.get_misconception(conn, a.id))
    elif a.action == "add":
        out(learning.record_misconception(conn, a.concept, a.description, a.correction or "", a.remediation or "",
                                          a.severity, a.objective, a.response))
    elif a.action == "remediate":
        out(learning.assign_remediation(conn, a.id, a.remediation))
    elif a.action == "resolve":
        out(learning.resolve_misconception(conn, a.id, a.evaluation, a.note or ""))


@with_ws
def cmd_requirements(a, ws, conn):
    if a.action == "show":
        spec = requirements.current(conn)
        return out(spec) if a.json else print(requirements.render_md(spec))
    if a.action == "history":
        return out(requirements.history(conn))
    if not a.file:
        raise ValueError("give the spec as JSON or YAML: --file spec.yaml (or --file - for stdin)")
    text = sys.stdin.read() if a.file == "-" else Path(a.file).read_text(encoding="utf-8")
    saved = requirements.save(conn, yaml.safe_load(text), a.reason or "", origin="agent")
    report = ops.maybe_sync(ws, conn, force=True)
    insights.write_memory_files(conn, ws)
    out({"version": saved["version"], "change_reason": saved["change_reason"],
         "plan_checks": [w for w in report["errors"] + report["warnings"] if "curriculum" in w or "requirement" in w]})


@with_ws
def cmd_review(a, ws, conn):
    if a.action == "due":
        out(review.due_items(conn, a.limit))
    elif a.action == "history":
        out(review.history(conn, a.limit))
    elif a.action == "show":
        item = review.get_item(conn, a.item or "")
        if not item:
            raise ValueError("unknown review item (use --item)")
        out(item)  # includes the answer: show it to the learner only after they have tried to recall
    elif a.action == "record":
        if not (a.item and a.rating and a.session):
            raise ValueError("review record needs --item, --rating and --session")
        from datetime import datetime, timezone
        from .db import new_id
        result = learning.ingest(conn, {
            "schema_version": 1, "event_id": new_id("E"), "event_type": "review_completed", "session_id": a.session,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "payload": {"review_item_id": a.item, "rating": a.rating, "response": a.response or ""}}, source="agent")
        out(result)
        if result["status"] == "rejected":
            sys.exit(1)
    elif a.action == "add":
        with transaction(conn):
            item = review.add_item(conn, a.kind, a.prompt, a.answer or "", a.concept, a.objective, None, a.due_in_days)
        out(item)


@with_ws
def cmd_events(a, ws, conn):
    out(rows(conn.execute("SELECT * FROM events WHERE session_id=? ORDER BY occurred_at LIMIT ? OFFSET ?",
                          (a.session, a.limit, a.offset))))


@with_ws
def cmd_backup(a, ws, conn):
    out(ops.backup(ws, conn, a.label or "manual"))


@with_ws
def cmd_backups(a, ws, conn):
    out(ops.list_backups(ws))


@with_ws
def cmd_restore(a, ws, conn):
    source = Path(a.source)
    if not source.exists():
        source = ops.backup_path(ws, a.source)
    if not a.yes:
        print("Restoring replaces current learning records (a safety backup is taken first). Re-run with --yes.")
        sys.exit(1)
    out(ops.restore(ws, conn, source))


@with_ws
def cmd_export(a, ws, conn):
    target = Path(a.out or "learning-os-export.zip")
    target.write_bytes(ops.export_zip(ws, conn))
    out({"written": str(target.resolve())})


@with_ws
def cmd_delete(a, ws, conn):
    if a.confirm != "DELETE MY LEARNING DATA":
        print('Refusing: pass --confirm "DELETE MY LEARNING DATA". Consider `los export` first.')
        sys.exit(1)
    out(ops.delete_learner_data(ws, conn, a.include_backups))


@with_ws
def cmd_strategy(a, ws, conn):
    ops.add_strategy(conn, a.note, a.evidence)
    out({"ok": True})


@with_ws
def cmd_doctor(a, ws, conn):
    report = ops.doctor(ws, conn)
    out(report)
    healthy = report["database_integrity"] == "ok" and report["content"]["ok"] and not (
        isinstance(report["adapters"], list) and report["adapters"])
    sys.exit(0 if healthy else 1)


def cmd_upgrade(a):
    out(ops.upgrade(Path(a.workspace or ".").resolve(), Path(a.source), a.dry_run))


def cmd_adapters(a):
    root = Path(a.workspace or ".").resolve()
    if a.action == "sync":
        out({"written": ops.sync_adapters(root)})
    else:
        problems = ops.check_adapters(root)
        out({"ok": not problems, "problems": problems})
        sys.exit(0 if not problems else 1)


def cmd_render(a):
    """Validate and render a semantic lesson file (lesson.yaml) to HTML."""
    src = Path(a.source).resolve()
    out_path = Path(a.out).resolve() if a.out else None
    out(render.render_file(src, out_path, check=a.check))


def cmd_demo(a):
    """Copy one of the bundled example domains into a fresh folder to try the system."""
    examples = Path(__file__).resolve().parents[2] / "examples"
    src = examples / a.example
    if not src.is_dir():
        print("Available examples: " + ", ".join(p.name for p in examples.iterdir() if p.is_dir()))
        sys.exit(1)
    dest = Path(a.dest).resolve()
    if dest.exists() and any(dest.iterdir()):
        print(f"{dest} is not empty; choose another folder.")
        sys.exit(1)
    shutil.copytree(src, dest, dirs_exist_ok=True)
    result = ops.init_workspace(dest, {"display_name": "Demo learner"})
    out({**result, "next": f"los --workspace \"{dest}\" serve"})


def main(argv=None):
    p = argparse.ArgumentParser(prog="los", description="Learning OS command line (agents and people).")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--workspace", "-w", help="workspace folder (default: nearest folder with learning.yaml)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="create/update workspace config and learner profile")
    s.add_argument("--json", help="profile JSON file or '-' for stdin")
    s.add_argument("--domain")
    s.add_argument("--domain-description", dest="domain_description")
    s.add_argument("--name", dest="display_name")
    s.add_argument("--language")
    s.add_argument("--prior", dest="prior_knowledge")
    s.add_argument("--outcomes", dest="intended_outcomes")
    s.add_argument("--constraints")
    s.add_argument("--weekly-minutes", dest="weekly_minutes", type=int)
    s.add_argument("--goal", action="append")
    s.add_argument("--preferences", help="JSON object")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("serve", help="start the local runtime and portal")
    s.add_argument("--port", type=int)
    s.add_argument("--open", action="store_true")
    s.set_defaults(fn=cmd_serve)

    sub.add_parser("validate", help="validate learning content").set_defaults(fn=cmd_validate)
    s = sub.add_parser("status", help="readable overview with recommendations")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_status)
    s = sub.add_parser("context", help="regenerate memory/*.md and print the context snapshot")
    s.add_argument("--focus", help="lesson or concept id")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_context)
    sub.add_parser("curriculum", help="curriculum with objective status").set_defaults(fn=cmd_curriculum)
    s = sub.add_parser("mastery", help="objective status with evidence")
    s.add_argument("--concept")
    s.set_defaults(fn=cmd_mastery)

    s = sub.add_parser("requirements", help="learning requirements spec: show, history, or set a new version")
    s.add_argument("action", choices=["show", "history", "set"])
    s.add_argument("--file", help="spec as YAML or JSON (- for stdin)")
    s.add_argument("--reason", help="why the requirements changed (required after the first version)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_requirements)
    s = sub.add_parser("session", help="session lifecycle")
    s.add_argument("action", choices=["start", "list", "set", "show"])
    s.add_argument("id", nargs="?")
    s.add_argument("--kind", default="conversation")
    s.add_argument("--lesson")
    s.add_argument("--state")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(fn=cmd_session)

    s = sub.add_parser("record", help="store learner evidence captured in conversation (creates a pending evaluation)")
    s.add_argument("--session", required=True)
    s.add_argument("--kind", required=True, choices=["oral", "feynman", "teach_back", "practice", "reflection", "answer"])
    s.add_argument("--text", required=True, help="the learner's own words, verbatim ('-' reads stdin)")
    s.add_argument("--objective")
    s.add_argument("--concept")
    s.add_argument("--question")
    s.set_defaults(fn=cmd_record)

    s = sub.add_parser("pending", help="pending evaluations with rubric and original response")
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--offset", type=int, default=0)
    s.set_defaults(fn=cmd_pending)

    s = sub.add_parser("evaluate", help="finalise or re-evaluate an evaluation; 'evaluate show <id>' prints its packet")
    s.add_argument("id")
    s.add_argument("show_id", nargs="?")
    s.add_argument("--outcome", choices=["met", "partially_met", "not_met"])
    s.add_argument("--rationale")
    s.add_argument("--evaluator", help="who judged, e.g. 'claude-code/claude-opus-5-5' or 'human:teacher'")
    s.add_argument("--evaluator-type", dest="evaluator_type", choices=["agent", "human"])
    s.add_argument("--objective")
    s.add_argument("--score", type=float)
    s.add_argument("--limitations")
    s.add_argument("--feedback", help="feedback the learner will see")
    s.add_argument("--assistance", type=int, help="assistance given in conversation (0 none .. 5 full)")
    s.add_argument("--misconception", action="append", help='JSON: {"description":..,"correction":..,"severity":..}')
    s.add_argument("--json", help="JSON file with any of the fields above ('-' for stdin)")
    s.set_defaults(fn=cmd_evaluate)

    s = sub.add_parser("misconceptions", help="list/show/add/remediate/resolve misconceptions")
    s.add_argument("action", choices=["list", "show", "add", "remediate", "resolve"])
    s.add_argument("id", nargs="?")
    s.add_argument("--status")
    s.add_argument("--concept")
    s.add_argument("--description")
    s.add_argument("--correction")
    s.add_argument("--remediation")
    s.add_argument("--severity", default="medium")
    s.add_argument("--objective")
    s.add_argument("--response")
    s.add_argument("--evaluation")
    s.add_argument("--note")
    s.set_defaults(fn=cmd_misconceptions)

    s = sub.add_parser("review", help="due reviews, history, record a review, or add a review item")
    s.add_argument("action", choices=["due", "history", "show", "add", "record"])
    s.add_argument("--kind", default="recall", choices=["recall", "reassessment"])
    s.add_argument("--item", help="review item id (record)")
    s.add_argument("--rating", type=int, choices=[1, 2, 3, 4], help="Again=1 Hard=2 Good=3 Easy=4 (record)")
    s.add_argument("--response", help="the learner's answer from memory, verbatim (record)")
    s.add_argument("--session", help="review session id (record)")
    s.add_argument("--prompt")
    s.add_argument("--answer")
    s.add_argument("--concept")
    s.add_argument("--objective")
    s.add_argument("--due-in-days", dest="due_in_days", type=float, default=0)
    s.add_argument("--limit", type=int, default=30)
    s.set_defaults(fn=cmd_review)

    s = sub.add_parser("events", help="raw events of a session")
    s.add_argument("--session", required=True)
    s.add_argument("--limit", type=int, default=100)
    s.add_argument("--offset", type=int, default=0)
    s.set_defaults(fn=cmd_events)

    s = sub.add_parser("backup", help="consistent database backup into memory/backups/")
    s.add_argument("--label")
    s.set_defaults(fn=cmd_backup)
    sub.add_parser("backups", help="list backups").set_defaults(fn=cmd_backups)
    s = sub.add_parser("restore", help="restore a backup (name or path)")
    s.add_argument("source")
    s.add_argument("--yes", action="store_true")
    s.set_defaults(fn=cmd_restore)
    s = sub.add_parser("export", help="export all learning data (zip of JSON, JSONL, CSV, Markdown)")
    s.add_argument("--out")
    s.set_defaults(fn=cmd_export)
    s = sub.add_parser("delete-data", help="erase personal learning records")
    s.add_argument("--confirm")
    s.add_argument("--include-backups", action="store_true")
    s.set_defaults(fn=cmd_delete)
    s = sub.add_parser("strategy", help="record a learning strategy that helped, with evidence ids")
    s.add_argument("--note", required=True)
    s.add_argument("--evidence", nargs="+", required=True)
    s.set_defaults(fn=cmd_strategy)
    sub.add_parser("doctor", help="check installation, database, content and adapters").set_defaults(fn=cmd_doctor)
    s = sub.add_parser("upgrade", help="apply framework files from a newer starter checkout")
    s.add_argument("source")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_upgrade)
    s = sub.add_parser("adapters", help="generate/check agent-runtime skill stubs")
    s.add_argument("action", choices=["sync", "check"])
    s.set_defaults(fn=cmd_adapters)
    s = sub.add_parser("render", help="render a semantic lesson.yaml file to HTML")
    s.add_argument("source", help="path to lesson.yaml or lesson.json")
    s.add_argument("--out", help="output HTML file (default: lesson.html alongside source)")
    s.add_argument("--check", action="store_true", help="exit non-zero if existing HTML is out of date")
    s.set_defaults(fn=cmd_render)
    s = sub.add_parser("demo", help="copy an example domain into a new folder")
    s.add_argument("example")
    s.add_argument("dest")
    s.set_defaults(fn=cmd_demo)

    a = p.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to a legacy code page
    try:
        a.fn(a)
    except (learning.LearningError, ValueError, FileNotFoundError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
