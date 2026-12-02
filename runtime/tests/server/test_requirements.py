"""Learning requirements: versioned spec, curriculum traceability, and two learners getting different plans."""
import shutil
import sqlite3

import pytest
import yaml

from conftest import make_workspace
from learning_os import insights, learning, ops, requirements
from learning_os.requirements import RequirementsError

# Two learners, same subject (container networking), different needs.
BEGINNER = {  # wants a working local dev stack; troubleshooting depth is explicitly not wanted yet
    "schema_version": 1,
    "goals": [{"id": "run-local-stack", "description": "Run my web app and its database in containers on my laptop"}],
    "motivation": "My team moved local development to Docker Compose.",
    "current_capabilities": [{"description": "Has run single containers from tutorials", "basis": "self_reported"}],
    "target_competencies": [{"id": "explain-isolation", "description": "Explain why a container cannot reach "
                             "localhost services of another container", "bloom": "understand", "goal": "run-local-stack"},
                            {"id": "connect-services", "description": "Connect two services by name on a network",
                             "bloom": "apply", "goal": "run-local-stack"}],
    "scope": ["networks between containers on one machine"],
    "non_goals": ["production troubleshooting", "orchestration (Kubernetes)"],
    "constraints": {"weekly_minutes": 90, "notes": ["Windows laptop with Docker Desktop"]},
    "success_criteria": ["App and database start and talk to each other without copying a tutorial"],
    "assumptions": ["Prefers short hands-on tasks (inferred from 'just want it working')"],
}
ENGINEER = {  # already configures networks; must diagnose outages independently
    "schema_version": 1,
    "goals": [{"id": "diagnose-outages", "description": "Diagnose container connectivity outages on call"}],
    "target_competencies": [{"id": "diagnose-connectivity", "description": "Locate the failing layer when two "
                             "containers cannot communicate", "bloom": "analyze", "goal": "diagnose-outages"}],
    "gaps": [{"id": "dns-scope", "description": "Believes container names resolve on the default bridge"}],
    "non_goals": ["introductory container concepts"],
    "constraints": {"deadline": "2027-03-01"},
}


def write_plan(root, modules: dict[str, list[str]], req_version: int, excluded: list[dict]):
    """Keep only `modules` (id -> requirement ids it serves) and the concepts they need."""
    path = root / "learning/curriculum.yaml"
    cur = yaml.safe_load(path.read_text(encoding="utf-8"))
    cur["requirements_version"] = req_version
    cur["modules"] = [dict(m, serves=modules[m["id"]]) for m in cur["modules"] if m["id"] in modules]
    cur["concepts"] = [k for k in cur["concepts"] if k.get("module") in modules]
    cur["excluded"] = excluded
    path.write_text(yaml.safe_dump(cur, sort_keys=False), encoding="utf-8")
    return cur


def opened_ws(root):
    ws, conn, _ = ops.open_workspace(root, force_sync=True)
    return ws, conn


def test_spec_is_validated_versioned_and_append_only(opened):
    ws, conn = opened
    with pytest.raises(RequirementsError, match="goals"):
        requirements.save(conn, {"schema_version": 1, "goals": []})
    bad = dict(BEGINNER, current_capabilities=[{"description": "Knows Compose", "basis": "demonstrated"}])
    with pytest.raises(RequirementsError, match="evidence"):
        requirements.save(conn, bad)
    bad = dict(BEGINNER, diagnostic_evidence=["resp-doesnotexist"])
    with pytest.raises(RequirementsError, match="unknown evidence"):
        requirements.save(conn, bad)

    v1 = requirements.save(conn, BEGINNER)
    assert v1["version"] == 1
    with pytest.raises(RequirementsError, match="why"):
        requirements.save(conn, dict(BEGINNER, motivation="changed"))
    v2 = requirements.save(conn, dict(BEGINNER, goals=[*BEGINNER["goals"], {"id": "deploy-staging",
                           "description": "Deploy to the staging server", "horizon": "long_term"}]),
                           change_reason="Learner now also deploys to staging")
    assert v2["version"] == 2
    assert requirements.save(conn, v2["spec"], "same again")["version"] == 2  # no-op, no new version

    hist = requirements.history(conn)
    assert [h["version"] for h in hist] == [1, 2]
    assert any("deploy-staging" in c for c in hist[1]["changes"])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE learning_requirements SET change_reason='x'")

    goals = {g["id"]: g["status"] for g in insights.learner(conn)["goals"]}
    assert goals["run-local-stack"] == goals["deploy-staging"] == "active"
    assert goals["learn-the-example-domain"] == "dropped"  # the spec now owns the goal list


def test_demonstrated_capability_cites_recorded_evidence(opened):
    ws, conn = opened
    sid = learning.create_session(conn, "conversation", None, origin="agent")["id"]
    r = learning.record_agent_response(conn, sid, "oral", "Names only resolve on user-defined networks", None,
                                       "container-dns", None)
    spec = dict(ENGINEER, current_capabilities=[{"description": "Explains DNS scope", "basis": "demonstrated",
                                                 "evidence": [r["response_id"]]}],
                diagnostic_evidence=[r["evaluation_id"]])
    assert requirements.save(conn, spec)["version"] == 1


