"""HTTP API behaviour and the security boundary (Scenario H, server side)."""
import pytest
from fastapi.testclient import TestClient

from conftest import event
from learning_os.api import capability, create_app
from learning_os.config import load_workspace

BASE = "http://127.0.0.1:8765"


@pytest.fixture
def api(ws_root):
    ws = load_workspace(ws_root)
    client = TestClient(create_app(ws_root), base_url=BASE)
    client.headers["X-LOS-Token"] = ws.token("portal-token")
    client.ws = ws
    return client


def agent(api):
    return {"X-LOS-Agent-Token": api.ws.token("agent-token")}


def start(api, lesson="network-isolation"):
    r = api.post("/api/sessions", json={"kind": "lesson", "lesson_id": lesson})
    assert r.status_code == 200, r.text
    return r.json()["id"]


# ---------------------------------------------------------------- functional

def test_health_needs_no_token(api):
    assert TestClient(api.app, base_url=BASE).get("/api/health").json()["ok"] is True


def test_overview_curriculum_and_lesson(api):
    assert api.get("/api/overview").json()["recommendations"][0]["kind"] == "start_lesson"
    cur = api.get("/api/curriculum").json()
    assert [l["id"] for l in cur["lessons"]] == ["network-isolation", "connectivity-troubleshooting"]
    assert cur["lessons"][1]["unmet_prerequisites"] == ["network-isolation"]
    assert cur["plan"]["modules"]["troubleshooting"]["serves"] == ["diagnose-independently"]
    assert cur["plan"]["requirements"] is None  # not discovered yet in a fresh example workspace
    lesson = api.get("/api/lessons/network-isolation").json()
    assert lesson["artifact_base"].startswith("/artifacts/") and all(a["type"] != "assessment" for a in lesson["artifacts"])
    practice = api.get("/api/lessons/connectivity-troubleshooting").json()["practice_files"]
    paths = {p["path"] for p in practice}
    assert "practice/compose.yaml" in paths and not any("solution" in p for p in paths)


def test_event_batch_and_duplicate_delivery(api):
    sid = start(api)
    e = event("quiz_answered", sid, "q-localhost", answer="c")
    r1 = api.post("/api/events", json={"events": [e, e]}).json()["results"]
    assert [r["status"] for r in r1] == ["accepted", "duplicate"]
    r2 = api.post("/api/events", json={"events": [e]}).json()["results"]
    assert r2[0]["status"] == "duplicate"
    assert len([x for x in api.get(f"/api/events?session_id={sid}").json() if x["event_type"] == "quiz_answered"]) == 1


def test_assessment_flow_over_http(api):
    sid = start(api)
    public = api.get("/api/assessments/network-isolation-final").json()
    assert "answer" not in public["items"][0]
    attempt = api.post("/api/assessments/network-isolation-final/attempts", json={"session_id": sid}).json()
    e = event("quiz_answered", sid, "s-user-defined", answer=["a", "b"], attempt_id=attempt["id"])
    assert api.post("/api/events", json={"events": [e]}).json()["results"][0]["result"]["status"] == "recorded"
    done = api.post("/api/events", json={"events": [event("assessment_submitted", sid, attempt_id=attempt["id"])]})
    assert done.json()["results"][0]["result"]["met"] == 1
    assert api.get(f"/api/attempts/{attempt['id']}").json()["attempt"]["status"] == "submitted"


def test_agent_processes_pending_evaluation(api):
    sid = start(api)
    api.post("/api/events", json={"events": [event("feynman_submitted", sid, "f-namespace", response="my words")]})
    pending = api.get("/api/evaluations?status=pending").json()
    eid = pending[0]["id"]
    # The portal token cannot read packets or record judgements: that is the Examiner's job.
    assert api.get(f"/api/evaluations/{eid}/packet").status_code == 403
    body = {"outcome": "met", "rationale": "ok", "evaluator": "test-agent"}
    assert api.post(f"/api/evaluations/{eid}", json=body).status_code == 403
    assert api.get(f"/api/evaluations/{eid}/packet", headers=agent(api)).json()["rubric"]["id"] == "r-namespace"
    r = api.post(f"/api/evaluations/{eid}", json=body, headers=agent(api))
    assert r.status_code == 200 and r.json()["status"] == "final"
    statuses = {m["id"]: m["status"] for m in api.get("/api/mastery").json()}
    assert statuses["understand-isolation"] == "demonstrated_independently"


