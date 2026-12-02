"""Sessions, event ingestion, grading, hints, evaluations, the learner model and misconceptions.

Rules this module enforces (see ARCHITECTURE.md "Learner model"):
* raw evidence (events, responses) is stored before anything is derived from it;
* correctness is computed here from the registered assessment version, never taken from the browser;
* open-ended responses get a *pending* evaluation that an agent (Examiner) or human finalises;
* objective status is derived from final evaluations only, never from completion or confidence.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import timedelta

from . import contracts as c
from . import review
from .content import assessment_definition, find_item
from .db import dumps, new_id, parse_ts, row, rows, to_utc, transaction, utcnow


class LearningError(ValueError):
    """A request that is well-formed but not allowed (wrong state, unknown id, rule violation)."""


# ---------------------------------------------------------------- sessions

TRANSITIONS = {
    "planned": {"active", "abandoned"},
    "active": {"paused", "awaiting_assessment", "completed", "abandoned"},
    "paused": {"active", "abandoned"},
    "awaiting_assessment": {"assessed", "abandoned"},
    "assessed": {"completed"},
    "completed": set(),
    "abandoned": set(),
}
OPEN_STATES = ("planned", "active", "paused", "awaiting_assessment")
LATE_EVENT_GRACE = timedelta(hours=24)  # offline-buffered events may arrive after a session closed


def create_session(conn, kind: str, lesson_id: str | None = None, origin: str = "portal", start: bool = True) -> dict:
    lesson_version = None
    if lesson_id:
        r = conn.execute("SELECT current_version FROM lessons WHERE id=? AND active=1", (lesson_id,)).fetchone()
        if not r:
            raise LearningError(f"unknown lesson '{lesson_id}'")
        lesson_version = r[0]
    if kind not in ("lesson", "practice", "assessment", "review", "conversation"):
        raise LearningError(f"unknown session kind '{kind}'")
    sid, now = new_id("S"), utcnow()
    with transaction(conn):
        conn.execute("INSERT INTO sessions (id, kind, lesson_id, lesson_version, state, origin, created_at, updated_at)"
                     " VALUES (?,?,?,?,?,?,?,?)", (sid, kind, lesson_id, lesson_version, "planned", origin, now, now))
        if start:
            _internal_event(conn, "session_started", sid, lesson_id, lesson_version, {"kind": kind}, origin)
            _transition(conn, sid, "active")
    return get_session(conn, sid)


def get_session(conn, sid: str) -> dict:
    s = row(conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)))
    if not s:
        raise LearningError(f"unknown session '{sid}'")
    s["resume_state"] = json.loads(s.pop("resume_state_json"))
    s["pending_evaluations"] = conn.execute(
        "SELECT COUNT(*) FROM evaluations e JOIN responses r ON r.id=e.response_id WHERE r.session_id=? AND e.status='pending'",
        (sid,)).fetchone()[0]
    return s


def list_sessions(conn, state: str | None = None, lesson_id: str | None = None, limit: int = 20, offset: int = 0):
    q, args = "SELECT id FROM sessions WHERE 1=1", []
    if state:
        q += " AND state IN (%s)" % ",".join("?" * len(state.split(",")))
        args += state.split(",")
    if lesson_id:
        q += " AND lesson_id=?"
        args.append(lesson_id)
    q += " ORDER BY updated_at DESC LIMIT ? OFFSET ?"
    return [get_session(conn, r[0]) for r in conn.execute(q, (*args, limit, offset))]


def resumable_session(conn, lesson_id: str, kind: str = "lesson") -> dict | None:
    r = conn.execute("SELECT id FROM sessions WHERE lesson_id=? AND kind=? AND state IN ('active','paused')"
                     " ORDER BY updated_at DESC LIMIT 1", (lesson_id, kind)).fetchone()
    return get_session(conn, r[0]) if r else None


def _transition(conn, sid: str, to: str) -> None:
    s = conn.execute("SELECT state FROM sessions WHERE id=?", (sid,)).fetchone()
    if not s:
        raise LearningError(f"unknown session '{sid}'")
    if to == s[0]:
        return
    if to not in TRANSITIONS[s[0]]:
        raise LearningError(f"session {sid} cannot go from '{s[0]}' to '{to}'")
    now = utcnow()
    ended = now if to in ("completed", "abandoned", "assessed", "awaiting_assessment") else None
    conn.execute("UPDATE sessions SET state=?, updated_at=?, ended_at=COALESCE(?, ended_at) WHERE id=?",
                 (to, now, ended, sid))


def transition_session(conn, sid: str, to: str, origin: str = "portal") -> dict:
    """Explicit lifecycle change requested by the portal or an agent."""
    event_for = {"paused": "session_paused", "active": "session_resumed", "completed": "session_completed",
                 "abandoned": None, "assessed": None, "awaiting_assessment": None}
    with transaction(conn):
        s = get_session(conn, sid)
        if to == "completed":
            to = _completion_state(conn, sid)
        if s["state"] == "planned" and to == "active":
            _internal_event(conn, "session_started", sid, s["lesson_id"], s["lesson_version"], {}, origin)
        elif event_for.get(to):
            _internal_event(conn, event_for[to], sid, s["lesson_id"], s["lesson_version"], {}, origin)
        _transition(conn, sid, to)
    return get_session(conn, sid)


def _completion_state(conn, sid: str) -> str:
    pending = conn.execute("SELECT COUNT(*) FROM evaluations e JOIN responses r ON r.id=e.response_id"
                           " WHERE r.session_id=? AND e.status='pending'", (sid,)).fetchone()[0]
    return "awaiting_assessment" if pending else "completed"


def save_resume_state(conn, sid: str, state: dict) -> None:
    if len(dumps(state)) > 64_000:
        raise LearningError("resume state is limited to 64 KB")
    with transaction(conn):
        s = get_session(conn, sid)
        if s["state"] not in ("active", "paused"):
            raise LearningError("resume state can only be saved for an active or paused session")
        conn.execute("UPDATE sessions SET resume_state_json=?, updated_at=? WHERE id=?", (dumps(state), utcnow(), sid))


# ---------------------------------------------------------------- event ingestion

def _internal_event(conn, event_type, sid, lesson_id, lesson_version, payload, source) -> str:
    eid = new_id("E")
    now = utcnow()
    conn.execute("INSERT INTO events (event_id, schema_version, event_type, session_id, lesson_id, lesson_version,"
                 " occurred_at, received_at, source, payload_json) VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (eid, 1, event_type, sid, lesson_id, lesson_version, now, now, source, dumps(payload)))
    return eid


def ingest(conn, raw: dict, source: str = "portal") -> dict:
    """Validate and persist one learning event. Idempotent on event_id.

    Returns {"event_id", "status": accepted|duplicate|conflict|rejected, "result"|"error"}.
    """
    event_id = raw.get("event_id") if isinstance(raw, dict) else None
    try:
        ev = c.LearningEvent.model_validate(raw)
    except Exception as exc:  # pydantic ValidationError or bad types
        return {"event_id": event_id, "status": "rejected", "error": _short_error(exc)}
    if source != "agent" and ev.event_type not in c.BROWSER_EVENT_TYPES:
        return {"event_id": ev.event_id, "status": "rejected", "error": f"'{ev.event_type}' cannot be sent from the browser"}
    try:
        occurred = to_utc(ev.occurred_at)
    except ValueError as exc:
        return {"event_id": ev.event_id, "status": "rejected", "error": f"occurred_at: {exc}"}

    existing = row(conn.execute("SELECT * FROM events WHERE event_id=?", (ev.event_id,)))
    if existing:
        same = existing["payload_json"] == dumps(ev.payload) and existing["event_type"] == ev.event_type
        return {"event_id": ev.event_id, "status": "duplicate" if same else "conflict",
                "result": event_result(conn, ev.event_id) if same else None,
                **({} if same else {"error": "event_id was already used for a different event"})}
    try:
        with transaction(conn):
            if conn.execute("SELECT 1 FROM events WHERE event_id=?", (ev.event_id,)).fetchone():
                # Lost a race with a concurrent delivery of the same event.
                return {"event_id": ev.event_id, "status": "duplicate", "result": event_result(conn, ev.event_id)}
            session = _check_session(conn, ev, occurred)
            lesson_id = ev.lesson_id or session["lesson_id"]
            lesson_version = ev.lesson_version or session["lesson_version"]
            conn.execute(
                "INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ev.event_id, ev.schema_version, ev.event_type, ev.session_id, lesson_id, lesson_version,
                 ev.concept_id, ev.objective_id, ev.question_id, occurred, utcnow(), source, dumps(ev.payload)))
            result = _HANDLERS.get(ev.event_type, _no_op)(conn, ev, session, lesson_id, occurred)
            conn.execute("UPDATE sessions SET updated_at=? WHERE id=?", (utcnow(), ev.session_id))
    except LearningError as exc:
        return {"event_id": ev.event_id, "status": "rejected", "error": str(exc)}
    return {"event_id": ev.event_id, "status": "accepted", "result": result}


def _short_error(exc) -> str:
    if hasattr(exc, "errors"):
        return "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:5])
    return str(exc)


def _check_session(conn, ev: c.LearningEvent, occurred: str) -> dict:
    s = row(conn.execute("SELECT * FROM sessions WHERE id=?", (ev.session_id,)))
    if not s:
        raise LearningError(f"unknown session '{ev.session_id}'")
    if ev.lesson_id and s["lesson_id"] and ev.lesson_id != s["lesson_id"]:
        raise LearningError(f"event lesson '{ev.lesson_id}' does not belong to session {s['id']}")
    if ev.lesson_version and s["lesson_version"] and ev.lesson_version != s["lesson_version"]:
        raise LearningError("event lesson_version does not match the session's lesson version")
    lifecycle = ev.event_type in ("session_started", "session_paused", "session_resumed", "session_completed")
    if s["state"] not in ("active", "paused") and not lifecycle:
        # Accept late deliveries from the offline queue if the evidence happened while the session was open.
        if not (s["ended_at"] and parse_ts(occurred) <= parse_ts(s["ended_at"]) + LATE_EVENT_GRACE
                and s["state"] != "abandoned"):
            raise LearningError(f"session {s['id']} is {s['state']}; start a new session to record more evidence")
    return s


def event_result(conn, event_id: str) -> dict:
    """Rebuild the learner-facing result of an already-stored event (used for idempotent retries)."""
    ev = row(conn.execute("SELECT * FROM events WHERE event_id=?", (event_id,)))
    if not ev:
        return {}
    if ev["event_type"] == "hint_requested":
        h = row(conn.execute("SELECT * FROM hints WHERE event_id=?", (event_id,)))
        if h:
            d, item = find_item(conn, ev["lesson_id"], h["item_id"], h["assessment_id"])
            return {"hint_level": h["level"], "hint": _hint_text(item, h["level"]) if item else ""}
        return {}
    resp = row(conn.execute("SELECT * FROM responses WHERE event_id=?", (event_id,)))
    if resp:
        return _response_feedback(conn, resp)
    if ev["event_type"] == "review_completed":
        log = row(conn.execute("SELECT * FROM review_logs WHERE event_id=?", (event_id,)))
        return {"next_due_at": log["due_at_after"]} if log else {}
    return {}


def _no_op(conn, ev, session, lesson_id, occurred):
    return {}


def _session_event(conn, ev, session, lesson_id, occurred):
    to = {"session_started": "active", "session_paused": "paused", "session_resumed": "active",
          "session_completed": None}[ev.event_type]
    if to is None:
        to = _completion_state(conn, session["id"])
    if session["state"] != to:
        _transition(conn, session["id"], to)
    return {"state": to}


def _lesson_completed(conn, ev, session, lesson_id, occurred):
    created = review.add_lesson_flashcards(conn, lesson_id) if lesson_id else 0
    return {"note": "Lesson marked complete. Completion is recorded as activity, not as mastery.",
            "review_items_created": created}


# ---------------------------------------------------------------- answers & grading

def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text)).casefold().strip()
    return re.sub(r"[\s\.\,\;\:\!\?\"'`]+", " ", text).strip()


def grade(item: dict, answer) -> tuple[str | None, float | None]:
    """Deterministic grading. Returns (outcome, score) or (None, None) when an evaluator is needed."""
    t, key = item["type"], item.get("answer")
    if t in ("multiple_choice", "prediction"):
        if key is None:
            return None, None
        return ("met", 1.0) if answer == key else ("not_met", 0.0)
    if t == "true_false":
        value = answer if isinstance(answer, bool) else str(answer).strip().lower() in ("true", "t", "yes", "1")
        return ("met", 1.0) if value == key else ("not_met", 0.0)
    if t == "multiple_select":
        chosen = set(answer if isinstance(answer, list) else [answer])
        right = set(key)
        score = max(0.0, (len(chosen & right) - len(chosen - right)) / len(right))
        if chosen == right:
            return "met", 1.0
        return ("partially_met" if score > 0 else "not_met"), round(score, 3)
    if t == "short_answer" and key:
        # An exact (normalised) match is reliable evidence of recall; anything else goes to an evaluator,
        # because near-misses and paraphrases cannot be judged by string matching.
        if normalise(answer) in {normalise(k) for k in key}:
            return "met", 1.0
    return None, None


def _assessment_mode(conn, assessment_id: str) -> str:
    r = conn.execute("SELECT mode FROM assessments WHERE id=?", (assessment_id,)).fetchone()
    return r[0] if r else "checkpoint"


def _max_hint(conn, session_id: str, item_id: str) -> int:
    return conn.execute("SELECT COALESCE(MAX(level),0) FROM hints WHERE session_id=? AND item_id=?",
                        (session_id, item_id)).fetchone()[0]


def _attempt_for(conn, attempt_id: str | None, session_id: str, assessment_id: str) -> str | None:
    if not attempt_id:
        return None
    a = row(conn.execute("SELECT * FROM attempts WHERE id=?", (attempt_id,)))
    if not a or a["session_id"] != session_id or a["assessment_id"] != assessment_id:
        raise LearningError("attempt does not belong to this session and assessment")
    if a["status"] != "in_progress":
        raise LearningError("attempt was already submitted")
    return attempt_id


def _store_response(conn, ev, session, kind, item=None, definition=None, objective_id=None, concept_id=None):
    payload = ev.payload
    assessment_id = definition["assessment"]["id"] if definition else None
    attempt_id = _attempt_for(conn, payload.get("attempt_id"), session["id"], assessment_id) if definition else None
    if definition and definition["assessment"]["mode"] == "summative" and not attempt_id:
        raise LearningError("summative assessment answers must belong to an attempt (start one first)")
    if item:
        objective_id = item["objective_id"]
    if objective_id and not concept_id:
        r = conn.execute("SELECT concept_id FROM objectives WHERE id=?", (objective_id,)).fetchone()
        concept_id = r[0] if r else None
    response = payload.get("answer", payload.get("response"))
    rid = new_id("R")
    conn.execute(
        "INSERT INTO responses VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (rid, ev.event_id, session["id"], attempt_id, kind, assessment_id,
         definition["version"] if definition else None, item["id"] if item else ev.question_id, objective_id,
         concept_id or ev.concept_id, dumps({"response": response}), payload.get("attempt_number", 1),
         _max_hint(conn, session["id"], item["id"]) if item else 0, payload.get("confidence"), utcnow()))
    return rid, attempt_id


def _create_evaluation(conn, response_id, item, objective_id, outcome, score, assistance, evidence_format,
                       rubric=None) -> str:
    eid = new_id("EV")
    now = utcnow()
    final = outcome is not None
    conn.execute(
        "INSERT INTO evaluations (id, response_id, objective_id, status, outcome, score, independent, assistance_level,"
        " evidence_format, evaluator_type, evaluator, rubric_id, rubric_version, rationale, created_at, finalized_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (eid, response_id, objective_id, "final" if final else "pending", outcome, score,
         (1 if assistance == 0 else 0) if final else None, assistance, evidence_format,
         "deterministic" if final else "agent", "learning-os/grader@1" if final else None,
         rubric["id"] if rubric else None, rubric["version"] if rubric else None,
         "Graded against the registered answer key." if final else "", now, now if final else None))
    return eid


def _answer(conn, ev, session, lesson_id, occurred):
    p = ev.payload
    definition, item = find_item(conn, lesson_id, ev.question_id, p.get("assessment_id"))
    if not item:
        rid, _ = _store_response(conn, ev, session, "answer", objective_id=ev.objective_id)
        return {"response_id": rid, "graded": False,
                "note": "Stored as evidence. This question is not in a registered assessment, so it was not graded."}
    kind = "prediction" if ev.event_type == "prediction_submitted" else "answer"
    rid, attempt_id = _store_response(conn, ev, session, kind, item, definition)
    outcome, score = grade(item, p["answer"])
    assistance = _max_hint(conn, session["id"], item["id"])
    fmt = "recognition" if item["type"] in c.RECOGNITION_TYPES else "production"
    rubric = definition["rubrics"].get(item.get("rubric_id") or "")
    _create_evaluation(conn, rid, item, item["objective_id"], outcome, score, assistance, fmt, rubric)
    if outcome is not None:
        refresh_mastery(conn, item["objective_id"])
    return _response_feedback(conn, row(conn.execute("SELECT * FROM responses WHERE id=?", (rid,))))


def _response_feedback(conn, resp: dict) -> dict:
    """What the learner may see now. Summative feedback waits until the attempt is submitted."""
    ev = row(conn.execute("SELECT * FROM evaluations WHERE response_id=? AND status!='superseded'"
                          " ORDER BY created_at DESC LIMIT 1", (resp["id"],)))
    out = {"response_id": resp["id"], "evaluation_id": ev["id"] if ev else None,
           "status": ev["status"] if ev else "stored"}
    if not ev:
        return out
    if resp["assessment_id"]:
        mode = _assessment_mode(conn, resp["assessment_id"])
        if mode == "summative" and resp["attempt_id"]:
            a = conn.execute("SELECT status FROM attempts WHERE id=?", (resp["attempt_id"],)).fetchone()
            if a and a[0] != "submitted":
                out["status"] = "recorded"
                out["note"] = "Answer recorded. Feedback appears after you submit the whole assessment."
                return out
    if ev["status"] == "pending":
        out["note"] = ("Your response is saved and waiting for evaluation. Ask your learning agent to process "
                       "pending evaluations.")
        return out
    out.update({"outcome": ev["outcome"], "score": ev["score"], "independent": bool(ev["independent"]),
                "feedback": ev["feedback"]})
    if resp["assessment_id"] and resp["item_id"]:
        d = assessment_definition(conn, resp["assessment_id"], resp["assessment_version"])
        item = next((i for i in d["assessment"]["items"] if i["id"] == resp["item_id"]), None) if d else None
        if item:
            answer = json.loads(resp["response_json"])["response"]
            # A wrong answer gets targeted feedback and may retry; the worked explanation is shown once the
            # learner got it right, used the level-5 hint, or the (summative) attempt is over.
            revealed = ev["outcome"] == "met" or resp["max_hint_level"] >= 5 or resp["attempt_id"] is not None
            if revealed:
                out["explanation"] = item.get("explanation", "")
            if isinstance(answer, str) and answer in item.get("choice_feedback", {}):
                out["choice_feedback"] = item["choice_feedback"][answer]
    return out


def _open_response(conn, ev, session, lesson_id, occurred):
    """Feynman explanations, simulation explanations and practice submissions: stored, then evaluated by an agent."""
    kind = {"feynman_submitted": "feynman", "simulation_explanation_submitted": "simulation_explanation",
            "practice_submitted": "practice"}[ev.event_type]
    definition, item = (None, None)
    if ev.question_id:
        definition, item = find_item(conn, lesson_id, ev.question_id, ev.payload.get("assessment_id"))
        if not item and ev.event_type == "practice_submitted":
            raise LearningError(f"unknown practice task '{ev.question_id}'")
    objective_id = item["objective_id"] if item else ev.objective_id
    if objective_id and not conn.execute("SELECT 1 FROM objectives WHERE id=?", (objective_id,)).fetchone():
        raise LearningError(f"unknown objective '{objective_id}'")
    rid, _ = _store_response(conn, ev, session, kind, item, definition, objective_id, ev.concept_id)
    rubric = definition["rubrics"].get(item.get("rubric_id") or "") if item else None
    assistance = _max_hint(conn, session["id"], item["id"]) if item else 0
    _create_evaluation(conn, rid, item, objective_id, None, None, assistance, "production", rubric)
    return {"response_id": rid, "status": "pending",
            "note": "Saved. Your own explanation will be evaluated against the rubric by your learning agent."}


def _reflection(conn, ev, session, lesson_id, occurred):
    rid, _ = _store_response(conn, ev, session, "reflection", objective_id=ev.objective_id, concept_id=ev.concept_id)
    return {"response_id": rid, "status": "stored"}


def _hint_text(item: dict, level: int) -> str:
    return item.get("explanation", "") if level == 5 else item["hints"][level - 1]


def _hint(conn, ev, session, lesson_id, occurred):
    p = ev.payload
    definition, item = find_item(conn, lesson_id, ev.question_id, p.get("assessment_id"))
    if not item:
        raise LearningError(f"unknown question '{ev.question_id}'")
    level, available = p["hint_level"], len(item.get("hints", []))
    taken = _max_hint(conn, session["id"], item["id"])
    if level < 5 and level > available:
        raise LearningError(f"no hint at level {level}; this question has {available} hint levels before the full explanation")
    if level < 5 and level > taken + 1:
        raise LearningError(f"hints are given one level at a time; next available level is {taken + 1}")
    if level == 5:
        if not item.get("explanation"):
            raise LearningError("this question has no full explanation")
        attempted = conn.execute("SELECT 1 FROM responses WHERE session_id=? AND item_id=?",
                                 (session["id"], item["id"])).fetchone()
        if not attempted and not p.get("explicit_request"):
            raise LearningError("the full explanation is available after an attempt or an explicit request")
        mode = definition["assessment"]["mode"]
        open_attempt = conn.execute("SELECT 1 FROM attempts WHERE session_id=? AND assessment_id=? AND status='in_progress'",
                                    (session["id"], definition["assessment"]["id"])).fetchone()
        if mode == "summative" and open_attempt:
            raise LearningError("full explanations are not shown during a summative assessment")
    conn.execute("INSERT INTO hints VALUES (?,?,?,?,?,?)",
                 (ev.event_id, session["id"], definition["assessment"]["id"], item["id"], level, utcnow()))
    return {"hint_level": level, "hint": _hint_text(item, level),
            "note": "Hints are recorded as assistance; that is normal while learning."}


def _assessment_submitted(conn, ev, session, lesson_id, occurred):
    attempt_id = ev.payload["attempt_id"]
    a = row(conn.execute("SELECT * FROM attempts WHERE id=?", (attempt_id,)))
    if not a or a["session_id"] != session["id"]:
        raise LearningError("attempt does not belong to this session")
    if a["status"] == "submitted":
        raise LearningError("attempt was already submitted")
    conn.execute("UPDATE attempts SET status='submitted', submitted_at=? WHERE id=?", (utcnow(), attempt_id))
    return attempt_results(conn, attempt_id)


def _review(conn, ev, session, lesson_id, occurred):
    return review.record_review(conn, ev, session, occurred)


_HANDLERS = {
    "session_started": _session_event, "session_paused": _session_event, "session_resumed": _session_event,
    "session_completed": _session_event, "lesson_completed": _lesson_completed,
    "quiz_answered": _answer, "prediction_submitted": _answer,
    "feynman_submitted": _open_response, "simulation_explanation_submitted": _open_response,
    "practice_submitted": _open_response, "reflection_submitted": _reflection, "hint_requested": _hint,
    "assessment_submitted": _assessment_submitted, "review_completed": _review,
}


# ---------------------------------------------------------------- attempts

def start_attempt(conn, assessment_id: str, session_id: str) -> dict:
    with transaction(conn):
        a = row(conn.execute("SELECT * FROM assessments WHERE id=?", (assessment_id,)))
        if not a:
            raise LearningError(f"unknown assessment '{assessment_id}'")
        s = get_session(conn, session_id)
        if s["state"] != "active":
            raise LearningError("start or resume the session before starting an attempt")
        if s["lesson_id"] and s["lesson_id"] != a["lesson_id"]:
            raise LearningError("assessment does not belong to this session's lesson")
        existing = row(conn.execute("SELECT * FROM attempts WHERE assessment_id=? AND session_id=? AND status='in_progress'",
                                    (assessment_id, session_id)))
        if existing:
            return existing
        aid = new_id("A")
        conn.execute("INSERT INTO attempts VALUES (?,?,?,?,?,?,NULL)",
                     (aid, assessment_id, a["current_version"], session_id, "in_progress", utcnow()))
    return row(conn.execute("SELECT * FROM attempts WHERE id=?", (aid,)))


def attempt_results(conn, attempt_id: str) -> dict:
    a = row(conn.execute("SELECT * FROM attempts WHERE id=?", (attempt_id,)))
    if not a:
        raise LearningError(f"unknown attempt '{attempt_id}'")
    responses = rows(conn.execute("SELECT * FROM responses WHERE attempt_id=? ORDER BY created_at", (attempt_id,)))
    latest = {}
    for r in responses:
        latest[r["item_id"]] = r
    items = [{"item_id": iid, **_response_feedback(conn, r)} for iid, r in latest.items()]
    return {"attempt": a, "items": items,
            "pending": sum(1 for i in items if i["status"] == "pending"),
            "met": sum(1 for i in items if i.get("outcome") == "met")}


# ---------------------------------------------------------------- evaluations (agent / human)

def pending_evaluations(conn, limit: int = 20, offset: int = 0) -> list[dict]:
    out = []
    for ev in rows(conn.execute("SELECT * FROM evaluations WHERE status='pending' ORDER BY created_at LIMIT ? OFFSET ?",
                                (limit, offset))):
        out.append(evaluation_packet(conn, ev["id"]))
    return out


def evaluation_packet(conn, evaluation_id: str) -> dict:
    """Everything an Examiner needs: the learner's original response, the item, objective and rubric.
    Deliberately excludes the Tutor's notes so judgements rest on objective criteria and evidence."""
    ev = row(conn.execute("SELECT * FROM evaluations WHERE id=?", (evaluation_id,)))
    if not ev:
        raise LearningError(f"unknown evaluation '{evaluation_id}'")
    resp = row(conn.execute("SELECT * FROM responses WHERE id=?", (ev["response_id"],)))
    item, rubric = None, None
    if resp["assessment_id"]:
        d = assessment_definition(conn, resp["assessment_id"], resp["assessment_version"])
        item = next((i for i in d["assessment"]["items"] if i["id"] == resp["item_id"]), None)
        if item and item.get("rubric_id"):
            rubric = d["rubrics"].get(item["rubric_id"])
    objective = row(conn.execute("SELECT * FROM objectives WHERE id=?", (ev["objective_id"],))) if ev["objective_id"] else None
    concept_objectives = []
    if not objective and resp["concept_id"]:
        concept_objectives = rows(conn.execute("SELECT * FROM objectives WHERE concept_id=?", (resp["concept_id"],)))
    hints = rows(conn.execute("SELECT level, created_at FROM hints WHERE session_id=? AND item_id=? ORDER BY level",
                              (resp["session_id"], resp["item_id"]))) if resp["item_id"] else []
    return {
        "evaluation": ev, "response": {**resp, "response": json.loads(resp["response_json"])["response"]},
        "item": item, "rubric": rubric, "objective": objective, "candidate_objectives": concept_objectives,
        "hints_used": hints,
        "open_misconceptions": rows(conn.execute(
            "SELECT id, description, status FROM misconceptions WHERE concept_id=? AND status!='resolved'",
            (resp["concept_id"],))) if resp["concept_id"] else [],
    }


