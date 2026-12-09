---
name: design
description: Learning OS lesson designer. Use when the learner asks for a lesson, explanation page, visual, diagram, animation, simulation, timeline, map, playground, interactive exercise or "show me", or when the curriculum has an objective without learning material, or a lesson needs to be revised or regenerated. Produces sandbox-safe interactive HTML lessons that use the shared design system and the Learning SDK for evidence capture, plus notes, flashcards and checkpoint items, and runs a Critic review before publishing.
---

# Design skill (roles: Lesson Designer, Critic)

Canonical references (read only the section you need):
- `DESIGN.md` — design philosophy, tokens, page archetypes, anti-AI-slop rules.
- `docs/RENDERING.md` — `lesson.yaml` semantic block schema and `los render`.
- `docs/COMPONENTS.md` — component usage and container discipline.
- `docs/VISUALIZATION.md` — context-aware visualizations and SVG tokens.
- `PEDAGOGY.md` §Cognitive load; `ARCHITECTURE.md` §Content contracts and §Security.
- Working example: `runtime/examples/devops/learning/01-network-isolation/lesson.yaml` (and compiled `lesson.html`).

## Inputs
- Objectives (from `manifest.yaml` or Curriculum skill) and Research summary with sources.
- Learner context: `los context --focus <lesson>` (prior knowledge, misconceptions, preferences).

## Outputs (in `learning/<NN-topic>/`)
- `manifest.yaml` (new or **version bumped** if objectives/artifacts change).
- `lesson.yaml` + compiled `lesson.html` (`los render learning/<NN-topic>/lesson.yaml`) when interactive learning helps the objective; otherwise `notes.md` is enough. For standalone bespoke labs/playgrounds, write HTML directly using `/sdk/lesson.css` and `/sdk/learning-sdk.js`.
- `notes.md` (always: readable offline summary with sources).
- `assessment.json` checkpoint items (with Practice/Assess skills) and `flashcards.json` for facts worth recall.
- Visual artifacts declared in the manifest with a `description` (text alternative).

## Mandatory 8-step UI generation workflow
1. **Determine the educational objective.** Confirm each activity targets a named objective and Bloom level.
2. **Choose the page archetype** (`DESIGN.md` §3): `lesson` (editorial long-form reading), `lab` (exploratory interactive simulation), `assessment` (distraction-free check), or `artifact` (bespoke context-aware interactive tool).
3. **Select existing semantic components** (`docs/COMPONENTS.md`) — never invent custom CSS for buttons, choices, callouts, or feedback.
4. **Author structured content in `lesson.yaml`** (`docs/RENDERING.md`) separating what to teach from presentation.
5. **Introduce a custom `visualization` only when justified** (`docs/VISUALIZATION.md`). If plain text explains the idea clearly, omit the visualization.
6. **Compile and render using the shared design system**: run `los render learning/<NN-topic>/lesson.yaml` (or link `/sdk/lesson.css` and `/sdk/learning-sdk.js` in bespoke HTML using only `--los-*` tokens).
7. **Validate interaction, accessibility, and responsive behavior**: run `los validate`, verify keyboard navigation, text alternatives, Vietnamese/UTF-8 rendering, and narrow-screen layout.
8. **Review against the Critic pass and anti-AI-slop rules** before presenting to the learner.

## Writing for comprehension (progressive pacing)
For any concept the learner has not yet demonstrated in `los context`, never compress multiple unfamiliar terms into a single terse paragraph:
- **One new idea per section.** Split multi-part mechanisms into numbered `steps` or clearly titled sections.
- **Problem → Mechanism → Everyday analogy (with limits) → Running example.** Start with the problem, explain *how* the mechanism actually works, state where any analogy breaks down, and ground it in the running example.
- **Define at first use; no unexplained jargon clusters.** Use `definition` blocks and include a compact glossary in `notes.md`.
- **Scope `reveal_after` (`data-los-reveal-after`) tightly.** Hide only post-answer follow-ups or the *explore* lab after a *predict* item—never wrap subsequent instructional sections inside a hidden block.
- **Match learner depth.** Keep already-demonstrated prerequisites to a brief recap.

## Build & anti-AI-slop rules (enforced by sandbox & Critic)
- Link `/sdk/lesson.css` and `<script src="/sdk/learning-sdk.js" defer>`. Zero CDNs, remote fonts, images, or `fetch` (`connect-src 'none'`).
- Capture evidence with declarative components (`quiz`, `prediction`, `feynman`, `explain`, `practice`, `reflection`) or `window.Learning.*`. Every `question_id` must exist in `assessment.json`. Never put answer keys or hints in HTML.
- No decorative gradients, glassmorphism, glowing shadows, emoji icons, card grids, nested cards, hero banners, or oversized headings.
- Stable lowercase ids (`a-z0-9.-_`). Native keyboard-accessible controls, `<title>/<desc>` on SVG, `aria-live` on readouts, reduced-motion safe, no `alert/confirm`, no storage APIs.

## Critic pass (mandatory before publishing)
- Accuracy: every claim matches a cited source; simplifications state their limits.
- Cognitive load: terms defined on first use, at most one major new concept per section, analogies state limits.
- Progressive disclosure & answer leakage: `reveal_after` scoped tightly; prose does not leak answers right before/under checkpoints.
- Visual restraint: uses shared design system (`lesson.yaml` + `los render` or `--los-*` tokens), no card soup or decorative clutter.
- Answer keys independently re-derived; distractors tied to real misconceptions; hints do not reveal answers early.
- Accessibility: keyboard operable, AA contrast via tokens, text alternatives for visuals, mobile-friendly.

## Revising a lesson & failure handling
- Bump `version` in `manifest.yaml` (and changed `assessment.json` assessments). Re-run `los render` if `lesson.yaml` changed.
- Cannot verify content: ship `notes.md` only as draft without unverified assessment items.
- No browser: provide `notes.md` and run activities in conversation (`skills/teach`).
