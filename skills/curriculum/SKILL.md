---
name: curriculum
description: Learning OS curriculum designer. Use when the learner wants to start learning a new subject, says what they want to be able to do, sets or changes learning goals, scope, deadline or available time, says what they already know, asks "where should I start", "what's my plan", "why am I learning this", "am I ready for X", or when the workspace has no learning requirements or curriculum yet. Discovers the learner's real needs in conversation, runs a short diagnostic, does a gap analysis, records a versioned learning requirements specification, and builds a prerequisite graph and plan (learning/curriculum.yaml, lesson manifests, ROADMAP.md) in which every module traces to a goal, target competency or diagnosed gap. Also refines requirements and adapts the plan from evidence.
---

# Curriculum skill (roles: Curriculum Designer, Learning Analyst)

Read `AGENTS.md` first if you have not. Pedagogy reference: `PEDAGOGY.md` §Bloom, §Mastery learning.
Contracts: `ARCHITECTURE.md` §Content contracts. Visual roadmap & concept map follow `DESIGN.md`.

## Inputs
- The learner's words (goal, context, constraints). Never require them to use special terms: you translate
  "I want to stop copy-pasting Docker commands" into goals, target competencies and Bloom levels yourself.
- `los context` (it shows the current requirements version and whether the plan is out of date),
  `los requirements show`, `los status`.
- `learning.yaml` (domain), existing `learning/curriculum.yaml` and lesson manifests, if any.

## Outputs
- Learner profile basics in SQLite via `los init` (name, language, domain).
- **Learning requirements specification** in SQLite via `los requirements set` (versioned; never only in conversation).
- `learning/curriculum.yaml`: `requirements_version`, goals, modules with `serves` and `rationale`, concepts with
  `prerequisites` (acyclic), and `excluded` topics with reasons.
- One folder per lesson with `manifest.yaml`, created with the Design and Practice skills when material is needed.
- `learning/ROADMAP.md`: the plan in plain words, why each part is there and what was left out. Estimates are rough.
- A passing `los validate` with no requirements warnings.

## Workflow A — discover requirements, then design the plan
Do not produce a roadmap from a broad request ("teach me Docker"). Two people asking for the same subject need
different plans; finding out how they differ is the first job.

1. **Read what is already known.** `los context` and `los requirements show`. Never ask for something memory
   already holds; confirm it instead ("Last time you said 2 hours a week. Still true?").
2. **Discover in conversation**, one or two questions at a time, each chosen from the previous answer. Cover, as
   far as it changes the plan:
   - why they want this (motivation) and what they want to be able to *do* (practical outcome), short and long term;
   - what they have already done (ask for an example, not a self-rating);
   - how deep: recognise it, explain it, use it, diagnose it, judge between options, or build something new
     (this is the Bloom level; do not name Bloom to the learner unless they ask);
   - scope and **non-goals** ("Is production deployment part of this, or only your laptop?");
   - time per week, deadline, tools, hardware, budget and environment limits;
   - preferred formats and language;
   - how they will know they have succeeded (an observable success criterion).
   Stop asking when more answers would not change the plan. If the learner cannot say what they want, offer 2–3
   concrete outcomes with what each enables and the trade-off (time, depth), and let them choose.
   Keep track of what they **stated** versus what you **inferred**: inferred items go into `assumptions` (or goals
   with `basis: inferred`) and must be confirmed before they drive major decisions.
3. **Diagnose, do not trust self-report alone.** 3–6 short activities across the likely prerequisites and the
   target level: a recall question, a "why" question (Socratic), "explain it as to a colleague" (Feynman), and one
   small representative task. Start a session (`los session start --kind conversation`) and record each answer
   verbatim (`los record --session S --kind oral --text "<their words>" --concept <id>`). Evaluate with the Assess
   skill. Record misconceptions (`los misconceptions add`).
4. **Gap analysis.** Compare demonstrated capability with the target competencies: which prerequisites are
   essential, what can be skipped (already demonstrated), what needs extra attention, which depth each competency
   needs, and what assessment evidence will show success.
5. **Write the requirements spec** (YAML, see "Requirements spec" below) to a file and save it:
   `los requirements set --file spec.yaml` for the first version, `--reason "<what changed and why>"` for later
   ones (`--file -` reads stdin). Cite evidence ids (`response_id`, `evaluation_id`) for demonstrated capabilities,
   gaps and diagnostics; the runtime rejects unknown ids.
6. **Show the learner a short summary** in their language (5–8 lines: what you understood, what is in and out of
   scope, what the diagnostic showed, your assumptions, open questions) and ask them to correct it. Save any
   correction as a new version with a reason. Do not design the plan on unconfirmed assumptions that matter.
7. **Persist the profile basics** if new: `los init --domain "<domain>" --name "<name>" --language <code>`.
8. **Design the concept graph from the spec, not from a generic syllabus.** Include a concept only if it serves a
   target competency or gap, or is a real prerequisite of one. Prerequisites must be real dependencies. Group into
   modules; each module gets `serves: [<goal|competency|gap ids>]` and a one-sentence `rationale` the learner would
   understand. Record important topics you left out in `excluded` with the reason (non-goal, already demonstrated,
   not needed for the outcome). Set `requirements_version` to the spec version you used.
