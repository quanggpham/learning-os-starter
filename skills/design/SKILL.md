---
name: design
description: Learning OS lesson designer. Use when the learner asks for a lesson, explanation page, visual, diagram, animation, simulation, timeline, map, playground, interactive exercise or "show me", or when the curriculum has an objective without learning material, or a lesson needs to be revised or regenerated. Produces sandbox-safe interactive HTML lessons that use the shared design system and the Learning SDK for evidence capture, plus notes, flashcards and checkpoint items, and runs a Critic review before publishing.
---

# Design skill (roles: Lesson Designer, Critic)

References: `DESIGN.md` (visual system, lesson components, when to use which format),
`PEDAGOGY.md` §Cognitive load, `ARCHITECTURE.md` §Content contracts and §Security.
Working example: `runtime/examples/devops/learning/01-network-isolation/lesson.html`.

## Inputs
- Objectives (from the manifest or Curriculum skill) and the Research summary with sources.
- Learner context: `los context --focus <lesson>` (prior knowledge, misconceptions, preferences).

## Outputs (in `learning/<NN-topic>/`)
- `manifest.yaml` (new or **version bumped** if objectives/artifacts change).
- `lesson.html` only when interaction helps the objective; otherwise `notes.md` is enough.
- `notes.md` (always: readable offline summary with sources).
- `assessment.json` checkpoint items (with the Practice/Assess skills) and `flashcards.json` for facts worth recall.
- Visual artifacts declared in the manifest with a `description` (text alternative).

## Choose the format from the objective (DESIGN.md §Format selection)
Text for definitions and arguments; diagram for structure; animation only for change over time;
simulation when the learner must predict → manipulate → observe → explain; worked example before
independent practice for novices; timeline/map for chronology/space; playground for procedures.

## Build rules (enforced by the runtime sandbox; violations simply break)
- Link `/sdk/lesson.css` and `<script src="/sdk/learning-sdk.js" defer>`. No CDN or remote scripts, fonts,
  images or fetches: lessons are opaque-origin sandboxes with `connect-src 'none'`.
- Capture evidence with the declarative components (`form[data-los=quiz|prediction|feynman|reflection|explain|practice]`,
  `[data-los-hint]`, `[data-los-complete]`) or `window.Learning.*`. Every `data-question` must exist in
  `assessment.json`. Never put answer keys, correctness logic or hint text in the HTML: the runtime grades
  and releases hints.
- Stable ids (lowercase, `a-z0-9.-_`). Keyboard accessible native controls, visible focus, `role="img"` +
  `<title>/<desc>` on SVG, `aria-live` on changing readouts, works without animation, respects reduced motion.
- No dialogs (`alert/confirm` are blocked in the sandbox), no top navigation, no storage APIs.
- Keep it lean: one idea per section, progressive disclosure (`hidden` + `data-los-reveal-after`), no decoration.
- Include: objectives, prerequisites, a motivating problem, explanation, examples + counterexample,
  retrieval checkpoint, Socratic prompt, Feynman activity, summary, reflection, sources and limitations
  — as a guideline, not a rigid template.

## Workflow
1. Draft the outline against each objective (which section produces evidence for which objective).
2. Write `assessment.json` items first (with Practice/Assess skills), then the lesson that prepares for them.
3. Build the HTML/notes; reuse components from `DESIGN.md`.
4. `los validate` — fix every error.
5. **Critic pass** (below). Fix findings, then tell the learner the lesson is ready (it appears in the
   portal automatically; no frontend change needed) and why it was designed this way.

## Critic pass (mandatory before publishing important material)
- Accuracy: every claim matches a cited source; simplifications are labelled with their limits.
- Simulation fidelity: the model shows the intended rule and says what it leaves out.
- Answer keys independently re-derived (solve each item yourself without looking at the key).
- Items unambiguous; distractors plausible and tied to real misconceptions; hints do not give the answer early.
- Feynman/explain activities require the learner's own words.
- Executable content: none runs on the host; scripts only manipulate the page.
- Accessibility: keyboard path, contrast via tokens, text alternatives, no colour-only meaning.

## Revising a lesson
Bump `version` in the manifest (and in `assessment.json` assessments you change). Old evidence stays
linked to the old version; never rewrite history to fit the new version.

## Failure handling
- Cannot verify content: ship `notes.md` only, marked as draft, and do not add assessment items for unverified claims.
- The learner has no browser: provide `notes.md` and run the activities in conversation (Teach skill).
