"""Shared fixtures: every test gets a fresh workspace copied from an example domain."""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

RUNTIME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RUNTIME / "server"))

from learning_os import learning, ops  # noqa: E402
from learning_os.db import new_id  # noqa: E402

EXAMPLES = RUNTIME / "examples"
DOMAINS = sorted(p.name for p in EXAMPLES.iterdir() if (p / "learning.yaml").exists())


def make_workspace(tmp_path: Path, example: str = "devops") -> Path:
    root = tmp_path / f"ws-{example}"
    shutil.copytree(EXAMPLES / example, root)
    ops.init_workspace(root, {"display_name": "Test learner", "goals": ["Learn the example domain"]})
    return root


@pytest.fixture
def ws_root(tmp_path):
    return make_workspace(tmp_path)


@pytest.fixture
def opened(ws_root):
    ws, conn, report = ops.open_workspace(ws_root, force_sync=True)
    assert report["ok"], report["errors"]
    yield ws, conn
    conn.close()


@pytest.fixture
def conn(opened):
    return opened[1]


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def event(event_type: str, session_id: str, question_id: str | None = None, **payload) -> dict:
    e = {"schema_version": 1, "event_id": new_id("T"), "event_type": event_type, "session_id": session_id,
         "occurred_at": now(), "payload": payload}
    for key in ("concept_id", "objective_id"):
        if key in payload:
            e[key] = payload.pop(key)
    if question_id:
        e["question_id"] = question_id
    return e


def send(conn, event_type, session_id, question_id=None, source="portal", **payload) -> dict:
    return learning.ingest(conn, event(event_type, session_id, question_id, **payload), source)


def lesson_session(conn, lesson_id: str = "network-isolation") -> str:
    return learning.create_session(conn, "lesson", lesson_id)["id"]


def assessment_file(root: Path, lesson_dir: str) -> dict:
    return json.loads((root / "learning" / lesson_dir / "assessment.json").read_text(encoding="utf-8"))
