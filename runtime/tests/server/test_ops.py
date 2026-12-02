"""Migrations, transactions, concurrency, backup/restore, export, deletion, upgrade and adapters."""
import io
import json
import shutil
import sqlite3
import threading
import zipfile
from pathlib import Path

import pytest
import yaml

from conftest import EXAMPLES, event, lesson_session, make_workspace, send
from learning_os import db, learning, ops, review
from learning_os.db import connect, migrate, schema_version


def test_migrations_are_idempotent(opened):
    ws, conn = opened
    assert schema_version(conn) == len(db.available_migrations())
    assert migrate(conn) == []
    assert db.integrity_check(conn) == []


def test_database_from_newer_version_is_refused(opened):
    ws, conn = opened
    conn.execute("INSERT INTO schema_migrations VALUES (99, 'future', '2030-01-01T00:00:00+00:00')")
    with pytest.raises(RuntimeError, match="newer"):
        migrate(conn)


def test_new_migration_applies_on_existing_data_and_failures_roll_back(tmp_path, monkeypatch, opened):
    ws, conn = opened
    sid = lesson_session(conn)
    send(conn, "quiz_answered", sid, "q-localhost", answer="c")
    mig = tmp_path / "migrations"
    mig.mkdir()
    for f in db.MIGRATIONS_DIR.glob("*.sql"):
        shutil.copy(f, mig)
    base = len(db.available_migrations())
    (mig / f"{base + 1:03d}_add_note.sql").write_text("ALTER TABLE sessions ADD COLUMN note TEXT NOT NULL DEFAULT '';\n"
                                          "CREATE INDEX idx_sessions_note ON sessions(note);\n", encoding="utf-8")
    (mig / f"{base + 2:03d}_broken.sql").write_text("ALTER TABLE sessions ADD COLUMN other TEXT;\nTHIS IS NOT SQL;\n", encoding="utf-8")
    monkeypatch.setattr(db, "MIGRATIONS_DIR", mig)
    with pytest.raises(sqlite3.OperationalError):
        migrate(conn)
    assert schema_version(conn) == base + 1  # add_note applied, broken one rolled back entirely
    cols = {r[1] for r in conn.execute("PRAGMA table_info(sessions)")}
    assert "note" in cols and "other" not in cols
    assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] >= 2  # data kept


def test_crash_inside_ingestion_rolls_back(conn, monkeypatch):
    sid = lesson_session(conn)

    def boom(*a, **k):
        raise RuntimeError("disk on fire")
    monkeypatch.setattr(review, "add_lesson_flashcards", boom)
    with pytest.raises(RuntimeError):
        learning.ingest(conn, event("lesson_completed", sid))
    assert conn.execute("SELECT COUNT(*) FROM events WHERE event_type='lesson_completed'").fetchone()[0] == 0
    assert not conn.in_transaction


def test_events_are_append_only(conn):
    sid = lesson_session(conn)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE events SET payload_json='{}' WHERE session_id=?", (sid,))


