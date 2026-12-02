"""Sessions, event ingestion, grading, hints, evaluations, learner model and misconceptions."""
import json

import pytest

from conftest import event, lesson_session, send
from learning_os import learning
from learning_os.learning import LearningError


# ---------------------------------------------------------------- sessions

def test_session_lifecycle(conn):
    s = learning.create_session(conn, "lesson", "network-isolation")
    assert s["state"] == "active"
    assert learning.transition_session(conn, s["id"], "paused")["state"] == "paused"
    assert learning.resumable_session(conn, "network-isolation")["id"] == s["id"]
    assert learning.transition_session(conn, s["id"], "active")["state"] == "active"
    assert learning.transition_session(conn, s["id"], "completed")["state"] == "completed"
    with pytest.raises(LearningError):
        learning.transition_session(conn, s["id"], "active")
    types = [r[0] for r in conn.execute("SELECT event_type FROM events WHERE session_id=? ORDER BY rowid", (s["id"],))]
    assert types == ["session_started", "session_paused", "session_resumed", "session_completed"]


def test_unknown_lesson_and_kind_rejected(conn):
    with pytest.raises(LearningError):
        learning.create_session(conn, "lesson", "nope")
    with pytest.raises(LearningError):
        learning.create_session(conn, "party")


def test_resume_state_round_trip(conn):
    sid = lesson_session(conn)
    learning.save_resume_state(conn, sid, {"step": 3, "draft": "abc"})
    assert learning.get_session(conn, sid)["resume_state"] == {"step": 3, "draft": "abc"}
    with pytest.raises(LearningError):
        learning.save_resume_state(conn, sid, {"x": "y" * 70_000})


def test_completion_with_pending_goes_to_awaiting_then_assessed(conn):
    sid = lesson_session(conn)
    r = send(conn, "feynman_submitted", sid, "f-namespace", response="Each container has its own network stack.")
    assert r["status"] == "accepted" and r["result"]["status"] == "pending"
    assert learning.transition_session(conn, sid, "completed")["state"] == "awaiting_assessment"
    ev_id = learning.pending_evaluations(conn)[0]["evaluation"]["id"]
    learning.finalize_evaluation(conn, ev_id, "met", "Clear explanation.", "test-examiner")
    assert learning.get_session(conn, sid)["state"] == "assessed"


# ---------------------------------------------------------------- ingestion

def test_duplicate_event_is_idempotent(conn):
    sid = lesson_session(conn)
    e = event("quiz_answered", sid, "q-localhost", answer="c")
    first = learning.ingest(conn, e)
    again = [learning.ingest(conn, e) for _ in range(3)]
    assert first["status"] == "accepted"
    assert all(a["status"] == "duplicate" for a in again)
    assert again[0]["result"]["outcome"] == first["result"]["outcome"] == "met"
    assert conn.execute("SELECT COUNT(*) FROM events WHERE event_id=?", (e["event_id"],)).fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM responses").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM evaluations").fetchone()[0] == 1


def test_reused_event_id_with_other_payload_is_conflict(conn):
    sid = lesson_session(conn)
    e = event("quiz_answered", sid, "q-localhost", answer="c")
    learning.ingest(conn, e)
    e2 = {**e, "payload": {"answer": "a"}}
    assert learning.ingest(conn, e2)["status"] == "conflict"


@pytest.mark.parametrize("mutate,needle", [
    (lambda e: e.update(event_type="made_up"), "event_type"),
    (lambda e: e.update(event_id="x"), "event_id"),
    (lambda e: e.update(occurred_at="2026-01-01T10:00:00"), "timezone"),
    (lambda e: e.update(session_id="S-missing"), "unknown session"),
    (lambda e: e.pop("question_id"), "requires question_id"),
    (lambda e: e.update(payload={"answer": "c", "evil": 1}), "payload"),
    (lambda e: e.update(lesson_id="connectivity-troubleshooting"), "does not belong"),
])
def test_invalid_events_rejected(conn, mutate, needle):
    sid = lesson_session(conn)
    e = event("quiz_answered", sid, "q-localhost", answer="c")
    mutate(e)
    r = learning.ingest(conn, e)
    assert r["status"] == "rejected" and needle in r["error"]
    assert conn.execute("SELECT COUNT(*) FROM responses").fetchone()[0] == 0