def finalize_evaluation(conn, evaluation_id: str, outcome: str, rationale: str, evaluator: str,
                        objective_id: str | None = None, score: float | None = None, limitations: str = "",
                        feedback: str = "", assistance_level: int | None = None, evaluator_type: str = "agent",
                        evidence_refs: list | None = None, misconceptions: list[dict] | None = None) -> dict:
    """Record an Examiner judgement. A pending evaluation is finalised once; a final one is superseded
    by a new row (re-evaluation), so the original judgement and its provenance remain."""
    if outcome not in ("met", "partially_met", "not_met"):
        raise LearningError("outcome must be met, partially_met or not_met")
    if not rationale.strip() or not evaluator.strip():
        raise LearningError("an evaluation needs a rationale and an evaluator identity")
    if evaluator_type not in ("agent", "human"):
        raise LearningError("evaluator_type must be agent or human")
    with transaction(conn):
        ev = row(conn.execute("SELECT * FROM evaluations WHERE id=?", (evaluation_id,)))
        if not ev:
            raise LearningError(f"unknown evaluation '{evaluation_id}'")
        if ev["status"] == "superseded":
            raise LearningError("this evaluation was superseded; re-evaluate the latest one")
        objective_id = objective_id or ev["objective_id"]
        if not objective_id:
            raise LearningError("choose the objective this evidence demonstrates (objective_id)")
        if not conn.execute("SELECT 1 FROM objectives WHERE id=?", (objective_id,)).fetchone():
            raise LearningError(f"unknown objective '{objective_id}'")
        resp = row(conn.execute("SELECT * FROM responses WHERE id=?", (ev["response_id"],)))
        assistance = ev["assistance_level"] if assistance_level is None else max(assistance_level, ev["assistance_level"])
        now = utcnow()
        values = (outcome, score, 1 if assistance == 0 else 0, assistance, evaluator_type, evaluator, rationale,
                  limitations, feedback, dumps(evidence_refs or [resp["id"]]), now)
        if ev["status"] == "pending":
            conn.execute("UPDATE evaluations SET outcome=?, score=?, independent=?, assistance_level=?, evaluator_type=?,"
                         " evaluator=?, rationale=?, limitations=?, feedback=?, evidence_refs_json=?, finalized_at=?,"
                         " status='final', objective_id=? WHERE id=?", (*values, objective_id, evaluation_id))
            final_id = evaluation_id
        else:
            final_id = new_id("EV")
            conn.execute(
                "INSERT INTO evaluations (outcome, score, independent, assistance_level, evaluator_type, evaluator,"
                " rationale, limitations, feedback, evidence_refs_json, finalized_at, id, response_id, objective_id,"
                " status, evidence_format, rubric_id, rubric_version, evaluation_version, supersedes_id, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,'final',?,?,?,?,?,?)",
                (*values, final_id, ev["response_id"], objective_id, ev["evidence_format"], ev["rubric_id"],
                 ev["rubric_version"], ev["evaluation_version"] + 1, evaluation_id, now))
            conn.execute("UPDATE evaluations SET status='superseded' WHERE id=?", (evaluation_id,))
            if ev["objective_id"] and ev["objective_id"] != objective_id:
                refresh_mastery(conn, ev["objective_id"])
        _internal_event(conn, "assessment_evaluated", resp["session_id"], None, None,
                        {"evaluation_id": final_id, "outcome": outcome, "evaluator": evaluator}, "agent")
        for m in misconceptions or []:
            record_misconception(conn, concept_id=m.get("concept_id") or resp["concept_id"] or _concept_of(conn, objective_id),
                                 description=m["description"], correction=m.get("correction", ""),
                                 remediation=m.get("remediation", ""), severity=m.get("severity", "medium"),
                                 objective_id=objective_id, response_id=resp["id"], evaluation_id=final_id)
        refresh_mastery(conn, objective_id)
        review.on_evaluation(conn, final_id)
        if resp["session_id"]:
            s = conn.execute("SELECT state FROM sessions WHERE id=?", (resp["session_id"],)).fetchone()
            left = conn.execute("SELECT COUNT(*) FROM evaluations e JOIN responses r ON r.id=e.response_id"
                                " WHERE r.session_id=? AND e.status='pending'", (resp["session_id"],)).fetchone()[0]
            if s and s[0] == "awaiting_assessment" and not left:
                _transition(conn, resp["session_id"], "assessed")
    return row(conn.execute("SELECT * FROM evaluations WHERE id=?", (final_id,)))


