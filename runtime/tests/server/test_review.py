"""Review system: FSRS recall items, complex-skill reassessment, misconception reviews."""
from datetime import timedelta

from conftest import lesson_session, send
from learning_os import learning, review
from learning_os.db import parse_ts, to_utc


def review_session(conn):
    return learning.create_session(conn, "review")["id"]


def complete_lesson(conn):
    sid = lesson_session(conn)
    r = send(conn, "lesson_completed", sid)
    assert r["result"]["review_items_created"] == 4
    return sid


def test_flashcards_wait_until_lesson_studied(conn):
    assert review.due_items(conn) == []
    assert conn.execute("SELECT COUNT(*) FROM review_items WHERE status='suspended'").fetchone()[0] == 4
    complete_lesson(conn)
    due = review.due_items(conn)
    assert len(due) == 4 and all(d["kind"] == "recall" for d in due)
    assert all("answer" not in d for d in due)  # answer is revealed only after retrieval


def test_due_queue_interleaves_concepts(conn):
    complete_lesson(conn)
    concepts = [d["concept_id"] for d in review.due_items(conn)]
    assert concepts[0] != concepts[1], concepts  # round-robin across concepts, not blocked


def test_fsrs_rating_schedules_next_review(conn):
    complete_lesson(conn)
    rs = review_session(conn)
    item = review.due_items(conn)[0]
    again = send(conn, "review_completed", rs, review_item_id=item["id"], rating=1, response="no idea")["result"]
    other = review.due_items(conn)[0]
    easy = send(conn, "review_completed", rs, review_item_id=other["id"], rating=4, response="whatever")["result"]
    assert parse_ts(again["next_due_at"]) < parse_ts(easy["next_due_at"])
    assert parse_ts(easy["next_due_at"]) - parse_ts(again["next_due_at"]) > timedelta(hours=12)
    hist = review.history(conn)
    assert len(hist) == 2 and {h["rating"] for h in hist} == {1, 4}
    card = conn.execute("SELECT fsrs_card_json FROM review_items WHERE id=?", (item["id"],)).fetchone()[0]
    assert '"stability"' in card


def test_typed_exact_recall_is_separate_evidence_from_rating(conn):
    complete_lesson(conn)
    rs = review_session(conn)
    r = send(conn, "review_completed", rs, review_item_id="RC-fc-publish", rating=3, response=" -p 8080:80 ")["result"]
    assert r["matched"] is True and r["answer"] == "-p 8080:80"
    assert learning.derive_status(conn, "recall-port-publishing")[0] == "demonstrated_independently"
    # A high self-rating with a wrong typed answer creates no mastery evidence.
    r = send(conn, "review_completed", rs, review_item_id="RC-fc-expose", rating=4, response="yes")["result"]
    assert r["matched"] is False


def test_lapse_marks_requires_review(conn):
    complete_lesson(conn)
    rs = review_session(conn)
    send(conn, "review_completed", rs, review_item_id="RC-fc-publish", rating=3, response="-p 8080:80")
    item = review.get_item(conn, "RC-fc-publish")
    conn.execute("UPDATE review_items SET due_at=? WHERE id=?", (item["created_at"], item["id"]))
    send(conn, "review_completed", rs, review_item_id="RC-fc-publish", rating=1, response="")
    status, why, _ = learning.derive_status(conn, "recall-port-publishing")
    assert status == "requires_review" and "Again" in why


def test_higher_order_demonstration_schedules_reassessment(opened):
    ws, conn = opened
    sid = learning.create_session(conn, "practice", "connectivity-troubleshooting")["id"]
    send(conn, "practice_submitted", sid, "lab-diagnosis", response="web uses localhost; web is on the wrong network")
    eid = learning.pending_evaluations(conn)[0]["evaluation"]["id"]
    learning.finalize_evaluation(conn, eid, "met", "Both faults with mechanism", "examiner")
    item = conn.execute("SELECT * FROM review_items WHERE kind='reassessment'").fetchone()
    assert item["objective_id"] == "diagnose-connectivity" and item["scheduler"] == "interval"
    assert (parse_ts(item["due_at"]) - parse_ts(item["created_at"])).days >= 2
    # Not a flashcard: when it comes due it needs a written response that is evaluated.
    an_hour_ago = to_utc(parse_ts(item["created_at"]) - timedelta(hours=1))
    conn.execute("UPDATE review_items SET due_at=? WHERE id=?", (an_hour_ago, item["id"]))
    assert learning.derive_status(conn, "diagnose-connectivity")[0] == "requires_review"
    rs = review_session(conn)
    r = send(conn, "review_completed", rs, review_item_id=item["id"], rating=3, response="")
    assert r["status"] == "rejected"
    r = send(conn, "review_completed", rs, review_item_id=item["id"], rating=3, response="Fresh diagnosis ...")
    assert r["result"]["status"] == "pending"
    eid = learning.pending_evaluations(conn)[0]["evaluation"]["id"]
    learning.finalize_evaluation(conn, eid, "met", "Independent fresh diagnosis", "examiner", objective_id="diagnose-connectivity")
    after = review.get_item(conn, item["id"])
    assert after["interval_step"] == 1
    assert learning.derive_status(conn, "diagnose-connectivity")[0] == "demonstrated_independently"


def test_misconception_review_resolves_only_with_met_evaluation(conn):
    sid = lesson_session(conn)
    send(conn, "feynman_submitted", sid, "f-namespace", response="localhost is the host")
    eid = learning.pending_evaluations(conn)[0]["evaluation"]["id"]
    learning.finalize_evaluation(conn, eid, "not_met", "misconception", "ex",
                                 misconceptions=[{"description": "localhost is the host", "severity": "high"}])
    item = conn.execute("SELECT * FROM review_items WHERE kind='misconception'").fetchone()
    assert item["misconception_id"] == "M-001" and parse_ts(item["due_at"]) > parse_ts(item["created_at"])  # delayed
    conn.execute("UPDATE review_items SET due_at=created_at WHERE id=?", (item["id"],))
    due = review.due_items(conn)
    assert due[0]["kind"] == "misconception"  # prioritised

    rs = review_session(conn)
    send(conn, "review_completed", rs, review_item_id=item["id"], rating=3, response="it is still the host I think")
    eid = learning.pending_evaluations(conn)[0]["evaluation"]["id"]
    learning.finalize_evaluation(conn, eid, "not_met", "still confused", "ex", objective_id="understand-isolation")
    assert learning.get_misconception(conn, "M-001")["status"] == "open"

    conn.execute("UPDATE review_items SET due_at=created_at WHERE id=?", (item["id"],))
    rs2 = review_session(conn)
    send(conn, "review_completed", rs2, review_item_id=item["id"], rating=3, response="localhost is the container itself")
    eid = learning.pending_evaluations(conn)[0]["evaluation"]["id"]
    learning.finalize_evaluation(conn, eid, "met", "corrected without support", "ex", objective_id="understand-isolation")
    m = learning.get_misconception(conn, "M-001")
    assert m["status"] == "resolved"
    assert review.get_item(conn, item["id"])["status"] == "retired"
