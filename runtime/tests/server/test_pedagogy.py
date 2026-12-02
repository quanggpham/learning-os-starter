"""Mechanical parts of the Critic checklist (PEDAGOGY.md §9), applied to every example domain.

These checks cannot judge correctness or educational value; they catch structural mistakes that would make
evidence meaningless (unassessed objectives, open items without rubrics, hints that give the answer away)."""
import json

import pytest

from conftest import DOMAINS, EXAMPLES
from learning_os.content import load_tree
from learning_os.contracts import RECOGNITION_TYPES

VAGUE_VERBS = {"know", "understand", "learn", "appreciate", "be", "grasp", "see", "get"}


def lessons(domain):
    tree = load_tree(EXAMPLES / domain / "learning")
    assert not tree.errors, tree.errors
    for lesson in tree.lessons.values():
        data = json.loads((lesson.folder / "assessment.json").read_text(encoding="utf-8"))
        yield lesson.manifest, data


@pytest.mark.parametrize("domain", DOMAINS)
def test_objectives_observable_and_assessed(domain):
    for m, data in lessons(domain):
        items = [i for a in data["assessments"] for i in a["items"]]
        for o in m.objectives:
            assert o.description.split()[0].lower() not in VAGUE_VERBS, f"{o.id}: use an observable verb"
            mine = [i for i in items if i["objective_id"] == o.id]
            assert mine, f"{m.id}: objective {o.id} is never assessed"
            if o.bloom != "remember":
                assert any(i["type"] not in RECOGNITION_TYPES for i in mine), \
                    f"{o.id} ({o.bloom}) has only recognition items; it can never be demonstrated"


@pytest.mark.parametrize("domain", DOMAINS)
def test_open_items_have_matching_rubrics(domain):
    for m, data in lessons(domain):
        rubrics = {r["id"]: r for r in data.get("rubrics", [])}
        for a in data["assessments"]:
            for i in a["items"]:
                if i["type"] in RECOGNITION_TYPES or i["type"] in ("true_false", "short_answer"):
                    continue
                assert i.get("rubric_id") in rubrics, f"{i['id']} needs a rubric"
                r = rubrics[i["rubric_id"]]
                assert r["criteria"] and r["expected_evidence"] and r["independence_requirements"]


@pytest.mark.parametrize("domain", DOMAINS)
def test_hints_do_not_give_the_answer_away(domain):
    for m, data in lessons(domain):
        for a in data["assessments"]:
            for i in a["items"]:
                key = i.get("answer")
                if key is None or isinstance(key, bool):
                    continue
                if i["type"] == "short_answer":
                    secrets = [k for k in key if len(k) > 1]
                else:
                    ids = key if isinstance(key, list) else [key]
                    secrets = [c["text"] for c in i.get("choices", []) if c["id"] in ids]
                for h in i.get("hints", []):
                    for s in secrets:
                        assert s.lower() not in h.lower(), f"{i['id']}: hint reveals '{s}'"


@pytest.mark.parametrize("domain", DOMAINS)
def test_final_checks_include_transfer_and_lessons_cite_sources(domain):
    for m, data in lessons(domain):
        assert m.sources and m.limitations, f"{m.id}: sources and limitations are required"
        for a in data["assessments"]:
            if a["mode"] == "summative":
                assert any(i.get("transfer") for i in a["items"]), f"{a['id']}: add a transfer item"
                assert not any(i.get("hints") for i in a["items"]), f"{a['id']}: no hints in a final check"