def test_rejected_event_leaves_no_partial_records(conn):
    sid = lesson_session(conn)
    r = send(conn, "hint_requested", sid, "q-localhost", hint_level=3)  # skipping levels is not allowed
    assert r["status"] == "rejected"
    assert conn.execute("SELECT COUNT(*) FROM events WHERE event_type='hint_requested'").fetchone()[0] == 0


def test_browser_cannot_send_privileged_events(conn):
    sid = lesson_session(conn)
    r = send(conn, "assessment_evaluated", sid, outcome="met")
    assert r["status"] == "rejected" and "cannot be sent from the browser" in r["error"]


def test_browser_correct_flag_is_ignored(conn):
    sid = lesson_session(conn)
    r = send(conn, "quiz_answered", sid, "q-localhost", answer="a", correct=True)
    assert r["result"]["outcome"] == "not_met"


def test_closed_session_rejects_new_evidence(conn):
    sid = lesson_session(conn)
    learning.transition_session(conn, sid, "abandoned")
    assert send(conn, "quiz_answered", sid, "q-localhost", answer="c")["status"] == "rejected"


# ---------------------------------------------------------------- grading

def test_deterministic_grading_types(conn):
    item = {"type": "true_false", "answer": True}
    assert learning.grade(item, True) == ("met", 1.0)
    assert learning.grade(item, "false") == ("not_met", 0.0)
    ms = {"type": "multiple_select", "answer": ["a", "b"]}
    assert learning.grade(ms, ["a", "b"]) == ("met", 1.0)
    assert learning.grade(ms, ["a"]) == ("partially_met", 0.5)
    assert learning.grade(ms, ["a", "c"]) == ("not_met", 0.0)
    sa = {"type": "short_answer", "answer": ["-p 8080:80"]}
    assert learning.grade(sa, "  -P 8080:80 ") == ("met", 1.0)
    assert learning.grade(sa, "publish 8080") == (None, None)  # not a judgement: goes to an evaluator
    assert learning.grade({"type": "open_explanation"}, "anything") == (None, None)


def test_formative_feedback_and_explanation_reveal(conn):
    sid = lesson_session(conn)
    wrong = send(conn, "quiz_answered", sid, "q-localhost", answer="b")["result"]
    assert wrong["outcome"] == "not_met" and "loopback" in wrong["choice_feedback"]
    assert "explanation" not in wrong  # no answer reveal on a wrong attempt
    right = send(conn, "quiz_answered", sid, "q-localhost", answer="c", attempt_number=2)["result"]
    assert right["outcome"] == "met" and "own network namespace" in right["explanation"]


def test_summative_feedback_withheld_until_submission(conn):
    sid = lesson_session(conn)
    r = send(conn, "quiz_answered", sid, "s-user-defined", answer=["a", "b"])
    assert r["status"] == "rejected" and "attempt" in r["error"]
    attempt = learning.start_attempt(conn, "network-isolation-final", sid)
    r = send(conn, "quiz_answered", sid, "s-user-defined", answer=["a", "b"], attempt_id=attempt["id"])
    assert r["result"]["status"] == "recorded" and "outcome" not in r["result"]
    send(conn, "quiz_answered", sid, "s-publish-flag", answer="-p 8080:80", attempt_id=attempt["id"])
    send(conn, "practice_submitted", sid, "s-transfer-localhost", response="localhost is the app container itself",
         assessment_id="network-isolation-final")
    done = send(conn, "assessment_submitted", sid, attempt_id=attempt["id"])["result"]
    assert done["met"] == 2
    assert {i["item_id"]: i.get("outcome") for i in done["items"]} == {"s-user-defined": "met", "s-publish-flag": "met"}
    again = send(conn, "assessment_submitted", sid, attempt_id=attempt["id"])
    assert again["status"] == "rejected"


# ---------------------------------------------------------------- hints

def test_hints_are_graduated_and_recorded(conn):
    sid = lesson_session(conn)
    assert send(conn, "hint_requested", sid, "q-localhost", hint_level=2)["status"] == "rejected"
    h1 = send(conn, "hint_requested", sid, "q-localhost", hint_level=1)
    assert h1["result"]["hint"].startswith("Think about")
    send(conn, "hint_requested", sid, "q-localhost", hint_level=2)
    assert send(conn, "hint_requested", sid, "q-localhost", hint_level=4)["status"] == "rejected"  # only 3 exist
    full = send(conn, "hint_requested", sid, "q-localhost", hint_level=5)
    assert full["status"] == "rejected" and "after an attempt" in full["error"]
    explicit = send(conn, "hint_requested", sid, "q-localhost", hint_level=5, explicit_request=True)
    assert "own network namespace" in explicit["result"]["hint"]
    r = send(conn, "quiz_answered", sid, "q-localhost", answer="c")["result"]
    assert r["outcome"] == "met" and r["independent"] is False
    ev = conn.execute("SELECT assistance_level, independent FROM evaluations").fetchone()
    assert tuple(ev) == (5, 0)


