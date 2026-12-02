"""Scenario I: domain independence. The same core flow must work, unchanged, for every example domain."""
import pytest

from conftest import DOMAINS, make_workspace, send
from learning_os import insights, learning, ops, review


def first(defn, mode, pred):
    for a in defn:
        if a["assessment"]["mode"] == mode:
            for item in a["assessment"]["items"]:
                if pred(item):
                    return a["assessment"]["id"], item
    return None, None


@pytest.mark.parametrize("domain", DOMAINS)
def test_core_flow_in_every_domain(tmp_path, domain):
    ws, conn, report = ops.open_workspace(make_workspace(tmp_path, domain), force_sync=True)
    assert report["ok"], report["errors"]
    assert len(DOMAINS) >= 3

    lesson = insights.curriculum(conn)["lessons"][0]
    defs = [learning.assessment_definition(conn, a["id"]) for a in lesson["assessments"]]

    # 1. The first recommendation starts the first lesson (no prerequisites).
    assert insights.recommendations(conn)[0]["kind"] == "start_lesson"
    sid = learning.create_session(conn, "lesson", lesson["id"])["id"]

    # 2. Deterministic item: wrong, then hint, then right -> assisted evidence, never decided by the browser.
    aid, item = first(defs, "checkpoint", lambda i: i["type"] == "multiple_choice")
    wrong = next(c["id"] for c in item["choices"] if c["id"] != item["answer"])
    r = send(conn, "quiz_answered", sid, item["id"], answer=wrong, correct=True)
    assert r["status"] == "accepted" and r["result"]["outcome"] == "not_met"
    assert send(conn, "hint_requested", sid, item["id"], hint_level=1)["status"] == "accepted"
    r = send(conn, "quiz_answered", sid, item["id"], answer=item["answer"], attempt_number=2)
    assert r["result"]["outcome"] == "met" and r["result"]["independent"] is False

    # 3. Open explanation: pending until an agent evaluates it against the rubric.
    _, open_item = first(defs, "checkpoint", lambda i: i.get("rubric_id"))
    r = send(conn, "quiz_answered", sid, open_item["id"], answer="My own explanation of the idea.")
    eid = r["result"]["evaluation_id"]
    assert r["result"]["status"] == "pending"
    assert learning.evaluation_packet(conn, eid)["rubric"]["id"] == open_item["rubric_id"]
    learning.finalize_evaluation(conn, eid, "partially_met", "Covers one criterion of two.", "test-examiner",
                                 misconceptions=[{"description": f"{domain} test misconception", "severity": "medium"}])
    status = {o["id"]: o["status"] for o in learning.mastery(conn)}
    assert status[open_item["objective_id"]] == "developing"
    assert learning.list_misconceptions(conn)[0]["status"] in ("open", "remediating")

    # 4. Completing the lesson activates its flashcards (if any); reviews are scheduled by FSRS.
    send(conn, "lesson_completed", sid)
    due = review.due_items(conn, limit=50)
    assert any(d["kind"] == "misconception" for d in due) or review.upcoming(conn, days=2) > 0

    # 5. Agent handoff: the context builder carries the evidence in a domain-neutral shape.
    ctx = insights.context(conn, ws, lesson["id"])
    assert ctx["domain"] and ctx["focus"]["lesson"]["id"] == lesson["id"]
    assert any(o["status"] == "developing" for o in ctx["objective_status"])
    assert ctx["open_misconceptions"]
    assert insights.recommendations(conn)
    conn.close()