def _concept_of(conn, objective_id: str) -> str:
    return conn.execute("SELECT concept_id FROM objectives WHERE id=?", (objective_id,)).fetchone()[0]


def record_agent_response(conn, session_id: str, kind: str, text: str, objective_id: str | None,
                          concept_id: str | None = None, question_id: str | None = None) -> dict:
    """Evidence captured in conversation (oral-style questioning, teach-back, Feynman in chat).
    Stored exactly like browser evidence: a raw event + response + pending evaluation."""
    if kind not in ("oral", "feynman", "teach_back", "practice", "reflection", "answer"):
        raise LearningError("kind must be oral, feynman, teach_back, practice, reflection or answer")
    with transaction(conn):
        s = get_session(conn, session_id)
        if s["state"] not in ("active", "paused"):
            raise LearningError(f"session {session_id} is {s['state']}")
        if objective_id and not conn.execute("SELECT 1 FROM objectives WHERE id=?", (objective_id,)).fetchone():
            raise LearningError(f"unknown objective '{objective_id}'")
        event_type = "reflection_submitted" if kind == "reflection" else "feynman_submitted" if kind == "feynman" \
            else "practice_submitted" if kind == "practice" else "quiz_answered"
        eid = _internal_event(conn, event_type, session_id, s["lesson_id"], s["lesson_version"],
                              {"response": text, "channel": "conversation", "kind": kind}, "agent")
        if objective_id and not concept_id:
            concept_id = _concept_of(conn, objective_id)
        rid = new_id("R")
        conn.execute("INSERT INTO responses (id, event_id, session_id, kind, item_id, objective_id, concept_id,"
                     " response_json, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                     (rid, eid, session_id, kind, question_id, objective_id, concept_id, dumps({"response": text}),
                      utcnow()))
        evaluation_id = None
        if kind != "reflection":
            evaluation_id = _create_evaluation(conn, rid, None, objective_id, None, None, 0, "production")
    return {"response_id": rid, "evaluation_id": evaluation_id}


