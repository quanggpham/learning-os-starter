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

## UI style discovery (interview first)
Before building the first interactive lesson or customizing the workspace UI (unless visual preferences are already recorded in learner context), briefly interview the learner in their language to agree on the look and feel:
- **Overall mood & density:** calm long-form reading, compact workspace overview, or hands-on interactive lab.
- **Theme & typography feel:** light/dark preference, geometric sans vs. editorial serif, and clarity for their language's diacritics.
- **Visual restraint:** how minimal vs. interactive they want pages to feel, and any layout pet peeves to avoid.
Keep the interview short and adapt as preferences evolve.

## Minimalist visual principles (default when unspecified)
- **Quiet chrome, content forward:** keep sidebars, headers, and surrounding UI neutral so the learning material holds attention.
- **Document flow over box clutter:** favor airy spacing and soft tonal surfaces over heavy borders, nested boxes, or decorative effects.
- **Purposeful color & dual signals:** reserve strong accent color for primary actions and meaningful signals; always pair status tints with a word or symbol.
- **Calm reading ergonomics:** use comfortable line lengths, generous line height (clearing stacked diacritics cleanly), and restrained heading contrast.
- **No redundant framing:** avoid repeating titles, headers, or controls across nested views.

## Writing for comprehension (progressive pacing)
For any concept the learner has not yet demonstrated in `los context`, never compress multiple unfamiliar terms
into a single terse paragraph. Unpack foundations step by step before combining them:
- **One new idea per section.** Split multi-part mechanisms into numbered or clearly titled steps (`Step 1`, `Step 2`, …)
  that build one link at a time rather than introducing an entire chain at once.
- **Problem → Mechanism → Everyday analogy (with limits) → Running example.** For each foundational concept:
  1. Start with the concrete problem that exists without it (why does this thing need to exist?).
  2. Explain what the concept or component actually does and *how* it connects in practice (do not skip the
     concrete mechanism behind a rule, such as how a mapping or configuration is created or changed).
  3. Offer one everyday analogy when helpful, and explicitly state where that analogy breaks down
     (inline or in the lesson's limitations).
  4. Ground it immediately in the learner's concrete running example before introducing the next term.
- **Define at first use; no unexplained jargon clusters.** Introduce terms only when the learner is about to use them,
  and include a compact quick-reference glossary in `notes.md` when a lesson introduces several new terms.
- **Scope `data-los-reveal-after` tightly.** Use `hidden` + `data-los-reveal-after="<id>"` only for post-answer
  follow-up prompts or the *explore* simulator after a *predict* item—never wrap subsequent instructional sections or
  the remainder of the lesson inside a hidden block.
- **Match learner depth.** If the learner has already demonstrated a prerequisite, keep it to a brief recap instead
  of over-explaining what they already know.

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
- Cognitive load & pacing: foundational terms are defined on first use, at most one major new concept per section,
  every analogy states its limits, and no unexplained jargon clusters remain for the learner's diagnosed level.
- Progressive disclosure & answer leakage: `data-los-reveal-after` hides only post-answer follow-ups or predict→explore
  panels (never unrelated sections), and surrounding prose does not leak answers before or right under a checkpoint.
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
