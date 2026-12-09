# Learning OS Component Library

Components live in two places that share [`runtime/sdk/src/tokens.css`](../runtime/sdk/src/tokens.css):

- **Portal components** (`runtime/portal/src/ui.tsx`, `Item.tsx`): React UI for navigation, curriculum, review, practice, assessments, and analytics.
- **Lesson components** (`runtime/sdk/src/lesson.css` + `lesson.ts`): Framework-free HTML/CSS/SDK primitives used inside sandboxed lessons and compiled by `los render`.

## Container discipline (avoid card soup)

Do **not** wrap every paragraph, heading, or list item in a bordered box.

- **Plain editorial flow** (no container): headings, paragraphs, bullet lists, numbered lists, definitions (uses left hairline accent only), and sources footer.
- **Bordered / tinted surface** (use sparingly): `.los-activity` (interactive forms), `.los-lab` (simulation stages), `.los-worked-example`, `.los-summary`, and semantic callouts (`.los-key-insight`, `.los-misconception`, `.los-socratic`).
- **Never nest cards inside cards.** Inside `.los-activity`, use hairline option rows (`.los-choices`), subtle left-rail `.los-hints`, and bordered `.los-feedback`.

## Lesson components (`lesson.css`)

| Component | Markup / Class | Purpose & rules |
|---|---|---|
| Page root | `<main class="los-lesson" data-archetype="lesson\|lab\|assessment\|artifact">` | Sets reading width (`740px` editorial, `900px` lab/artifact, `700px` assessment). |
| Header | `<header>` with `.los-eyebrow`, `<h1>`, `.los-lede`, `.los-meta-row` | Serif title, concise lede (`66ch`), optional time & prerequisites. |
| Objectives | `ul.los-objectives` with `.los-bloom` | Hairline list pairing Bloom verb level with observable objective. |
| Definition | `.los-definition` + `.los-definition-term` | Left-accented term introduction; define terms at first use. |
| Callouts | `.los-callout` + `.los-key-insight \| .los-misconception \| .los-socratic \| .los-note` | One idea per callout; title in `.los-callout-title`. No emoji prefixes. |
| Worked example | `.los-callout.los-worked-example` | Problem statement + numbered `<ol>` steps before independent practice. |
| Steps | `ol.los-steps` | Numbered cognitive sequence with connected vertical rail. |
| Comparison | `.los-compare` | Side-by-side contrast (`2–4` columns) with hairline column dividers. |
| Code block | `.los-code-block` with `.los-code-header` & `[data-los-copy]` | Language label, copy button, crisp monospace `<pre><code>`. |
| Math | `.los-math` + optional `.los-math-caption` | Centered serif/tabular formula block with `role="math"` and `aria-label`. |
| Lab / Simulation | `.los-lab` with `.los-sim-controls`, `.los-diagram`, `.los-sim-readout` | Interactive visualization stage with live `aria-live="polite"` text readout. |
| Activity | `form.los-activity[data-los=...]` | Recorded interaction (`quiz`, `prediction`, `feynman`, `explain`, `practice`, `reflection`). |
| Choices | `fieldset.los-choices` | Tactile radio/checkbox option rows with `:has(input:checked)` highlight. |
| Hints | `[data-los-hint]` + `ol.los-hints[data-los-hints]` | Sequential hints released by the runtime; level 5 requires confirmation. |
| Feedback | `.los-feedback[data-los-feedback]` | Runtime-populated `role="status"` feedback (`met`, `partially_met`, `not_met`, `error`). |
| Reveal after | `[data-los-reveal-after="<question_id>"]` with `hidden` | Reveals follow-up exploration/explanation only after submitting `<question_id>`. |
| Summary & Sources | `.los-summary`, `footer.los-sources` | End-of-lesson synthesis, reflection, `[data-los-complete]`, and cited sources + limits. |

## Portal primitives (`runtime/portal/src/ui.tsx`)

- `Icon`: 16px monochrome SVG icons (`strokeWidth={1.5}`) — never use emoji for UI chrome.
- `Breadcrumbs`: hierarchical path (`Lessons / ...`, `Assessments / ...`, `Practice / ...`).
- `StatusBadge`: always renders `STATUS[s].icon` + `STATUS[s].label` with tooltip rationale.
- `BloomLadder`: compact 6-level cognitive overview (`remember` → `create`).
- `PageHeader`, `Section`, `Empty`, `ErrorBox`, `Loading`, `SyncBanner`, `Markdown`.