# ---------------------------------------------------------------- learner model

STATUSES = ("unassessed", "insufficient_evidence", "developing", "demonstrated", "demonstrated_independently",
            "requires_review")


def derive_status(conn, objective_id: str) -> tuple[str, str, list[str]]:
    """Deterministic objective status. Definitions (also in ARCHITECTURE.md):

    unassessed                 no evidence of any kind for this objective.
    insufficient_evidence      evidence exists but cannot support a judgement at this objective's Bloom level:
                               only pending evaluations, or only recognition (multiple-choice style) evidence
                               for an objective above 'remember'.
    developing                 the latest valid evidence is not_met / partially_met and the objective was
                               never demonstrated.
    demonstrated               the latest valid evidence is 'met', with some assistance (hints >= 1 or prompting).
    demonstrated_independently the latest valid evidence is 'met' without assistance.
    requires_review            the objective was demonstrated earlier, but later evidence is weaker, a linked
                               review lapsed (rated 'Again'), or a scheduled reassessment is overdue.
    """
    obj = row(conn.execute("SELECT * FROM objectives WHERE id=?", (objective_id,)))
    if not obj:
        return "unassessed", "Objective not registered.", []
    evals = rows(conn.execute(
        "SELECT e.*, r.created_at AS response_at, ev.occurred_at AS evidence_at FROM evaluations e"
        " JOIN responses r ON r.id=e.response_id JOIN events ev ON ev.event_id=r.event_id"
        " WHERE e.objective_id=? AND e.status!='superseded' ORDER BY ev.occurred_at, e.created_at", (objective_id,)))
    if not evals:
        return "unassessed", "No evidence yet. Absence of evidence is not evidence of inability.", []
    final = [e for e in evals if e["status"] == "final"]
    valid = [e for e in final if e["evidence_format"] == "production" or obj["bloom"] == "remember"]
    if not valid:
        pending = [e["id"] for e in evals if e["status"] == "pending"]
        if pending:
            return "insufficient_evidence", f"{len(pending)} response(s) await evaluation.", [e["id"] for e in evals]
        return ("insufficient_evidence",
                f"Only recognition evidence (e.g. multiple choice) so far; '{obj['bloom']}' needs the learner to "
                f"produce an answer, explanation or solution.", [e["id"] for e in final])
    latest = valid[-1]
    ever_met = [e for e in valid if e["outcome"] == "met"]
    refs = [e["id"] for e in valid[-3:]]
    if latest["outcome"] != "met":
        if ever_met:
            return ("requires_review", f"Demonstrated before ({ever_met[-1]['id']}) but the latest evidence is "
                    f"{latest['outcome'].replace('_', ' ')}.", refs)
        return "developing", f"Latest evidence is {latest['outcome'].replace('_', ' ')}.", refs
    lapse = review.objective_lapse(conn, objective_id, latest["evidence_at"], latest["response_id"])
    if lapse:
        return "requires_review", lapse["reason"], refs + lapse["refs"]
    if latest["independent"]:
        return "demonstrated_independently", "Met without hints or prompting.", refs
    return "demonstrated", f"Met with assistance (hint level {latest['assistance_level']}).", refs


