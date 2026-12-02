"""SQLite access: connections, migrations, transactions, ids and UTC time."""
from __future__ import annotations

import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def to_utc(value: str | datetime) -> str:
    """Normalise an ISO timestamp (must carry a timezone) to UTC 'Z' form."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else value
    if dt.tzinfo is None:
        raise ValueError("timestamp must include a timezone offset")
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def new_id(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(6)}"


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # One connection per request, but FastAPI may run the dependency and the endpoint on different
    # threadpool threads; it is never used concurrently, so the same-thread check is safe to disable.
    conn = sqlite3.connect(db_path, timeout=10, isolation_level=None, check_same_thread=False)  # explicit BEGIN below
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE so concurrent writers (CLI + server) serialise instead of failing mid-way."""
    if conn.in_transaction:  # nested call: join the outer transaction
        yield conn
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def available_migrations() -> list[tuple[int, str, Path]]:
    out = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        number = int(path.name.split("_", 1)[0])
        out.append((number, path.stem, path))
    return out


def migrate(conn: sqlite3.Connection) -> list[str]:
    """Apply pending migrations, each in its own transaction. Returns names applied."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
    )
    done = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
    known = available_migrations()
    if done and max(done) > max((n for n, _, _ in known), default=0):
        raise RuntimeError("this database was created by a newer Learning OS version; upgrade the framework "
                           "(los upgrade) before opening it")
    applied = []
    for number, name, path in known:
        if number in done:
            continue
        script = path.read_text(encoding="utf-8")
        # executescript would auto-commit; wrap statements in one explicit transaction instead.
        conn.execute("BEGIN IMMEDIATE")
        try:
            for statement in _split_sql(script):
                conn.execute(statement)
            conn.execute("INSERT INTO schema_migrations VALUES (?, ?, ?)", (number, name, utcnow()))
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        applied.append(name)
    return applied


def schema_version(conn: sqlite3.Connection) -> int:
    try:
        row = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
    except sqlite3.OperationalError:
        return 0
    return row[0] or 0


def _split_sql(script: str) -> list[str]:
    """Split on ';' at statement ends, keeping CREATE TRIGGER ... BEGIN ...; END; intact."""
    statements, buf = [], ""
    for line in script.splitlines():
        stripped = line.strip()
        if stripped.startswith("--") or not stripped:
            continue
        buf += line + "\n"
        if sqlite3.complete_statement(buf):
            statements.append(buf.strip())
            buf = ""
    if buf.strip():
        raise ValueError("incomplete SQL statement in migration")
    return statements


def integrity_check(conn: sqlite3.Connection) -> list[str]:
    problems = [r[0] for r in conn.execute("PRAGMA integrity_check") if r[0] != "ok"]
    problems += [f"foreign key violation in {r[0]} rowid {r[1]}" for r in conn.execute("PRAGMA foreign_key_check")]
    return problems


def rows(cursor) -> list[dict]:
    return [dict(r) for r in cursor]


def row(cursor) -> dict | None:
    r = cursor.fetchone()
    return dict(r) if r else None