# ---------------------------------------------------------------- learner model

def status(conn, objective):
    return learning.derive_status(conn, objective)[0]


def test_absence_of_evidence_is_unassessed(conn):
    assert status(conn, "understand-isolation") == "unassessed"


def test_completion_never_changes_mastery(conn):
    sid = lesson_session(conn)
    send(conn, "lesson_started", sid)
    send(conn, "lesson_completed", sid)
    send(conn, "reflection_submitted", sid, response="I feel I understand it all", confidence=5)
    assert {o["status"] for o in learning.mastery(conn)} == {"unassessed"}


def test_recognition_alone_is_insufficient_above_remember(conn):
    sid = lesson_session(conn)
    send(conn, "quiz_answered", sid, "q-localhost", answer="c")
    s, why, refs = learning.derive_status(conn, "understand-isolation")
    assert s == "insufficient_evidence" and "recognition" in why and refs


def test_open_response_pending_then_evaluated(conn):
    sid = lesson_session(conn)
    send(conn, "feynman_submitted", sid, "f-namespace", response="A container gets a private copy of the network stack.")
    assert status(conn, "understand-isolation") == "insufficient_evidence"
    packet = learning.pending_evaluations(conn)[0]
    assert packet["rubric"]["id"] == "r-namespace" and packet["response"]["response"].startswith("A container")
    learning.finalize_evaluation(conn, packet["evaluation"]["id"], "met", "All criteria met", "examiner-test",
                                 limitations="Text only")
    assert status(conn, "understand-isolation") == "demonstrated_independently"
    ev = conn.execute("SELECT * FROM evaluations WHERE id=?", (packet["evaluation"]["id"],)).fetchone()
    assert ev["rubric_version"] == 1 and ev["evaluator"] == "examiner-test" and ev["status"] == "final"


def test_assistance_gives_demonstrated_not_independent(conn):
    sid = lesson_session(conn)
    send(conn, "feynman_submitted", sid, "f-namespace", response="x")
    eid = learning.pending_evaluations(conn)[0]["evaluation"]["id"]
    learning.finalize_evaluation(conn, eid, "met", "Met after prompting in conversation", "examiner", assistance_level=3)
    assert status(conn, "understand-isolation") == "demonstrated"


def test_reevaluation_supersedes_with_provenance(conn):
    sid = lesson_session(conn)
    send(conn, "feynman_submitted", sid, "f-namespace", response="x")
    eid = learning.pending_evaluations(conn)[0]["evaluation"]["id"]
    learning.finalize_evaluation(conn, eid, "met", "first", "examiner-a")
    new = learning.finalize_evaluation(conn, eid, "partially_met", "second look: localhost part missing", "examiner-b")
    assert new["supersedes_id"] == eid and new["evaluation_version"] == 2
    old = conn.execute("SELECT status, outcome, evaluator FROM evaluations WHERE id=?", (eid,)).fetchone()
    assert tuple(old) == ("superseded", "met", "examiner-a")
    assert status(conn, "understand-isolation") == "developing"
    with pytest.raises(LearningError):
        learning.finalize_evaluation(conn, eid, "met", "x", "y")


def test_later_failure_after_demonstration_requires_review(conn):
    s1 = lesson_session(conn)
    send(conn, "feynman_submitted", s1, "f-namespace", response="good")
    learning.finalize_evaluation(conn, learning.pending_evaluations(conn)[0]["evaluation"]["id"], "met", "ok", "ex")
    send(conn, "feynman_submitted", s1, "f-namespace", response="worse")
    learning.finalize_evaluation(conn, learning.pending_evaluations(conn)[0]["evaluation"]["id"], "not_met", "no", "ex")
    assert status(conn, "understand-isolation") == "requires_review"


def test_evaluation_needs_rationale_and_identity(conn):
    sid = lesson_session(conn)
    send(conn, "feynman_submitted", sid, "f-namespace", response="x")
    eid = learning.pending_evaluations(conn)[0]["evaluation"]["id"]
    for bad in [("met", "", "ex"), ("met", "r", ""), ("great", "r", "ex")]:
        with pytest.raises(LearningError):
            learning.finalize_evaluation(conn, eid, *bad)