def refresh_mastery(conn, objective_id: str) -> dict:
    status, rationale, refs = derive_status(conn, objective_id)
    conn.execute("INSERT INTO objective_mastery VALUES (?,?,?,?,?) ON CONFLICT(objective_id) DO UPDATE SET"
                 " status=excluded.status, rationale=excluded.rationale, evidence_json=excluded.evidence_json,"
                 " updated_at=excluded.updated_at", (objective_id, status, rationale, dumps(refs), utcnow()))
    return {"objective_id": objective_id, "status": status, "rationale": rationale, "evidence": refs}


def refresh_all_mastery(conn) -> None:
    with transaction(conn):
        for r in conn.execute("SELECT id FROM objectives").fetchall():
            refresh_mastery(conn, r[0])


def mastery(conn, concept_id: str | None = None) -> list[dict]:
    q = ("SELECT o.*, COALESCE(m.status,'unassessed') AS status, COALESCE(m.rationale,'No evidence yet.') AS rationale,"
         " COALESCE(m.evidence_json,'[]') AS evidence_json FROM objectives o LEFT JOIN objective_mastery m"
         " ON m.objective_id=o.id")
    args = ()
    if concept_id:
        q += " WHERE o.concept_id=?"
        args = (concept_id,)
    out = rows(conn.execute(q + " ORDER BY o.lesson_id, o.id", args))
    for o in out:
        o["evidence"] = json.loads(o.pop("evidence_json"))
    return out