def test_every_curriculum_component_must_be_traceable(opened):
    ws, conn = opened
    path = ws.learning_dir / "curriculum.yaml"
    original = path.read_text(encoding="utf-8")
    cur = yaml.safe_load(original)
    cur["modules"][0].pop("serves")
    path.write_text(yaml.safe_dump(cur, sort_keys=False), encoding="utf-8")
    assert any("modules.0.serves" in e for e in ops.maybe_sync(ws, conn, force=True)["errors"])

    cur = yaml.safe_load(original)
    cur["concepts"].append({"id": "orphan-topic", "title": "Orphan"})
    cur["modules"][0]["serves"] = ["not-a-requirement"]
    path.write_text(yaml.safe_dump(cur, sort_keys=False), encoding="utf-8")
    errs = ops.maybe_sync(ws, conn, force=True)["errors"]
    assert any("orphan-topic" in e and "not traceable" in e for e in errs)
    assert any("serves unknown requirement 'not-a-requirement'" in e for e in errs)


def test_acceptance_two_learners_same_subject_get_different_traceable_plans(tmp_path):
    a_root, b_root = make_workspace(tmp_path / "a"), make_workspace(tmp_path / "b")
    a_ws, a = opened_ws(a_root)
    b_ws, b = opened_ws(b_root)
    va = requirements.save(a, BEGINNER)["version"]
    vb = requirements.save(b, ENGINEER)["version"]

    # Beginner: isolation and naming only; troubleshooting is deliberately excluded (a non-goal).
    shutil.rmtree(a_root / "learning/02-connectivity-troubleshooting")
    plan_a = write_plan(a_root, {"isolation": ["explain-isolation", "connect-services"]}, va,
                        [{"topic": "Connectivity troubleshooting", "reason": "Non-goal: production troubleshooting"}])
    # Engineer: troubleshooting is the goal; isolation is kept only for the DNS gap found in diagnosis.
    plan_b = write_plan(b_root, {"isolation": ["dns-scope"], "troubleshooting": ["diagnose-connectivity"]}, vb, [])

    rep_a, rep_b = ops.maybe_sync(a_ws, a, force=True), ops.maybe_sync(b_ws, b, force=True)
    assert rep_a["errors"] == [] and rep_b["errors"] == [], (rep_a, rep_b)
    assert not [w for w in rep_a["warnings"] + rep_b["warnings"] if "serves" in w or "requirements" in w]
    assert {m["id"]: m["serves"] for m in plan_a["modules"]} != {m["id"]: m["serves"] for m in plan_b["modules"]}

    # Each plan is bound to its own learner: the other learner's plan does not trace to these requirements.
    shutil.copy(b_root / "learning/curriculum.yaml", a_root / "learning/curriculum.yaml")
    swapped = ops.maybe_sync(a_ws, a, force=True)["errors"]
    assert any("serves unknown requirement 'diagnose-connectivity'" in e for e in swapped)
    a.close()
    b.close()


def test_requirement_changes_flag_the_plan_for_review(opened):
    ws, conn = opened
    requirements.save(conn, BEGINNER)
    path = ws.learning_dir / "curriculum.yaml"
    cur = yaml.safe_load(path.read_text(encoding="utf-8"))
    cur["requirements_version"] = 1
    for m in cur["modules"]:
        m["serves"] = ["explain-isolation", "connect-services"]
    path.write_text(yaml.safe_dump(cur, sort_keys=False), encoding="utf-8")
    assert ops.maybe_sync(ws, conn, force=True)["errors"] == []

    requirements.save(conn, dict(BEGINNER, target_competencies=[*BEGINNER["target_competencies"],
                      {"id": "read-logs", "description": "Read container logs to find a failing service",
                       "bloom": "apply"}]), change_reason="Learner hit failing services at work")
    warnings = ops.maybe_sync(ws, conn, force=True)["warnings"]
    assert any("built from requirements v1, but they are now v2" in w for w in warnings)
    assert any("no module or concept serves read-logs" in w for w in warnings)
    ctx = insights.write_memory_files(conn, ws)
    assert ctx["requirements"]["version"] == 2 and ctx["requirements"]["curriculum_built_from"] == 1
    assert "built from requirements v1" in (ws.memory_dir / "CONTEXT.md").read_text(encoding="utf-8")
    assert "read-logs" in (ws.memory_dir / "REQUIREMENTS.md").read_text(encoding="utf-8")


def test_cli_set_show_history(ws_root, tmp_path, capsys):
    from learning_os import cli
    spec = tmp_path / "spec.yaml"
    spec.write_text(yaml.safe_dump(BEGINNER), encoding="utf-8")
    cli.main(["--workspace", str(ws_root), "requirements", "set", "--file", str(spec)])
    assert '"version": 1' in capsys.readouterr().out
    cli.main(["--workspace", str(ws_root), "requirements", "show"])
    assert "Not in scope" in capsys.readouterr().out
    with pytest.raises(SystemExit):  # second version without a reason
        spec.write_text(yaml.safe_dump(dict(BEGINNER, motivation="new")), encoding="utf-8")
        cli.main(["--workspace", str(ws_root), "requirements", "set", "--file", str(spec)])
    assert "why" in capsys.readouterr().err
