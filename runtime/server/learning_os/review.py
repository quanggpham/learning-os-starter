"""Review scheduling: FSRS for recall items, fixed-interval reassessment for complex skills,
and delayed misconception checks. FSRS comes from the pinned `fsrs` package (open-spaced-repetition/py-fsrs)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import fsrs

from .db import dumps, new_id, parse_ts, row, rows, to_utc, utcnow

SCHEDULER = fsrs.Scheduler(desired_retention=0.9)  # library defaults: learning steps 1m/10m, fuzzing on
REASSESS_DAYS = [3, 10, 30, 90]  # complex skills: fresh tasks after growing delays, not flashcard intervals
MISCONCEPTION_DELAY = timedelta(days=1)
HIGHER_ORDER = {"apply", "analyze", "evaluate", "create"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return to_utc(dt)


# ---------------------------------------------------------------- item creation

def register_flashcards(conn, lesson_id: str, cards: list) -> None:
    """Called by content sync. Cards stay 'suspended' until the lesson is studied, then join FSRS."""
    for card in cards:
        rid = f"RC-{card.id}"
        existing = conn.execute("SELECT id FROM review_items WHERE id=?", (rid,)).fetchone()
        if existing:
            conn.execute("UPDATE review_items SET prompt=?, answer=?, concept_id=?, objective_id=? WHERE id=?",
                         (card.front, card.back, card.concept_id, card.objective_id, rid))
        else:
            conn.execute("INSERT INTO review_items (id, kind, scheduler, concept_id, objective_id, lesson_id, prompt,"
                         " answer, source_ref, due_at, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                         (rid, "recall", "fsrs", card.concept_id, card.objective_id, lesson_id, card.front, card.back,
                          f"flashcard:{card.id}", utcnow(), "suspended", utcnow()))


def add_lesson_flashcards(conn, lesson_id: str) -> int:
    now = utcnow()
    cur = conn.execute("UPDATE review_items SET status='active', due_at=? WHERE lesson_id=? AND kind='recall'"
                       " AND status='suspended' AND fsrs_card_json IS NULL", (now, lesson_id))
    return cur.rowcount


def add_item(conn, kind: str, prompt: str, answer: str = "", concept_id: str | None = None,
             objective_id: str | None = None, lesson_id: str | None = None, due_in_days: float = 0,
             source_ref: str = "agent") -> dict:
    if kind not in ("recall", "reassessment"):
        raise ValueError("kind must be recall or reassessment (misconception reviews are created automatically)")
    if not prompt.strip():
        raise ValueError("prompt is required")
    if objective_id:
        o = conn.execute("SELECT concept_id, lesson_id FROM objectives WHERE id=?", (objective_id,)).fetchone()
        if not o:
            raise ValueError(f"unknown objective '{objective_id}'")
        concept_id, lesson_id = concept_id or o[0], lesson_id or o[1]
    rid = new_id("RI")
    conn.execute("INSERT INTO review_items (id, kind, scheduler, concept_id, objective_id, lesson_id, prompt, answer,"
                 " source_ref, due_at, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                 (rid, kind, "fsrs" if kind == "recall" else "interval", concept_id, objective_id, lesson_id, prompt,
                  answer, source_ref, _iso(_now() + timedelta(days=due_in_days)), utcnow()))
    return get_item(conn, rid)


def schedule_misconception(conn, misconception_id: str) -> None:
    m = row(conn.execute("SELECT m.*, c.title FROM misconceptions m JOIN concepts c ON c.id=m.concept_id WHERE m.id=?",
                         (misconception_id,)))
    due = _iso(_now() + MISCONCEPTION_DELAY)
    active = conn.execute("SELECT id FROM review_items WHERE misconception_id=? AND status='active'",
                          (misconception_id,)).fetchone()
    if active:
        conn.execute("UPDATE review_items SET due_at=? WHERE id=?", (due, active[0]))
        return
    prompt = (f"{m['title']}: explain this idea again in your own words, without looking at earlier feedback. "
              f"Make sure your explanation deals with this point: “{m['description']}”")
    conn.execute("INSERT INTO review_items (id, kind, scheduler, concept_id, objective_id, misconception_id, prompt,"
                 " answer, source_ref, due_at, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                 (new_id("RM"), "misconception", "interval", m["concept_id"], m["objective_id"], misconception_id,
                  prompt, m["correction"], f"misconception:{misconception_id}", due, utcnow()))


def on_evaluation(conn, evaluation_id: str) -> None:
    """After a final evaluation: schedule or advance complex-skill reassessment; try misconception resolution."""
    ev = row(conn.execute("SELECT e.*, o.bloom, o.concept_id, o.lesson_id, o.description FROM evaluations e"
                          " JOIN objectives o ON o.id=e.objective_id WHERE e.id=?", (evaluation_id,)))
    if not ev or ev["status"] != "final":
        return
    from_review = row(conn.execute("SELECT l.review_item_id, i.kind, i.misconception_id, i.interval_step"
                                   " FROM review_logs l JOIN review_items i ON i.id=l.review_item_id"
                                   " WHERE l.response_id=?", (ev["response_id"],)))
    if ev["bloom"] in HIGHER_ORDER and ev["evidence_format"] == "production":
        item = row(conn.execute("SELECT * FROM review_items WHERE objective_id=? AND kind='reassessment' AND status='active'",
                                (ev["objective_id"],)))
        if not item and ev["outcome"] == "met":
            conn.execute("INSERT INTO review_items (id, kind, scheduler, concept_id, objective_id, lesson_id, prompt,"
                         " source_ref, due_at, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                         (new_id("RR"), "reassessment", "interval", ev["concept_id"], ev["objective_id"], ev["lesson_id"],
                          f"Fresh task: {ev['description']} Use a new situation, without notes.",
                          f"evaluation:{evaluation_id}", _iso(_now() + timedelta(days=REASSESS_DAYS[0])), utcnow()))
        elif item and from_review and from_review["review_item_id"] == item["id"]:
            step = min(item["interval_step"] + 1, len(REASSESS_DAYS) - 1) if ev["outcome"] == "met" else 0
            days = REASSESS_DAYS[step] if ev["outcome"] == "met" else 1
            conn.execute("UPDATE review_items SET interval_step=?, due_at=? WHERE id=?",
                         (step, _iso(_now() + timedelta(days=days)), item["id"]))
    if from_review and from_review["kind"] == "misconception" and ev["outcome"] == "met":
        from .learning import LearningError, resolve_misconception
        try:
            resolve_misconception(conn, from_review["misconception_id"], evaluation_id,
                                  note="resolved by delayed misconception review")
        except LearningError:
            pass  # the failed check is itself recorded in the misconception history
    elif from_review and from_review["kind"] == "misconception":
        conn.execute("UPDATE review_items SET due_at=? WHERE id=?",
                     (_iso(_now() + MISCONCEPTION_DELAY), from_review["review_item_id"]))


# ---------------------------------------------------------------- reviewing

def record_review(conn, ev, session, occurred: str) -> dict:
    from .learning import LearningError, normalise
    p = ev.payload
    item = row(conn.execute("SELECT * FROM review_items WHERE id=?", (p["review_item_id"],)))
    if not item or item["status"] != "active":
        raise LearningError("unknown or inactive review item")
    now = _now()
    response_id = None
    if p.get("response"):
        response_id = new_id("R")
        conn.execute("INSERT INTO responses (id, event_id, session_id, kind, item_id, objective_id, concept_id,"
                     " response_json, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                     (response_id, ev.event_id, session["id"], "review", item["id"], item["objective_id"],
                      item["concept_id"], dumps({"response": p["response"]}), utcnow()))
    result = {"review_item_id": item["id"], "kind": item["kind"]}
    if item["scheduler"] == "fsrs":
        card = fsrs.Card.from_dict(json.loads(item["fsrs_card_json"])) if item["fsrs_card_json"] else fsrs.Card()
        card, _ = SCHEDULER.review_card(card, fsrs.Rating(p["rating"]), now)
        due = _iso(card.due)
        conn.execute("UPDATE review_items SET fsrs_card_json=?, due_at=? WHERE id=?", (dumps(card.to_dict()), due, item["id"]))
        if response_id and item["objective_id"] and item["answer"]:
            # Self-ratings drive scheduling only. A typed answer matching the card exactly is separate,
            # objective recall evidence; anything else is stored without a judgement.
            if normalise(p["response"]) == normalise(item["answer"]):
                conn.execute("INSERT INTO evaluations (id, response_id, objective_id, status, outcome, score, independent,"
                             " assistance_level, evidence_format, evaluator_type, evaluator, rationale, created_at,"
                             " finalized_at) VALUES (?,?,?,'final','met',1,1,0,'production','deterministic',?,?,?,?)",
                             (new_id("EV"), response_id, item["objective_id"], "learning-os/review@1",
                              "Typed recall matched the card answer.", utcnow(), utcnow()))
            result["matched"] = normalise(p["response"]) == normalise(item["answer"])
        if item["objective_id"]:
            from .learning import refresh_mastery
            refresh_mastery(conn, item["objective_id"])
    else:
        if not response_id:
            raise LearningError("this review needs a written response (it is evaluated, not self-rated)")
        conn.execute("INSERT INTO evaluations (id, response_id, objective_id, status, assistance_level, evidence_format,"
                     " evaluator_type, created_at) VALUES (?,?,?,'pending',0,'production','agent',?)",
                     (new_id("EV"), response_id, item["objective_id"], utcnow()))
        due = _iso(now + timedelta(days=1))  # re-surfaces tomorrow if nobody evaluates it
        conn.execute("UPDATE review_items SET due_at=? WHERE id=?", (due, item["id"]))
        if item["misconception_id"]:
            conn.execute("INSERT INTO misconception_observations (misconception_id, kind, response_id, session_id, note,"
                         " created_at) VALUES (?,?,?,?,?,?)", (item["misconception_id"], "reassessed", response_id,
                                                               session["id"], "awaiting evaluation", utcnow()))
        result["status"] = "pending"
    conn.execute("INSERT INTO review_logs VALUES (?,?,?,?,?,?,?,?,?)",
                 (ev.event_id, item["id"], session["id"], p["rating"], p.get("response", ""), response_id, occurred,
                  item["due_at"], due))
    result["next_due_at"] = due
    if item["kind"] == "recall":
        result["answer"] = item["answer"]
    return result


def objective_lapse(conn, objective_id: str, since: str, evidence_response_id: str | None = None) -> dict | None:
    """Retention signals that put a demonstrated objective into 'requires_review'.
    `since` is when the latest evidence happened (learner clock, same clock as review times)."""
    lapse = row(conn.execute("SELECT l.event_id, l.reviewed_at FROM review_logs l JOIN review_items i"
                             " ON i.id=l.review_item_id WHERE i.objective_id=? AND i.kind='recall' AND l.rating=1"
                             " AND l.reviewed_at >= ? AND COALESCE(l.response_id, '') != COALESCE(?, '')"
                             " ORDER BY l.reviewed_at DESC LIMIT 1", (objective_id, since, evidence_response_id)))
    if lapse:
        return {"reason": "A recall review was rated 'Again' after the objective was demonstrated.",
                "refs": [lapse["event_id"]]}
    overdue = row(conn.execute("SELECT id, due_at FROM review_items WHERE objective_id=? AND kind='reassessment'"
                               " AND status='active' AND due_at < ?", (objective_id, utcnow())))
    if overdue:
        return {"reason": f"A delayed reassessment has been due since {overdue['due_at'][:10]}.", "refs": [overdue["id"]]}
    return None


def get_item(conn, item_id: str) -> dict:
    return row(conn.execute("SELECT * FROM review_items WHERE id=?", (item_id,)))


def public_item(item: dict) -> dict:
    """The answer is not sent until the learner has attempted retrieval."""
    out = {k: item[k] for k in ("id", "kind", "concept_id", "objective_id", "lesson_id", "misconception_id",
                                "prompt", "due_at", "status")}
    out["has_answer"] = bool(item["answer"])
    if item["fsrs_card_json"]:
        card = json.loads(item["fsrs_card_json"])
        out["stability_days"] = round(card["stability"], 1) if card.get("stability") else None
    return out


def due_items(conn, limit: int = 30, at: str | None = None) -> list[dict]:
    """Due queue: misconceptions first (by severity), then reassessments, then recall interleaved by concept."""
    at = at or utcnow()
    items = rows(conn.execute(
        "SELECT i.* FROM review_items i LEFT JOIN misconceptions m ON m.id=i.misconception_id"
        " WHERE i.status='active' AND i.due_at <= ? ORDER BY CASE i.kind WHEN 'misconception' THEN 0"
        " WHEN 'reassessment' THEN 1 ELSE 2 END, CASE m.severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,"
        " i.due_at LIMIT 500", (at,)))
    head = [i for i in items if i["kind"] != "recall"]
    by_concept: dict[str, list] = {}
    for i in items:
        if i["kind"] == "recall":
            by_concept.setdefault(i["concept_id"] or "", []).append(i)
    interleaved = []
    while any(by_concept.values()):  # round-robin across concepts = interleaving
        for queue in by_concept.values():
            if queue:
                interleaved.append(queue.pop(0))
    return [public_item(i) for i in (head + interleaved)[:limit]]


def upcoming(conn, days: int = 7) -> int:
    end = _iso(_now() + timedelta(days=days))
    return conn.execute("SELECT COUNT(*) FROM review_items WHERE status='active' AND due_at <= ?", (end,)).fetchone()[0]


def history(conn, limit: int = 50, offset: int = 0, item_id: str | None = None) -> list[dict]:
    q = ("SELECT l.*, i.prompt, i.kind FROM review_logs l JOIN review_items i ON i.id=l.review_item_id")
    args: list = []
    if item_id:
        q += " WHERE l.review_item_id=?"
        args.append(item_id)
    return rows(conn.execute(q + " ORDER BY l.reviewed_at DESC LIMIT ? OFFSET ?", (*args, limit, offset)))


def adherence(conn) -> dict:
    """Share of reviews done within a day of being due (a habit indicator, not a learning measure)."""
    logs = rows(conn.execute("SELECT reviewed_at, due_at_before FROM review_logs"))
    if not logs:
        return {"reviews": 0, "on_time_rate": None}
    on_time = sum(1 for l in logs if parse_ts(l["reviewed_at"]) <= parse_ts(l["due_at_before"]) + timedelta(days=1))
    return {"reviews": len(logs), "on_time_rate": round(on_time / len(logs), 2)}
