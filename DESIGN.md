# Learning OS Design System

One design system serves the **Learning Portal** (React) and every **generated lesson or artifact** (sandboxed HTML).
It synthesizes four core design disciplines:

- **Precision application shell** — crisp hairline borders over heavy shadows, high-signal density without clutter, restrained monochrome surfaces, single purposeful accent.
- **Editorial long-form reading** — generous whitespace, unitless line height, 66-character measure, unhurried transitions between prose and figures.
- **Exploratory interactive learning** — progressive disclosure, predict → explore → explain loops, manipulable visual models, immediate task-focused feedback.
- **Context-aware adaptive artifacts** — flexible self-contained formats tailored to the subject while inheriting one coherent visual language.

Source of truth: [`runtime/sdk/src/tokens.css`](runtime/sdk/src/tokens.css) (tokens) and [`runtime/sdk/src/lesson.css`](runtime/sdk/src/lesson.css) (lesson components). The portal maps the same tokens into Tailwind via [`runtime/portal/src/styles.css`](runtime/portal/src/styles.css).

## Detailed references (progressive disclosure)

- **Components & container discipline:** [`docs/COMPONENTS.md`](docs/COMPONENTS.md)
- **Semantic content & `los render`:** [`docs/RENDERING.md`](docs/RENDERING.md)
- **Context-aware visualizations:** [`docs/VISUALIZATION.md`](docs/VISUALIZATION.md)

## 1. Core principles

1. **Content first.** The material is the interface. No hero banners inside lessons, no decorative gradients or glowing effects.
2. **One clear next step.** The Overview opens with the single recommended action, its reason, and its evidence IDs.
3. **Status is symbol + word.** Every learning status pairs a symbol (`○ ◌ ◐ ● ★ ↻`) with a label; colour only reinforces meaning.
4. **Honest states.** Saving, offline, queued, pending evaluation, and error states are always visible and say what to do.
5. **Editorial reading over card soup.** Long-form lessons read like a well-typeset book (`66ch` measure). Use containers only where grouping or interaction genuinely requires them.
6. **Accessible by default.** WCAG 2.2 AA contrast in light and dark themes, keyboard operation, visible focus rings, text alternatives for every diagram, and `prefers-reduced-motion` support.

## 2. Tokens & typography

| Group | Tokens | Values & rationale |
|---|---|---|
| **Sans** | `--los-font-sans` | `"Inter", "Be Vietnam Pro", -apple-system, BlinkMacSystemFont, "Segoe UI Variable", "Segoe UI", system-ui, ...` (no external CDN; full Vietnamese diacritics). |
| **Serif** | `--los-font-serif` | `"Newsreader", "Source Serif 4", "Iowan Old Style", "Noto Serif", Georgia, ...` used for editorial lesson titles (`h1`) and math expressions. |
| **Mono** | `--los-font-mono` | `"JetBrains Mono", "SF Mono", "Cascadia Code", Consolas, ...` for code, IDs, telemetry readouts, and tabular metadata. |
| **Type scale** | `--los-text-2xs..3xl` | `12 / 13 / 14 / 15 (UI) / 17 (reading) / 19 / 23 / 28 / 34 px`. Restrained hierarchy; never oversized. |
| **Rhythm** | `--los-leading`, `--los-measure` | `1.68` unitless reading line-height (clears stacked Vietnamese diacritics like `ễ`, `ộ`, `ử`); `1.5` UI leading; `66ch` measure. |
| **Space** | `--los-space-1..9` | `4, 8, 12, 16, 20, 24, 32, 48, 64 px` on a 4px grid. |
| **Shape** | `--los-radius-xs..lg` | `4 / 6 / 8 / 12 px`; `1px` hairline borders. Architectural controls (`6px`), not oversized `999px` pills. |
| **Light surfaces** | `bg`, `bg-subtle`, `surface`, `elevated` | Warm paper `#fafaf8`, subtle `#f4f3ef`, crisp white `#ffffff`, hairline `#e0dfd9`. |
| **Dark surfaces** | `bg`, `bg-subtle`, `surface`, `elevated` | Layered near-black ladder `#0b0c0e` → `#111317` → `#16181d` → `#1c1f26`, hairline `#2a2e38`. |
| **Accent & Status** | `accent`, `success`, `warning`, `danger`, `info` | Accent `#2754c5` (light) / `#7aa2ff` (dark). Each status has base, `-soft`, and `-border` tokens. |
| **Diagram** | `--los-diagram-*` | `bg`, `node`, `node-alt`, `node-stroke`, `edge`, `focus`, `flow`, `warn`, `fault`, `muted`. |

Themes follow `:root[data-theme="light"|"dark"]` or `prefers-color-scheme: dark`. The portal synchronizes theme changes live into open lesson frames via the `LessonBridge`.

## 3. Page archetypes

| Archetype | Design focus | Layout & behavior |
|---|---|---|
| **Dashboard** (`Overview`) | Precision workspace | Goals bar, focused "Next step" spotlight, hairline lists for progress, attention, and recent activity. No vanity widgets. |
| **Lesson** (`data-archetype="lesson"`) | Editorial reading | `740px` max container, `66ch` prose measure, serif `h1`, subtle section dividers, inline definitions and checkpoints. |
| **Interactive Lab** (`data-archetype="lab"`) | Exploratory learning | `900px` max stage, `.los-lab` container with synchronized controls, vector figure, and monospace live readout. |
| **Assessment** (`data-archetype="assessment"`, `Assessments`, `Review`) | Focused evaluation | Distraction-free `700px` column, tactile choice rows, progressive hints rail, honest confidence & rubric framing. |
| **Generated Artifact** (`data-archetype="artifact"`) | Context-aware artifact | `900px` flexible stage for domain-specific simulations, timelines, or explorations inheriting all `--los-*` tokens. |

## 4. Anti-AI-slop rules

Never introduce these unless explicitly justified by a pedagogical goal:

- Decorative gradients, glassmorphism, or glowing shadows.
- Card grids or cards nested inside cards (prefer hairline lists, whitespace, and dividers).
- Emoji as UI icons (use monochrome 16px SVGs in the portal and typographic labels in lessons).
- Generic hero banners inside lessons or oversized display typography.
- Repetitive 3-column feature grids, vanity charts, or decorative motion.
- Hardcoded hex colours, inline `<style>` reinventing buttons/inputs, or external CDN links.

## 5. Mandatory UI generation workflow

1. Identify the learning objective(s) and Bloom level (`manifest.yaml`).
2. Select the page archetype (`lesson`, `lab`, `assessment`, or `artifact`).
3. Choose existing semantic blocks (`docs/COMPONENTS.md`) before inventing custom markup.
4. Author structured content in `lesson.yaml` (`docs/RENDERING.md`) whenever possible.
5. Add a custom `visualization` block only when interaction or spatial structure materially improves understanding (`docs/VISUALIZATION.md`).
6. Compile with `los render learning/<topic>/lesson.yaml` and run `los validate`.
7. Inspect keyboard flow, reduced motion, Vietnamese/UTF-8 rendering, and mobile layout (Critic pass).