def test_learner_settings_backup_export_delete(api):
    r = api.put("/api/learner", json={"display_name": "Ada", "weekly_minutes": 90, "preferences": {"theme": "dark"}})
    assert r.json()["display_name"] == "Ada"
    assert api.put("/api/learner", json={"weekly_minutes": -5}).status_code == 422
    b = api.post("/api/backups").json()
    assert b["name"] in {x["name"] for x in api.get("/api/backups").json()}
    assert api.post("/api/backups/restore", json={"name": b["name"], "confirm": "nope"}).status_code == 400
    assert api.post("/api/backups/restore", json={"name": "../../x.db", "confirm": "RESTORE"}).status_code == 422
    assert api.post("/api/backups/restore", json={"name": b["name"], "confirm": "RESTORE"}).status_code == 200
    exp = api.get("/api/export")
    assert exp.headers["content-type"] == "application/zip" and exp.content[:2] == b"PK"
    assert api.post("/api/privacy/delete", json={"confirm": "yes"}).status_code == 400
    assert api.post("/api/privacy/delete", json={"confirm": "DELETE MY LEARNING DATA"}).status_code == 200


# ---------------------------------------------------------------- security

def test_api_requires_token(api):
    anon = TestClient(api.app, base_url=BASE)
    assert anon.get("/api/overview").status_code == 401
    assert anon.get("/api/overview", headers={"X-LOS-Token": "wrong"}).status_code == 401
    assert anon.post("/api/events", json={"events": [{}]}).status_code == 401


def test_dns_rebinding_host_rejected(api):
    evil = TestClient(api.app, base_url="http://evil.example:8765")
    evil.headers.update(api.headers)
    assert evil.get("/api/overview").status_code == 421
    assert evil.get("/").status_code == 421


@pytest.mark.parametrize("headers", [{"Origin": "https://evil.example"}, {"Origin": "null"},
                                     {"Sec-Fetch-Site": "cross-site"}])
def test_cross_origin_state_changes_rejected(api, headers):
    sid = start(api)
    r = api.post("/api/events", json={"events": [event("lesson_started", sid)]}, headers=headers)
    assert r.status_code == 403


def test_same_origin_post_allowed(api):
    r = api.post("/api/sessions", json={"kind": "review"}, headers={"Origin": BASE, "Sec-Fetch-Site": "same-origin"})
    assert r.status_code == 200


def test_request_size_limited(api):
    r = api.post("/api/events", content=b"{" + b" " * 1_100_000 + b"}", headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_browser_cannot_record_evaluations_or_mastery(api):
    sid = start(api)
    forged = event("assessment_evaluated", sid, outcome="met", objective_id="understand-isolation")
    assert api.post("/api/events", json={"events": [forged]}).json()["results"][0]["status"] == "rejected"
    assert api.post("/api/misconceptions", json={"concept_id": "network-namespace", "description": "x"}).status_code == 403
    assert api.post("/api/agent/responses", json={"session_id": sid, "kind": "oral", "text": "x"}).status_code == 403
    assert all(m["status"] == "unassessed" for m in api.get("/api/mastery").json())


def artifact(api, path, lesson="network-isolation", cap=None):
    cap = cap or capability(api.ws.token("portal-token"), lesson)
    return TestClient(api.app, base_url=BASE).get(f"/artifacts/{cap}/{lesson}/{path}")


def test_artifact_served_with_sandbox_csp(api):
    r = artifact(api, "lesson.html")
    assert r.status_code == 200
    csp = r.headers["content-security-policy"]
    assert csp.startswith("sandbox allow-scripts;") and "allow-same-origin" not in csp
    assert "connect-src 'none'" in csp and "form-action 'none'" in csp


@pytest.mark.parametrize("path", [
    "assessment.json", "flashcards.json", "manifest.yaml", "notes.md", "../02-connectivity-troubleshooting/notes.md",
    "..%2F..%2Flearning.yaml", "%2e%2e/%2e%2e/memory/learning.db", "../../memory/.runtime/portal-token",
    "C:/Windows/win.ini", "/etc/passwd", "....//....//learning.yaml",
])
def test_artifact_traversal_and_hidden_files_blocked(api, path):
    assert artifact(api, path).status_code == 404


def test_practice_solutions_never_served(api):
    for p in ["practice/solutions/solution.md", "practice/compose.yaml"]:
        assert artifact(api, p, lesson="connectivity-troubleshooting").status_code == 404


def test_artifact_requires_lesson_capability(api):
    assert artifact(api, "lesson.html", cap="0" * 32).status_code == 404
    other = capability(api.ws.token("portal-token"), "connectivity-troubleshooting")
    assert artifact(api, "lesson.html", cap=other).status_code == 404


def test_portal_page_has_strict_csp_and_token(api, monkeypatch, tmp_path):
    from learning_os import api as api_mod
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text('<meta name="los-token" content="__LOS_TOKEN__">', encoding="utf-8")
    monkeypatch.setattr(api_mod, "PORTAL_DIST", dist)
    r = TestClient(api.app, base_url=BASE).get("/")
    assert api.ws.token("portal-token") in r.text
    csp = r.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in csp and "script-src 'self'" in csp
    assert api.ws.token("agent-token") not in r.text


def test_static_sdk_route_does_not_traverse(api):
    anon = TestClient(api.app, base_url=BASE)
    assert anon.get("/sdk/..%2F..%2Fserver%2Fpyproject.toml").status_code == 404
    assert anon.get("/assets/..%2Findex.html").status_code == 404