def test_concurrent_writers_do_not_lose_events(opened):
    ws, conn = opened
    sid = lesson_session(conn)
    results, errors = [], []

    def worker(n):
        c = connect(ws.db_path)
        try:
            for i in range(10):
                results.append(learning.ingest(c, event("simulation_interacted", sid, action=f"w{n}-{i}"))["status"])
        except Exception as exc:  # pragma: no cover - reported below
            errors.append(exc)
        finally:
            c.close()
    threads = [threading.Thread(target=worker, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors and results.count("accepted") == 40
    assert conn.execute("SELECT COUNT(*) FROM events WHERE event_type='simulation_interacted'").fetchone()[0] == 40


def test_backup_and_restore_round_trip(opened):
    ws, conn = opened
    sid = lesson_session(conn)
    send(conn, "quiz_answered", sid, "q-localhost", answer="c")
    b = ops.backup(ws, conn, "test")
    assert ops.BACKUP_NAME.match(b["name"])
    send(conn, "quiz_answered", sid, "q-localhost", answer="a")
    assert conn.execute("SELECT COUNT(*) FROM responses").fetchone()[0] == 2
    result = ops.restore(ws, conn, ops.backup_path(ws, b["name"]))
    assert conn.execute("SELECT COUNT(*) FROM responses").fetchone()[0] == 1
    assert result["safety_backup"] in {x["name"] for x in ops.list_backups(ws)}
    assert db.integrity_check(conn) == []


def test_restore_rejects_damaged_or_foreign_files(opened, tmp_path):
    ws, conn = opened
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not a database at all" * 100)
    with pytest.raises(sqlite3.DatabaseError):
        ops.restore(ws, conn, bad)
    with pytest.raises(ValueError):
        ops.backup_path(ws, "../learning.db")


def test_export_contains_open_formats(opened):
    ws, conn = opened
    sid = lesson_session(conn)
    send(conn, "quiz_answered", sid, "q-localhost", answer="c")
    z = zipfile.ZipFile(io.BytesIO(ops.export_zip(ws, conn)))
    names = set(z.namelist())
    assert {"learning-data.json", "events.jsonl", "evaluations.csv", "PROGRESS.md", "CONTEXT.md"} <= names
    data = json.loads(z.read("learning-data.json"))
    assert data["tables"]["responses"][0]["item_id"] == "q-localhost"
    lines = z.read("events.jsonl").decode().strip().splitlines()
    assert all(json.loads(line)["event_id"] for line in lines)


def test_delete_learner_data(opened):
    ws, conn = opened
    sid = lesson_session(conn)
    send(conn, "quiz_answered", sid, "q-localhost", answer="c")
    ops.backup(ws, conn)
    result = ops.delete_learner_data(ws, conn, include_backups=True)
    for table in ("events", "responses", "evaluations", "sessions", "learner"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
    assert result["backups_removed"] == 1
    assert conn.execute("SELECT COUNT(*) FROM lessons").fetchone()[0] == 2  # content stays
    assert not (ws.memory_dir / "PROFILE.md").exists()


def test_upgrade_replaces_framework_only(tmp_path):
    dst = make_workspace(tmp_path, "devops")
    (dst / "AGENTS.md").write_text("old agents", encoding="utf-8")
    (dst / "skills/teach").mkdir(parents=True)
    (dst / "skills/teach/SKILL.md").write_text("---\nname: teach\ndescription: old\n---\nold\n", encoding="utf-8")
    learning_before = {p.relative_to(dst).as_posix(): p.read_bytes() for p in (dst / "learning").rglob("*") if p.is_file()}

    src = tmp_path / "newer-starter"
    (src / "runtime/server/learning_os").mkdir(parents=True)
    (src / "runtime/server/learning_os/__init__.py").write_text('__version__ = "1.1.0"\n', encoding="utf-8")
    (src / "skills/teach").mkdir(parents=True)
    (src / "skills/teach/SKILL.md").write_text("---\nname: teach\ndescription: new teach skill\n---\nnew\n", encoding="utf-8")
    (src / "AGENTS.md").write_text("new agents", encoding="utf-8")
    (src / "learning").mkdir()
    (src / "learning/ROADMAP.md").write_text("must not be copied", encoding="utf-8")

    plan = ops.upgrade(dst, src, dry_run=True)
    assert "learning" not in plan["paths"] and "AGENTS.md" in plan["paths"]
    result = ops.upgrade(dst, src)
    assert (dst / "AGENTS.md").read_text(encoding="utf-8") == "new agents"
    assert "new teach skill" in (dst / ".claude/skills/teach/SKILL.md").read_text(encoding="utf-8")
    assert yaml.safe_load((dst / "learning.yaml").read_text(encoding="utf-8"))["framework_version"] == "1.1.0"
    after = {p.relative_to(dst).as_posix(): p.read_bytes() for p in (dst / "learning").rglob("*") if p.is_file()}
    assert after == learning_before
    keep = Path(result["replaced_copies"])
    assert (keep / "AGENTS.md").read_text(encoding="utf-8") == "old agents"
    assert result["db_backup"].startswith("learning-")
    assert (dst / "memory/learning.db").exists()


def test_adapters_sync_and_check(tmp_path):
    root = tmp_path / "repo"
    (root / "skills/teach").mkdir(parents=True)
    (root / "skills/teach/SKILL.md").write_text(
        "---\nname: teach\ndescription: 'Tutor: explain: things'\n---\nbody\n", encoding="utf-8")
    assert ops.check_adapters(root)  # missing stubs reported
    written = ops.sync_adapters(root)
    assert set(written) == {".claude/skills/teach/SKILL.md", ".agents/skills/teach/SKILL.md"}
    assert ops.check_adapters(root) == []
    stub = (root / ".claude/skills/teach/SKILL.md").read_text(encoding="utf-8")
    meta = yaml.safe_load(stub.split("---")[1])
    assert meta == {"name": "teach", "description": "Tutor: explain: things"}
    (root / ".agents/skills/orphan").mkdir()
    (root / ".agents/skills/orphan/SKILL.md").write_text("x", encoding="utf-8")
    assert any("orphan" in p for p in ops.check_adapters(root))


def test_repository_skills_and_adapters_are_consistent():
    repo = EXAMPLES.parents[1]
    assert ops.check_adapters(repo) == []
    names = {p.parent.name for p in (repo / "skills").glob("*/SKILL.md")}
    assert names == {"curriculum", "research", "teach", "design", "practice", "assess", "review"}


def test_init_is_idempotent_and_keeps_evidence(tmp_path):
    root = make_workspace(tmp_path, "devops")
    ws, conn, _ = ops.open_workspace(root)
    sid = lesson_session(conn)
    send(conn, "quiz_answered", sid, "q-localhost", answer="c")
    conn.close()
    ops.init_workspace(root, {"weekly_minutes": 120, "goals": ["Second goal"]})
    ws, conn, _ = ops.open_workspace(root)
    assert conn.execute("SELECT COUNT(*) FROM responses").fetchone()[0] == 1
    assert conn.execute("SELECT weekly_minutes FROM learner").fetchone()[0] == 120
    assert conn.execute("SELECT COUNT(*) FROM learning_goals").fetchone()[0] == 2
    conn.close()


def test_fresh_starter_workspace_initialises(tmp_path):
    """The template's own empty learning/ folder must initialise cleanly (no example content)."""
    repo = EXAMPLES.parents[1]
    root = tmp_path / "fresh"
    root.mkdir()
    shutil.copy(repo / "learning.yaml", root / "learning.yaml")
    shutil.copytree(repo / "learning", root / "learning")
    ops.init_workspace(root, {"domain": "Economics", "goals": ["Understand supply and demand"]})
    ws, conn, report = ops.open_workspace(root)
    assert report["ok"] and report["lessons"] == 0
    assert ws.domain == "Economics"
    from learning_os import insights
    assert insights.recommendations(conn)[0]["kind"] == "initialize"
    conn.close()