# ---------------------------------------------------------------- misconceptions

def record_misconception(conn, concept_id: str, description: str, correction: str = "", remediation: str = "",
                         severity: str = "medium", objective_id: str | None = None, response_id: str | None = None,
                         evaluation_id: str | None = None) -> dict:
    if not description.strip():
        raise LearningError("describe the misconception")
    if not conn.execute("SELECT 1 FROM concepts WHERE id=?", (concept_id,)).fetchone():
        raise LearningError(f"unknown concept '{concept_id}'")
    if severity not in ("low", "medium", "high"):
        raise LearningError("severity must be low, medium or high")
    with transaction(conn):
        now = utcnow()
        excerpt = ""
        session_id = None
        if response_id:
            r = row(conn.execute("SELECT * FROM responses WHERE id=?", (response_id,)))
            if not r:
                raise LearningError(f"unknown response '{response_id}'")
            excerpt = str(json.loads(r["response_json"])["response"])[:1000]
            session_id = r["session_id"]
        same = [m for m in rows(conn.execute("SELECT * FROM misconceptions WHERE concept_id=?", (concept_id,)))
                if normalise(m["description"]) == normalise(description)]
        if same:
            m = same[0]
            kind = "reopened" if m["status"] == "resolved" else "observed"
            conn.execute("UPDATE misconceptions SET last_observed_at=?, status=CASE WHEN status='resolved' THEN 'open'"
                         " ELSE status END, resolved_at=NULL, resolution_evaluation_id=NULL WHERE id=?", (now, m["id"]))
            mid = m["id"]
        else:
            n = conn.execute("SELECT COUNT(*) FROM misconceptions").fetchone()[0] + 1
            mid = f"M-{n:03d}"
            while conn.execute("SELECT 1 FROM misconceptions WHERE id=?", (mid,)).fetchone():
                n += 1
                mid = f"M-{n:03d}"
            conn.execute("INSERT INTO misconceptions (id, concept_id, objective_id, description, learner_excerpt,"
                         " correction, remediation, severity, status, first_observed_at, last_observed_at)"
                         " VALUES (?,?,?,?,?,?,?,?,'open',?,?)",
                         (mid, concept_id, objective_id, description, excerpt, correction, remediation, severity, now, now))
            kind = "observed"
        conn.execute("INSERT INTO misconception_observations (misconception_id, kind, response_id, evaluation_id,"
                     " session_id, note, created_at) VALUES (?,?,?,?,?,?,?)",
                     (mid, kind, response_id, evaluation_id, session_id, "", now))
        review.schedule_misconception(conn, mid)
    return get_misconception(conn, mid)


