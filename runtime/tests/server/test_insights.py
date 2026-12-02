"""Recommendations, overview, analytics and the context builder."""
from conftest import lesson_session, send
from learning_os import insights, learning


def kinds(conn):
    return [r["kind"] for r in insights.recommendations(conn)]


def test_fresh_workspace_recommends_first_lesson(conn):
    recs = insights.recommendations(conn)
    assert recs[0]["kind"] == "start_lesson" and recs[0]["target"]["id"] == "network-isolation"
    assert recs[0]["reason"]


def test_prerequisites_gate_next_lesson(conn):
    sid = lesson_session(conn)
    learning.transition_session(conn, sid, "completed")
    recs = insights.recommendations(conn)
    # Studied but not demonstrated: ask for evidence instead of moving on to the dependent lesson.
    assert "assessment" in [r["kind"] for r in recs]
    assert not any(r["kind"] == "start_lesson" and r["target"]["id"] == "connectivity-troubleshooting" for r in recs)


def test_pending_and_misconception_recommendations_carry_evidence(conn):
    sid = lesson_session(conn)
    send(conn, "feynman_submitted", sid, "f-namespace", response="localhost is the host")
    recs = insights.recommendations(conn)
    assert recs[0]["kind"] == "process_evaluations" and recs[0]["evidence"]
    eid = learning.pending_evaluations(conn)[0]["evaluation"]["id"]
    learning.finalize_evaluation(conn, eid, "not_met", "misconception", "ex",
                                 misconceptions=[{"description": "localhost is the host", "severity": "high"}])
    learning.transition_session(conn, sid, "completed")
    practice = next(r for r in insights.recommendations(conn) if r["kind"] == "practice")
    assert "M-001" in practice["evidence"] and eid in practice["evidence"]
    assert "M-001" in practice["reason"]


def test_context_snapshot_is_concise_traceable_and_regenerable(opened):
    ws, conn = opened
    sid = lesson_session(conn)
    send(conn, "quiz_answered", sid, "q-localhost", answer="c")
    ctx = insights.write_memory_files(conn, ws)
    assert ctx["focus"]["lesson"]["id"] == "network-isolation"
    assert {o["id"] for o in ctx["objective_status"]} == {"understand-isolation", "explain-name-resolution",
                                                          "recall-port-publishing"}
    assert ctx["open_sessions"][0]["id"] == sid
    text = (ws.memory_dir / "CONTEXT.md").read_text(encoding="utf-8")
    assert "Do not edit" in text and "understand-isolation" in text and "los evaluate show" in text
    assert len(text) < 6000
    # Deleting a generated file loses nothing: it is regenerated from SQLite.
    (ws.memory_dir / "CONTEXT.md").unlink()
    insights.write_memory_files(conn, ws)
    assert "understand-isolation" in (ws.memory_dir / "CONTEXT.md").read_text(encoding="utf-8")
    for name in ("PROFILE.md", "PROGRESS.md"):
        assert (ws.memory_dir / name).exists()


def test_analytics_never_uses_time_as_understanding(conn):
    sid = lesson_session(conn)
    send(conn, "quiz_answered", sid, "q-localhost", answer="b", confidence=5)
    send(conn, "hint_requested", sid, "q-localhost", hint_level=1)
    a = insights.analytics(conn)
    assert a["objective_coverage"]["total"] == 5
    assert a["hint_usage"] == [{"level": 1, "n": 1}]
    assert a["calibration"]["overconfident"] == 1
    assert "time" not in {k.lower() for k in a}


def test_overview_has_all_sections(conn):
    o = insights.overview(conn)
    for key in ("learner", "current_module", "recommendations", "progress", "attention", "reviews_due",
                "recent_sessions", "recent_evaluations", "pending_evaluations"):
        assert key in o
    assert o["learner"]["goals"][0]["description"] == "Learn the example domain"
