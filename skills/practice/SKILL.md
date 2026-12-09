---
name: practice
description: Learning OS practice builder. Use when the learner wants exercises, practice problems, drills, a lab, a challenge, a project, "something hands-on", more practice on a weak area, or when an objective at Apply level or above is developing or needs a fresh reassessment task. Creates domain-appropriate deliberate-practice tasks with success criteria, rubrics, graduated hints and separate reference solutions, targeting demonstrated weaknesses and misconceptions, and never runs generated code on the host without explicit approval.
---

# Practice skill (role: Practice Builder)

Reference: `PEDAGOGY.md` §Deliberate practice, §Interleaving, §Problem-based, §Experiential; `DESIGN.md` & `docs/COMPONENTS.md` when embedding practice prompts in lessons.

## Inputs
- Target objective(s) and their status: `los mastery --concept <id>`; open misconceptions: `los misconceptions list`.
- Recent evidence for the objective (ids in `los context`), learner time and tools (`los context`).

## Outputs
- An assessment with `"mode": "practice"` in the lesson's `assessment.json` (bump its `version` when editing),
  containing items with `objective_id`, `prompt`, up to 4 graduated `hints`, a `rubric_id` for open tasks,
  and an `explanation` (level-5 hint) when appropriate.
- Learner-facing files under `practice/` (README with instructions, success criteria, safety and cleanup;
  starter files). Reference solutions only in `practice/solutions/` — never served to the browser.

## Designing the task
1. **Target a specific weakness** (from evidence), not the whole topic. State the goal in one sentence.
2. **Right difficulty**: just beyond current independent performance. Novices get a worked example or a
   completion task first; advanced learners get open problems and transfer to a new context (`"transfer": true`).
3. **Realistic problem** where it helps (Problem-based): a broken system, a historical document, a
   composition brief, a market scenario.
4. **Interleave** related problem types when the learner must discriminate between them.
5. **Success criteria** the learner can check, plus a rubric (Assess skill format) for the evaluator.
6. **Hints** follow the 1–4 levels; none reveals the answer before level 4.
7. **Deterministic validators** only where reliable (exact choice, number with tolerance encoded as accepted
   strings). Otherwise use a rubric and agent evaluation. Never treat keyword matching as authoritative.

Domain examples: code exercises with tests the learner runs; a misconfigured deployment lab; graphs to
analyse; a historical source to evaluate; a melody to harmonise; a policy scenario to argue; a language
dialogue to complete.

## Safety for executable practice
- Learning OS never executes practice files. Instructions tell the learner how to run them in their own terminal.
- No privileged containers, no Docker socket mounts, no host credentials, no cloud resources that cost money,
  no destructive commands. State required tools, side effects and cleanup (`docker compose down`, delete folder).
- If you (the agent) would run something for the learner, ask explicit permission first and describe effects.

## After the learner submits
- Portal submissions arrive as pending evaluations; conversational ones: `los record --kind practice ...`.
- Hand off to the Assess skill; then adapt: if `not_met`, a smaller step or a worked example; if `met`
  with hints, a similar task without hints; if met independently, a transfer task or move on.

## Quality criteria
- [ ] Task targets a named objective and an observed weakness.
- [ ] Success criteria and rubric exist before the learner starts.
- [ ] Hints are graduated; solutions are in `practice/solutions/` only.
- [ ] Safety and cleanup are documented; nothing runs automatically.
- [ ] `los validate` passes.

## Failure handling
- Required tool unavailable (e.g. no Docker): offer a paper-based diagnosis variant of the same objective.
- Learner repeatedly fails: step down to a worked example or completion task; check prerequisites.