def assign_remediation(conn, misconception_id: str, remediation: str) -> dict:
    with transaction(conn):
        m = get_misconception(conn, misconception_id)
        if m["status"] == "resolved":
            raise LearningError("misconception is already resolved")
        conn.execute("UPDATE misconceptions SET remediation=?, status='remediating' WHERE id=?", (remediation, misconception_id))
        conn.execute("INSERT INTO misconception_observations (misconception_id, kind, note, created_at)"
                     " VALUES (?,?,?,?)", (misconception_id, "remediation_assigned", remediation, utcnow()))
    return get_misconception(conn, misconception_id)


def resolve_misconception(conn, misconception_id: str, evaluation_id: str, note: str = "") -> dict:
    """Resolution needs fresh evidence: a final 'met' evaluation of a learner-produced response about the same
    concept, given after the misconception was last observed and in a different session. Showing the
    correction is never enough."""
    with transaction(conn):
        m = get_misconception(conn, misconception_id)
        ev = row(conn.execute("SELECT e.*, r.created_at AS response_at, r.session_id, r.concept_id AS r_concept"
                              " FROM evaluations e JOIN responses r ON r.id=e.response_id WHERE e.id=?", (evaluation_id,)))
        problems = []
        if not ev:
            raise LearningError(f"unknown evaluation '{evaluation_id}'")
        concept = ev["r_concept"] or (_concept_of(conn, ev["objective_id"]) if ev["objective_id"] else None)
        if ev["status"] != "final" or ev["outcome"] != "met":
            problems.append("the evaluation must be final with outcome 'met'")
        if ev["evidence_format"] != "production":
            problems.append("recognition answers (multiple choice) cannot show the learner can correct it unaided")
        if concept != m["concept_id"]:
            problems.append(f"the evidence is about '{concept}', not '{m['concept_id']}'")
        if ev["response_at"] <= m["last_observed_at"]:
            problems.append("the evidence predates the latest observation of the misconception")
        observed_sessions = {o["session_id"] for o in m["history"] if o["kind"] in ("observed", "reopened")}
        if ev["session_id"] in observed_sessions:
            problems.append("the evidence comes from the same session where the misconception was observed; "
                            "reassess after a delay")
        if problems:
            conn.execute("INSERT INTO misconception_observations (misconception_id, kind, evaluation_id, note, created_at)"
                         " VALUES (?,?,?,?,?)", (misconception_id, "reassessed", evaluation_id,
                                                 "not resolved: " + "; ".join(problems), utcnow()))
        else:
            now = utcnow()
            conn.execute("UPDATE misconceptions SET status='resolved', resolved_at=?, resolution_evaluation_id=? WHERE id=?",
                         (now, evaluation_id, misconception_id))
            conn.execute("INSERT INTO misconception_observations (misconception_id, kind, evaluation_id, note, created_at)"
                         " VALUES (?,?,?,?,?)", (misconception_id, "resolved", evaluation_id, note, now))
            conn.execute("UPDATE review_items SET status='retired' WHERE misconception_id=?", (misconception_id,))
    if problems:
        raise LearningError("cannot resolve yet: " + "; ".join(problems))
    return get_misconception(conn, misconception_id)


def get_misconception(conn, misconception_id: str) -> dict:
    m = row(conn.execute("SELECT * FROM misconceptions WHERE id=?", (misconception_id,)))
    if not m:
        raise LearningError(f"unknown misconception '{misconception_id}'")
    m["history"] = rows(conn.execute("SELECT * FROM misconception_observations WHERE misconception_id=? ORDER BY id",
                                     (misconception_id,)))
    return m


def list_misconceptions(conn, status: str | None = None, concept_id: str | None = None) -> list[dict]:
    q, args = "SELECT id FROM misconceptions WHERE 1=1", []
    if status:
        q += " AND status=?"
        args.append(status)
    if concept_id:
        q += " AND concept_id=?"
        args.append(concept_id)
    order = " ORDER BY CASE severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, last_observed_at DESC"
    return [get_misconception(conn, r[0]) for r in conn.execute(q + order, args)]
