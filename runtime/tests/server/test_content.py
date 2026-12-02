"""Manifest validation, reference checks, cycles, artifact paths and versioning."""
import json

import yaml

from learning_os import content, ops
from learning_os.content import load_tree


def edit_yaml(path, fn):
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    fn(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def edit_json(path, fn):
    data = json.loads(path.read_text(encoding="utf-8"))
    fn(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def errors(root):
    return load_tree(root / "learning").errors


def test_examples_are_valid(ws_root):
    tree = load_tree(ws_root / "learning")
    assert tree.errors == []
    assert set(tree.lessons) == {"network-isolation", "connectivity-troubleshooting"}


def test_missing_objectives_rejected(ws_root):
    edit_yaml(ws_root / "learning/01-network-isolation/manifest.yaml", lambda d: d.update(objectives=[]))
    assert any("objectives" in e for e in errors(ws_root))


def test_bad_identifier_rejected(ws_root):
    edit_yaml(ws_root / "learning/01-network-isolation/manifest.yaml", lambda d: d.update(id="Bad Id!"))
    assert any("id" in e for e in errors(ws_root))


def test_artifact_path_traversal_rejected(ws_root):
    def add(d):
        d["artifacts"].append({"type": "diagram", "path": "../../learning.yaml"})
    edit_yaml(ws_root / "learning/01-network-isolation/manifest.yaml", add)
    assert any("relative to the lesson folder" in e for e in errors(ws_root))


def test_missing_artifact_file_rejected(ws_root):
    def add(d):
        d["artifacts"].append({"type": "diagram", "path": "missing.svg", "description": "x"})
    edit_yaml(ws_root / "learning/01-network-isolation/manifest.yaml", add)
    assert any("missing.svg' does not exist" in e for e in errors(ws_root))


def test_duplicate_lesson_and_objective_ids(ws_root):
    edit_yaml(ws_root / "learning/02-connectivity-troubleshooting/manifest.yaml", lambda d: d.update(id="network-isolation"))
    assert any("duplicate lesson id" in e for e in errors(ws_root))


def test_duplicate_objective_id_across_lessons(ws_root):
    def dup(d):
        d["objectives"][0]["id"] = "understand-isolation"
    edit_yaml(ws_root / "learning/02-connectivity-troubleshooting/manifest.yaml", dup)
    assert any("already used by lesson" in e for e in errors(ws_root))


def test_unknown_prerequisite_rejected(ws_root):
    edit_yaml(ws_root / "learning/02-connectivity-troubleshooting/manifest.yaml", lambda d: d.update(prerequisites=["nope"]))
    assert any("neither a lesson nor a concept" in e for e in errors(ws_root))


def test_concept_cycle_detected(ws_root):
    def cyc(d):
        d["concepts"][0]["prerequisites"] = ["connectivity-troubleshooting"]
    edit_yaml(ws_root / "learning/curriculum.yaml", cyc)
    assert any("cycle" in e for e in errors(ws_root))


def test_lesson_cycle_detected(ws_root):
    edit_yaml(ws_root / "learning/01-network-isolation/manifest.yaml",
              lambda d: d.update(prerequisites=["connectivity-troubleshooting"]))
    assert any("lesson prerequisites form a cycle" in e for e in errors(ws_root))


def test_find_cycle_handles_acyclic_and_cyclic():
    assert content.find_cycle({"a": ["b"], "b": ["c"], "c": []}) is None
    assert content.find_cycle({"a": ["b"], "b": ["a"]}) in (["a", "b", "a"], ["b", "a", "b"])


def test_item_answer_must_match_choices(ws_root):
    def bad(d):
        d["assessments"][0]["items"][0]["answer"] = "z"
    edit_json(ws_root / "learning/01-network-isolation/assessment.json", bad)
    assert any("answer must be one of the choice ids" in e for e in errors(ws_root))


def test_open_item_requires_rubric(ws_root):
    def bad(d):
        d["assessments"][0]["items"][3].pop("rubric_id")
    edit_json(ws_root / "learning/01-network-isolation/assessment.json", bad)
    assert any("need a rubric_id" in e for e in errors(ws_root))


def test_item_unknown_objective(ws_root):
    def bad(d):
        d["assessments"][0]["items"][0]["objective_id"] = "ghost"
    edit_json(ws_root / "learning/01-network-isolation/assessment.json", bad)
    assert any("unknown objective 'ghost'" in e for e in errors(ws_root))


def test_changed_assessment_requires_version_bump(opened):
    ws, conn = opened
    path = ws.root / "learning/01-network-isolation/assessment.json"
    edit_json(path, lambda d: d["assessments"][0]["items"][0].update(prompt="Changed wording"))
    report = ops.maybe_sync(ws, conn, force=True)
    assert any("bump 'version'" in e for e in report["errors"])
    # The registered definition is unchanged; old evidence keeps its meaning.
    d = content.assessment_definition(conn, "network-isolation-checkpoints")
    assert d["assessment"]["items"][0]["prompt"].startswith("Inside the container web")

    def bump(d):
        d["assessments"][0]["version"] = 2
    edit_json(path, bump)
    report = ops.maybe_sync(ws, conn, force=True)
    assert report["ok"], report["errors"]
    assert content.assessment_definition(conn, "network-isolation-checkpoints", 1)["assessment"]["items"][0]["prompt"] != \
        content.assessment_definition(conn, "network-isolation-checkpoints", 2)["assessment"]["items"][0]["prompt"]


def test_new_lesson_discovered_without_code_changes(opened):
    ws, conn = opened
    folder = ws.root / "learning/03-new-topic"
    folder.mkdir()
    (folder / "lesson.html").write_text("<!DOCTYPE html><title>x</title><p>hello</p>", encoding="utf-8")
    (folder / "manifest.yaml").write_text(yaml.safe_dump({
        "schema_version": 1, "id": "new-topic", "title": "New topic", "version": 1,
        "objectives": [{"id": "new-obj", "concept_id": "network-namespace", "bloom": "remember", "description": "d"}],
        "artifacts": [{"type": "interactive_lesson", "path": "lesson.html"}]}), encoding="utf-8")
    report = ops.maybe_sync(ws, conn)  # fingerprint change triggers a rescan
    assert report["ok"] and report["lessons"] == 3
    assert conn.execute("SELECT title FROM lessons WHERE id='new-topic'").fetchone()[0] == "New topic"


def test_public_assessment_hides_answers(conn):
    d = content.assessment_definition(conn, "network-isolation-checkpoints")
    public = content.public_assessment(d)
    for item in public["items"]:
        assert not {"answer", "explanation", "hints", "choice_feedback"} & set(item)
    for rubric in public["rubrics"].values():
        assert "acceptable_alternatives" not in rubric and "common_misconceptions" not in rubric
    assert "Every network namespace gets its own loopback" not in json.dumps(public)  # hint text
