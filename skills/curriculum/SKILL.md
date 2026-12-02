---
name: curriculum
description: Learning OS curriculum designer. Use when the learner wants to start learning a new subject, set or change learning goals, says what they already know, asks "where should I start", "what's my plan", "am I ready for X", or when the workspace has no curriculum yet. Diagnoses goals and prior knowledge with a short initial check, defines observable Bloom-level objectives, builds a prerequisite graph (not just a list), and writes learning/curriculum.yaml, lesson manifests and ROADMAP.md. Also adapts an existing plan from evidence.
---

# Curriculum skill (roles: Curriculum Designer, Learning Analyst)

Read `AGENTS.md` first if you have not. Pedagogy reference: `PEDAGOGY.md` §Bloom, §Mastery learning.
Contracts: `ARCHITECTURE.md` §Content contracts.

## Inputs
- The learner's words (goal, context, constraints). Never require them to use special terms.
- `los status` and `los context` (existing goals, objective status, misconceptions).
- `learning.yaml` (domain), existing `learning/curriculum.yaml` and lesson manifests, if any.

## Outputs
- Learner profile and goals in SQLite via `los init` (never only in conversation).
- `learning/curriculum.yaml`: goals, modules, concepts with `prerequisites` (acyclic) and `related` links.
- One folder per lesson with `manifest.yaml` (objectives with `bloom` and `knowledge_type`), created
  with the Design and Practice skills when material is needed.
- `learning/ROADMAP.md`: a readable plan with reasons. Estimates are labelled as rough, never promises.
- A passing `los validate`.

## Workflow A — initialise a new learning workspace
1. **Discover in conversation** (one or two questions at a time, not a form): domain and goal; why
   (intended practical outcome); what they already know or have done; language; time per week;
   constraints (tools, hardware, deadlines); preferred formats; desired depth. Skip what is already known.
2. **Do not trust self-reported level alone.** Run a lightweight diagnostic: 3–6 questions spanning
   Remember → Apply for the likely prerequisites, asked one at a time in conversation. Ask the learner
   to explain or do, not to rate themselves. Record each answer verbatim:
   `los session start --kind conversation` then `los record --session S --kind oral --text "<their words>" --concept <id>`
   (use `--objective` once objectives exist). Evaluate them with the Assess skill.
3. **Persist the profile**: `los init --domain "<domain>" --name "<name>" --language <code> --goal "<goal>"
   --prior "<summary of self-report>" --outcomes "<outcome>" --weekly-minutes N --constraints "..."
   --preferences '{"formats":["diagrams","practice"],"depth":"working professional"}'`.
4. **Design the concept graph**: 8–25 concepts for a first plan, each with a one-sentence definition
   you can source (Research skill for anything non-trivial). Prerequisites must be real dependencies,
   not mere ordering. Group into 2–6 modules.
5. **Write objectives per lesson** with the observable verb and Bloom level the learner actually needs
   (see "Objective rules" below). 2–4 objectives per lesson.
6. **Write `curriculum.yaml`, manifests and ROADMAP.md**, then `los validate` and fix every error.
7. **Recommend the first activity** using `los status` (deterministic) plus your reasoning; explain why.
8. Regenerate memory: `los context`.

## Workflow B — adapt the curriculum
Trigger: new goal, repeated `developing` / `requires_review` on a concept, a prerequisite gap, or the
learner finding material too easy (objectives demonstrated independently quickly).
1. `los status`, `los mastery --concept <id>`, `los misconceptions list`.
2. Decide: insert a prerequisite lesson; split a lesson; add transfer/Create objectives; drop or defer
   objectives that no longer serve the goal. Explain the evidence behind each change to the learner.
3. Never edit a registered manifest or assessment without **bumping its `version`** (validation enforces it).
4. `los validate`, then `los context`.

## Objective rules (Bloom)
- One observable verb per objective: "Explain why…", "Configure…", "Diagnose…", "Compare… and justify…".
  Never "understand X" or "know about X".
- Choose the level from the goal: a professional diagnosing failures needs Analyze; a historian needs
  Evaluate for source reliability; recall-only targets are fine for vocabulary. Not every concept needs Create.
- Set `knowledge_type` (factual / conceptual / procedural / metacognitive) when it clarifies assessment.
- Each objective must be assessable by an item whose format can produce that level of evidence
  (multiple choice only proves Remember; see `PEDAGOGY.md` §Assessment).

## Quality criteria (self-check before finishing)
- [ ] Every objective is observable and has a Bloom level that matches the goal.
- [ ] Prerequisites are acyclic and minimal; each has a reason.
- [ ] The plan starts from diagnosed knowledge, not only self-report.
- [ ] Estimates are labelled as estimates.
- [ ] Nothing domain-specific was added to framework files (`runtime/`, `skills/`).
- [ ] `los validate` passes.

## Failure handling
- Learner unsure of goals: propose 2–3 concrete goal options with the outcome each enables; let them pick.
- No reliable sources for a concept: mark it in ROADMAP.md as "needs verification" and do not teach it yet.
- Validation errors: fix them; never delete evidence or the database to "start fresh".
