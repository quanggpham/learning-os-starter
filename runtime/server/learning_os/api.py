"""Local HTTP runtime: serves the portal, sandboxed artifacts and the JSON API.

Trust model (ARCHITECTURE.md "Security"):
* loopback bind; Host allowlist (DNS rebinding); Origin/Sec-Fetch-Site checks on unsafe methods;
* /api needs X-LOS-Token (injected into the portal page only); agent-only operations need X-LOS-Agent-Token,
  which exists only in memory/.runtime/ and never reaches a browser;
* lessons are served under a per-lesson capability path with a CSP that forces an opaque-origin sandbox and
  blocks network access, so lesson code cannot call this API or read portal state;
* answer keys, rubrics' alternatives, hints and solutions are never served as files.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

from . import __version__, insights, learning, ops, requirements, review
from .config import Workspace, load_workspace
from .content import assessment_definition, lesson_manifest, practice_files, public_assessment, resolve_artifact
from .db import connect, migrate, rows

log = logging.getLogger("learning_os")
RUNTIME_DIR = Path(__file__).resolve().parents[2]
PORTAL_DIST = RUNTIME_DIR / "portal" / "dist"
SDK_DIST = RUNTIME_DIR / "sdk" / "dist"
MAX_BODY = 1_000_000
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}

PORTAL_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
              "connect-src 'self'; frame-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
              "frame-ancestors 'none'")


def artifact_csp(own: str) -> str:
    # 'sandbox allow-scripts' makes the document opaque-origin even if opened outside the portal iframe.
    src = f"'self' {own}"
    return (f"sandbox allow-scripts; default-src 'none'; script-src {src} 'unsafe-inline'; "
            f"style-src {src} 'unsafe-inline'; img-src {src} data: blob:; media-src {src} data: blob:; "
            f"font-src {src}; connect-src 'none'; form-action 'none'; base-uri 'none'; frame-src 'none'; "
            f"worker-src 'none'; frame-ancestors 'self'")


class SecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, ws: Workspace, extra_hosts: set[str]):
        super().__init__(app)
        port = ws.port
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"} | extra_hosts
        self.origins = {f"http://{h}" for h in self.hosts}
        self.token = ws.token("portal-token")
        self.agent_token = ws.token("agent-token")

    async def dispatch(self, request: Request, call_next):
        host = request.headers.get("host", "")
        if host not in self.hosts:
            return JSONResponse({"detail": "host not allowed"}, status_code=421)
        if request.method in UNSAFE:
            origin = request.headers.get("origin")
            if origin is not None and origin not in self.origins:  # includes "null" from sandboxed frames
                return JSONResponse({"detail": "cross-origin request refused"}, status_code=403)
            if request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
                return JSONResponse({"detail": "cross-site request refused"}, status_code=403)
            length = request.headers.get("content-length")
            if length is None and request.headers.get("transfer-encoding"):
                return JSONResponse({"detail": "send a Content-Length"}, status_code=411)
            if length and int(length) > MAX_BODY:
                return JSONResponse({"detail": "request too large"}, status_code=413)
        path = request.url.path
        if path.startswith("/api/") and path != "/api/health":
            supplied = request.headers.get("x-los-token", "")
            agent = request.headers.get("x-los-agent-token", "")
            is_agent = bool(agent) and hmac.compare_digest(agent, self.agent_token)
            if not is_agent and not hmac.compare_digest(supplied, self.token):
                return JSONResponse({"detail": "missing or invalid token"}, status_code=401)
            request.state.is_agent = is_agent
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        return response


# Request bodies (module level so FastAPI can resolve the postponed annotations).

class LearnerUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=200)
    language: str | None = Field(default=None, max_length=40)
    weekly_minutes: int | None = Field(default=None, ge=0, le=10080)
    prior_knowledge: str | None = Field(default=None, max_length=5000)
    intended_outcomes: str | None = Field(default=None, max_length=5000)
    constraints: str | None = Field(default=None, max_length=5000)
    preferences: dict[str, Any] | None = None
    goals: list[dict] | None = None


class NewSession(BaseModel):
    kind: str
    lesson_id: str | None = None


class Transition(BaseModel):
    to: str


class EventBatch(BaseModel):
    events: list[dict] = Field(min_length=1, max_length=100)


class NewAttempt(BaseModel):
    session_id: str


class Finalize(BaseModel):
    outcome: str
    rationale: str = Field(min_length=1, max_length=20000)
    evaluator: str = Field(min_length=1, max_length=200)
    objective_id: str | None = None
    score: float | None = Field(default=None, ge=0, le=1)
    limitations: str = ""
    feedback: str = ""
    assistance_level: int | None = Field(default=None, ge=0, le=5)
    misconceptions: list[dict] = []


class NewMisconception(BaseModel):
    concept_id: str
    description: str
    correction: str = ""
    remediation: str = ""
    severity: str = "medium"
    objective_id: str | None = None
    response_id: str | None = None


class Resolve(BaseModel):
    evaluation_id: str
    note: str = ""


class RestoreReq(BaseModel):
    name: str
    confirm: str


class DeleteReq(BaseModel):
    confirm: str
    include_backups: bool = False


class AgentResponse(BaseModel):
    session_id: str
    kind: str
    text: str = Field(min_length=1, max_length=20000)
    objective_id: str | None = None
    concept_id: str | None = None


def capability(token: str, lesson_id: str) -> str:
    return hmac.new(token.encode(), f"artifact:{lesson_id}".encode(), hashlib.sha256).hexdigest()[:32]


def create_app(root: Path | None = None, extra_hosts: set[str] | None = None, port: int | None = None) -> FastAPI:
    ws = load_workspace(root)
    if port:
        ws.config.setdefault("runtime", {})["port"] = port
    with connect(ws.db_path) as c0:
        migrate(c0)
        ops.maybe_sync(ws, c0, force=True)
    token = ws.token("portal-token")

    @asynccontextmanager
    async def lifespan(app):
        log.info("Learning OS %s serving workspace %s", __version__, ws.root)
        yield

    app = FastAPI(title="Learning OS runtime", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None,
                  openapi_url="/api/openapi.json")
    app.add_middleware(SecurityMiddleware, ws=ws, extra_hosts=extra_hosts or set())

    def db():
        conn = connect(ws.db_path)
        try:
            ops.maybe_sync(ws, conn)
            yield conn
        finally:
            conn.close()

    def agent_only(request: Request):
        if not getattr(request.state, "is_agent", False):
            raise HTTPException(403, "this operation is reserved for the learning agent (X-LOS-Agent-Token)")

    @app.exception_handler(learning.LearningError)
    async def learning_error(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(ValueError)
    async def value_error(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    # ------------------------------------------------------------ static: portal, sdk, artifacts

    @app.get("/", response_class=HTMLResponse)
    def portal_index():
        index = PORTAL_DIST / "index.html"
        if not index.exists():
            return HTMLResponse("<h1>Learning OS</h1><p>The portal is not built yet. Run <code>python bootstrap.py</code>"
                                " (or <code>npm run build</code>) and reload.</p>", status_code=503)
        html = index.read_text(encoding="utf-8").replace("__LOS_TOKEN__", token)
        return HTMLResponse(html, headers={"Content-Security-Policy": PORTAL_CSP})

    @app.get("/assets/{name}")
    def portal_asset(name: str):
        return _static(PORTAL_DIST / "assets", name)

    @app.get("/sdk/{name}")
    def sdk_file(name: str):
        # Public, non-secret files lessons load: the lesson SDK and the shared lesson stylesheet.
        return _static(SDK_DIST, name, extra={"Cross-Origin-Resource-Policy": "cross-origin"})

    @app.get("/artifacts/{cap}/{lesson_id}/{rel_path:path}")
    def artifact(cap: str, lesson_id: str, rel_path: str, request: Request, conn=Depends(db)):
        if not hmac.compare_digest(cap, capability(token, lesson_id)):
            raise HTTPException(404, "not found")
        path = resolve_artifact(ws.root, conn, lesson_id, rel_path)
        if not path:
            raise HTTPException(404, "not found")
        media = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return FileResponse(path, media_type=media, headers={
            "Content-Security-Policy": artifact_csp(f"http://{request.headers['host']}"),
            "Cross-Origin-Resource-Policy": "cross-origin"})

    # ------------------------------------------------------------ state

    @app.get("/api/health")
    def health():
        return {"ok": True, "version": __version__}

    @app.get("/api/runtime")
    def runtime(conn=Depends(db)):
        return {"version": __version__, "workspace": ws.root.name, "domain": ws.domain, "host": ws.host,
                "port": ws.port, "evaluation_mode": ws.config.get("evaluation", {}).get("mode", "manual"),
                "content": ops.maybe_sync(ws, conn)}

    @app.post("/api/content/rescan")
    def rescan(conn=Depends(db)):
        return ops.maybe_sync(ws, conn, force=True)

    @app.get("/api/overview")
    def overview(conn=Depends(db)):
        return insights.overview(conn)

    @app.get("/api/curriculum")
    def curriculum(conn=Depends(db)):
        return {**insights.curriculum(conn), "plan": requirements.plan(conn, ws.learning_dir / "curriculum.yaml")}

    @app.get("/api/lessons/{lesson_id}")
    def lesson(lesson_id: str, conn=Depends(db)):
        cur = insights.curriculum(conn)
        found = next((l for l in cur["lessons"] if l["id"] == lesson_id), None)
        if not found:
            raise HTTPException(404, "unknown lesson")
        base = f"/artifacts/{capability(token, lesson_id)}/{lesson_id}/"
        found["artifact_base"] = base
        found["resumable_session"] = learning.resumable_session(conn, lesson_id)
        found["sessions"] = learning.list_sessions(conn, lesson_id=lesson_id, limit=10)
        found["practice_files"] = practice_files(ws.root, conn, lesson_id)
        found["notes"] = [n for n in ops.knowledge(ws, conn)["notes"] if n["lesson_id"] == lesson_id]
        return found

    @app.get("/api/responses")
    def responses(item_id: str | None = None, assessment_id: str | None = None, limit: int = 20, conn=Depends(db)):
        """Previous attempts with their current (non-superseded) evaluation, newest first."""
        q = ("SELECT r.id, r.kind, r.item_id, r.assessment_id, r.session_id, r.attempt_number, r.max_hint_level,"
             " r.created_at, r.response_json, e.status, e.outcome, e.feedback, e.independent FROM responses r"
             " LEFT JOIN evaluations e ON e.response_id=r.id AND e.status!='superseded' WHERE 1=1")
        args: list = []
        if item_id:
            q += " AND r.item_id=?"
            args.append(item_id)
        if assessment_id:
            q += " AND r.assessment_id=?"
            args.append(assessment_id)
        out = rows(conn.execute(q + " ORDER BY r.created_at DESC LIMIT ?", (*args, min(limit, 100))))
        for r in out:
            r["response"] = json.loads(r.pop("response_json"))["response"]
        return out

    @app.get("/api/knowledge")
    def knowledge(conn=Depends(db)):
        return ops.knowledge(ws, conn)

    @app.get("/api/analytics")
    def analytics(conn=Depends(db)):
        return insights.analytics(conn)

    @app.get("/api/mastery")
    def mastery(concept_id: str | None = None, conn=Depends(db)):
        return learning.mastery(conn, concept_id)

    @app.get("/api/context")
    def context(focus: str | None = None, conn=Depends(db)):
        return insights.context(conn, ws, focus)

    # ------------------------------------------------------------ learner


    @app.get("/api/learner")
    def get_learner(conn=Depends(db)):
        return insights.learner(conn)

    @app.put("/api/learner")
    def put_learner(body: LearnerUpdate, conn=Depends(db)):
        return ops.update_learner(conn, body.model_dump(exclude_none=True))

    # ------------------------------------------------------------ sessions & events


    @app.post("/api/sessions")
    def new_session(body: NewSession, request: Request, conn=Depends(db)):
        return learning.create_session(conn, body.kind, body.lesson_id,
                                       origin="agent" if request.state.is_agent else "portal")

    @app.get("/api/sessions")
    def sessions(state: str | None = None, lesson_id: str | None = None, limit: int = 20, offset: int = 0,
                 conn=Depends(db)):
        return learning.list_sessions(conn, state, lesson_id, min(limit, 100), offset)

    @app.get("/api/sessions/{sid}")
    def session(sid: str, conn=Depends(db)):
        return learning.get_session(conn, sid)


    @app.post("/api/sessions/{sid}/transition")
    def transition(sid: str, body: Transition, conn=Depends(db)):
        return learning.transition_session(conn, sid, body.to)

    @app.put("/api/sessions/{sid}/resume-state")
    def resume_state(sid: str, body: dict, conn=Depends(db)):
        learning.save_resume_state(conn, sid, body)
        return {"ok": True}


    @app.post("/api/events")
    def events(body: EventBatch, request: Request, conn=Depends(db)):
        source = "agent" if request.state.is_agent else "portal"
        return {"results": [learning.ingest(conn, e, source) for e in body.events]}

    @app.get("/api/events")
    def list_events(session_id: str, limit: int = 100, offset: int = 0, conn=Depends(db)):
        return rows(conn.execute("SELECT * FROM events WHERE session_id=? ORDER BY occurred_at LIMIT ? OFFSET ?",
                                 (session_id, min(limit, 500), offset)))

    # ------------------------------------------------------------ assessments

    @app.get("/api/assessments")
    def assessments(conn=Depends(db)):
        out = rows(conn.execute("SELECT a.*, l.title AS lesson_title FROM assessments a JOIN lessons l ON l.id=a.lesson_id"
                                " WHERE l.active=1 ORDER BY l.position, a.id"))
        for a in out:
            d = assessment_definition(conn, a["id"])
            a["objectives"] = sorted({i["objective_id"] for i in d["assessment"]["items"]})
            a["attempts"] = rows(conn.execute("SELECT * FROM attempts WHERE assessment_id=? ORDER BY started_at DESC"
                                              " LIMIT 5", (a["id"],)))
        return out

    @app.get("/api/assessments/{aid}")
    def assessment(aid: str, conn=Depends(db)):
        d = assessment_definition(conn, aid)
        if not d:
            raise HTTPException(404, "unknown assessment")
        return public_assessment(d)


    @app.post("/api/assessments/{aid}/attempts")
    def new_attempt(aid: str, body: NewAttempt, conn=Depends(db)):
        return learning.start_attempt(conn, aid, body.session_id)

    @app.get("/api/attempts/{attempt_id}")
    def attempt(attempt_id: str, conn=Depends(db)):
        return learning.attempt_results(conn, attempt_id)

    @app.get("/api/evaluations")
    def evaluations(status: str = "final", limit: int = 30, offset: int = 0, conn=Depends(db)):
        return rows(conn.execute(
            "SELECT e.*, r.kind, r.item_id, r.assessment_id, r.session_id, o.description AS objective_description"
            " FROM evaluations e JOIN responses r ON r.id=e.response_id LEFT JOIN objectives o ON o.id=e.objective_id"
            " WHERE e.status=? ORDER BY e.created_at DESC LIMIT ? OFFSET ?", (status, min(limit, 100), offset)))

    @app.get("/api/evaluations/{eid}/packet", dependencies=[Depends(agent_only)])
    def packet(eid: str, conn=Depends(db)):
        return learning.evaluation_packet(conn, eid)


    @app.post("/api/evaluations/{eid}", dependencies=[Depends(agent_only)])
    def finalize(eid: str, body: Finalize, conn=Depends(db)):
        return learning.finalize_evaluation(conn, eid, **body.model_dump())

    # ------------------------------------------------------------ misconceptions

    @app.get("/api/misconceptions")
    def misconceptions(status: str | None = None, concept_id: str | None = None, conn=Depends(db)):
        return learning.list_misconceptions(conn, status, concept_id)


    @app.post("/api/misconceptions", dependencies=[Depends(agent_only)])
    def add_misconception(body: NewMisconception, conn=Depends(db)):
        return learning.record_misconception(conn, **body.model_dump())


    @app.post("/api/misconceptions/{mid}/resolve", dependencies=[Depends(agent_only)])
    def resolve(mid: str, body: Resolve, conn=Depends(db)):
        return learning.resolve_misconception(conn, mid, body.evaluation_id, body.note)

    # ------------------------------------------------------------ reviews

    @app.get("/api/reviews/due")
    def due(limit: int = 30, conn=Depends(db)):
        return review.due_items(conn, min(limit, 200))

    @app.get("/api/reviews/history")
    def review_history(limit: int = 50, offset: int = 0, conn=Depends(db)):
        return review.history(conn, min(limit, 200), offset)

    @app.post("/api/reviews/{item_id}/reveal")
    def reveal(item_id: str, conn=Depends(db)):
        # The portal calls this only after the learner has typed a recall attempt.
        item = review.get_item(conn, item_id)
        if not item or item["kind"] != "recall":
            raise HTTPException(404, "unknown recall item")
        return {"id": item_id, "answer": item["answer"]}

    # ------------------------------------------------------------ data ownership

    @app.get("/api/backups")
    def backups():
        return ops.list_backups(ws)

    @app.post("/api/backups")
    def make_backup(conn=Depends(db)):
        return ops.backup(ws, conn, "manual")


    @app.post("/api/backups/restore")
    def do_restore(body: RestoreReq, conn=Depends(db)):
        if body.confirm != "RESTORE":
            raise HTTPException(400, "type RESTORE to confirm")
        return ops.restore(ws, conn, ops.backup_path(ws, body.name))

    @app.get("/api/export")
    def export(conn=Depends(db)):
        return Response(ops.export_zip(ws, conn), media_type="application/zip",
                        headers={"Content-Disposition": 'attachment; filename="learning-os-export.zip"'})


    @app.post("/api/privacy/delete")
    def delete(body: DeleteReq, conn=Depends(db)):
        if body.confirm != "DELETE MY LEARNING DATA":
            raise HTTPException(400, "type DELETE MY LEARNING DATA to confirm")
        return ops.delete_learner_data(ws, conn, body.include_backups)

    # ------------------------------------------------------------ agent integration


    @app.post("/api/agent/responses", dependencies=[Depends(agent_only)])
    def agent_response(body: AgentResponse, conn=Depends(db)):
        return learning.record_agent_response(conn, **body.model_dump())

    @app.post("/api/context/refresh", dependencies=[Depends(agent_only)])
    def refresh_context(focus: str | None = None, conn=Depends(db)):
        return insights.write_memory_files(conn, ws, focus)

    return app


def _static(base: Path, name: str, extra: dict | None = None):
    target = (base / name).resolve()
    if not base.exists() or target.parent != base.resolve() or not target.is_file():
        raise HTTPException(404, "not found")
    return FileResponse(target, headers={"Cache-Control": "no-cache", **(extra or {})})