def test_feynman_without_item_needs_objective_choice(conn):
    sid = lesson_session(conn)
    send(conn, "feynman_submitted", sid, concept_id="network-namespace", response="my words")
    packet = learning.pending_evaluations(conn)[0]
    assert packet["objective"] is None and {o["id"] for o in packet["candidate_objectives"]} == {"understand-isolation"}
    with pytest.raises(LearningError):
        learning.finalize_evaluation(conn, packet["evaluation"]["id"], "met", "ok", "ex")
    learning.finalize_evaluation(conn, packet["evaluation"]["id"], "met", "ok", "ex", objective_id="understand-isolation")
    assert status(conn, "understand-isolation") == "demonstrated_independently"


def test_conversation_evidence_is_recorded_like_browser_evidence(conn):
    s = learning.create_session(conn, "conversation", origin="agent")
    r = learning.record_agent_response(conn, s["id"], "oral", "Because each container has its own loopback.",
                                       "understand-isolation")
    assert r["evaluation_id"]
    ev = conn.execute("SELECT source, payload_json FROM events WHERE event_type='quiz_answered'").fetchone()
    assert ev["source"] == "agent" and "own loopback" in json.loads(ev["payload_json"])["response"]


# ---------------------------------------------------------------- misconceptions

def finalize_first_pending(conn, outcome, misconceptions=None):
    eid = learning.pending_evaluations(conn)[0]["evaluation"]["id"]
    return learning.finalize_evaluation(conn, eid, outcome, "r", "ex", misconceptions=misconceptions)


def test_misconception_lifecycle_requires_fresh_production_evidence(conn):
    s1 = lesson_session(conn)
    send(conn, "feynman_submitted", s1, "f-namespace", response="localhost is the host computer")
    finalize_first_pending(conn, "not_met", [{"description": "localhost inside a container is the host",
                                              "correction": "localhost is the container itself", "severity": "high"}])
    m = learning.list_misconceptions(conn)[0]
    assert m["id"] == "M-001" and m["status"] == "open" and m["learner_excerpt"].startswith("localhost is the host")
    # Same misconception observed again is deduplicated, not duplicated.
    learning.record_misconception(conn, "network-namespace", "Localhost inside a container is the host.")
    assert len(learning.list_misconceptions(conn)) == 1

    # Showing the correction or a same-session success is not enough.
    send(conn, "feynman_submitted", s1, "f-namespace", response="it is the container")
    same_session = finalize_first_pending(conn, "met")
    with pytest.raises(LearningError, match="same session"):
        learning.resolve_misconception(conn, "M-001", same_session["id"])
    # A multiple-choice success is not enough either.
    s2 = lesson_session(conn)
    mcq = send(conn, "quiz_answered", s2, "q-localhost", answer="c")["result"]["evaluation_id"]
    with pytest.raises(LearningError, match="recognition"):
        learning.resolve_misconception(conn, "M-001", mcq)
    assert learning.get_misconception(conn, "M-001")["status"] == "open"
    # A later, separate, learner-produced explanation that meets the rubric resolves it.
    send(conn, "feynman_submitted", s2, "f-namespace", response="localhost loops back into the same container")
    later = finalize_first_pending(conn, "met")
    m = learning.resolve_misconception(conn, "M-001", later["id"])
    assert m["status"] == "resolved"
    kinds = [h["kind"] for h in m["history"]]
    assert kinds.count("reassessed") == 2 and kinds[-1] == "resolved"


def test_misconception_reopens_when_observed_again(conn):
    learning.record_misconception(conn, "network-namespace", "localhost is the host")
    conn.execute("UPDATE misconceptions SET status='resolved'")
    m = learning.record_misconception(conn, "network-namespace", "localhost is the host")
    assert m["status"] == "open" and m["history"][-1]["kind"] == "reopened"


def test_session_cannot_use_another_lessons_assessment(conn):
    sid = lesson_session(conn)  # network-isolation
    other = "connectivity-final"  # belongs to connectivity-troubleshooting
    hint = send(conn, "hint_requested", sid, "final-diagnose", hint_level=5, assessment_id=other, explicit_request=True)
    assert hint["status"] == "rejected"
    answer = send(conn, "quiz_answered", sid, "final-diagnose", answer="x", assessment_id=other)
    assert answer["result"]["graded"] is False and "evaluation_id" not in answer["result"]