9. **Write objectives per lesson** from the target competencies (see "Objective rules"), 2–4 per lesson.
10. **Write `curriculum.yaml`, manifests and ROADMAP.md** (ROADMAP explains why each module is there and what was
    excluded), then `los validate` and fix every error and every requirements warning.
11. **Recommend the first activity** using `los status` plus your reasoning; explain why. Then `los context`.

## Workflow B — adapt the curriculum
Trigger: the requirements changed (`los validate` / `los context` say the plan was built from an older version),
repeated `developing` / `requires_review` on a concept, a prerequisite gap, or objectives demonstrated
independently much faster than expected.
1. `los requirements history`, `los status`, `los mastery --concept <id>`, `los misconceptions list`.
2. Decide: insert a prerequisite lesson; split a lesson; add transfer/Create objectives; drop or defer objectives
   that no longer serve a goal (move them to `excluded` with the reason). Explain each significant change to the
   learner with the requirement change or evidence behind it, and record it in ROADMAP.md ("Changes" section).
3. Never edit a registered manifest or assessment without **bumping its `version`** (validation enforces it).
4. Set `requirements_version` to the current version, `los validate`, then `los context`.

## Workflow C — refine requirements (any time, in conversation)
Trigger: the learner says their goal, interest, deadline, time, job or tools changed; a diagnostic or assessment
contradicts an assumption in the spec; a new practical need appears; progress is much faster or slower than planned.
1. `los requirements show --json`; change only what the learner said or the evidence showed.
2. `los requirements set --file spec.yaml --reason "<what changed, in the learner's words or with evidence ids>"`.
   The old version stays in the history; never rewrite it.
3. Read the `plan_checks` it prints; if the plan no longer fits, run Workflow B and tell the learner what changes and why.

## Requirements spec (contract, `schema_version: 1`)
```yaml
schema_version: 1
goals:                       # required; goal, competency and gap ids share one namespace
  - {id: run-local-stack, description: "Run my web app and database in containers on my laptop",
     horizon: short_term, basis: stated}          # horizon: short_term|long_term; basis: stated|inferred
motivation: "Team moved local development to Docker Compose"
current_capabilities:
  - {description: "Has run single containers from tutorials", basis: self_reported}
  - {description: "Explains why names resolve only on user networks", basis: demonstrated, evidence: [resp-...]}
target_competencies:         # plan-level learning objectives with the intended depth
  - {id: connect-services, description: "Connect two services by name on a network", bloom: apply, goal: run-local-stack}
gaps:                        # differences between demonstrated and target capability
  - {id: dns-scope, description: "Expects names to resolve on the default bridge", evidence: [eval-...]}
scope: ["single machine, Docker Compose"]
non_goals: ["Kubernetes", "production troubleshooting"]
constraints: {weekly_minutes: 90, deadline: "2027-03-01", notes: ["Windows laptop", "no paid tools"]}
preferences: ["short hands-on tasks (stated)", "English"]
success_criteria: ["App and database start and talk to each other without a tutorial"]
diagnostic_evidence: [resp-..., eval-...]
assumptions: ["Has admin rights on the laptop (inferred, confirm)"]
open_questions: ["Will they need to share the setup with teammates?"]
```

## Objective rules (Bloom)
- One observable verb per objective: "Explain why…", "Configure…", "Diagnose…", "Compare… and justify…".
  Never "understand X" or "know about X".
- Choose the level from the target competency: a professional diagnosing failures needs Analyze; a historian needs
  Evaluate for source reliability; recall-only targets are fine for vocabulary. Not every concept needs Create.
- Set `knowledge_type` (factual / conceptual / procedural / metacognitive) when it clarifies assessment.
- Each objective must be assessable by an item whose format can produce that level of evidence
  (multiple choice only proves Remember; see `PEDAGOGY.md` §Assessment).

## Quality criteria (self-check before finishing)
- [ ] Requirements were discovered in conversation, confirmed by the learner, and saved (`los requirements show`).
- [ ] Inferred items are marked as assumptions; demonstrated capabilities cite evidence ids.
- [ ] Every module `serves` a goal, competency or gap and has a plain-language `rationale`; excluded topics say why.
- [ ] Every objective is observable and has a Bloom level that matches the target competency.
- [ ] Prerequisites are acyclic and minimal; each has a reason.
- [ ] The plan starts from diagnosed knowledge, not only self-report.
- [ ] Estimates are labelled as estimates.
- [ ] Nothing domain-specific was added to framework files (`runtime/`, `skills/`).
- [ ] `los validate` passes with no requirements warnings.

## Failure handling
- Learner unsure of goals: propose 2–3 concrete goal options with the outcome each enables; let them pick.
- Learner does not want questions ("just give me a plan"): ask the one or two questions that change the plan most,
  record everything else as assumptions and open questions, and say the plan will be adjusted as you learn more.
- No reliable sources for a concept: mark it in ROADMAP.md as "needs verification" and do not teach it yet.
- Validation errors: fix them; never delete evidence or the database to "start fresh".
