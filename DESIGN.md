# Design system

One design system serves the **Learning Portal** (trusted React app) and every **generated lesson** (sandboxed HTML).
Its job is to keep attention on the material: calm surfaces, readable text, one clear next action, status that never
relies on colour alone. Source of truth: `runtime/sdk/src/tokens.css` (tokens) and `runtime/sdk/src/lesson.css`
(lesson components). The portal maps the same tokens into Tailwind in `runtime/portal/src/styles.css`.

## 1. Principles

1. **The material is the interface.** No decorative gradients, illustrations or motion. Hierarchy comes from type size,
   weight and space.
2. **One next step.** The overview opens with the single recommended next action as a large statement, its reason and
   its evidence. Everything else is secondary.
3. **Status is symbol + word.** Every learning status pairs an icon with a label, and colour only reinforces it.
4. **Honest states.** Loading, empty, error, offline and "saved in this browser" states are always visible and say what
   to do. Nothing pretends to be saved when it is not.
5. **Lessons feel like reading, not like an app.** A single readable column (~68 characters), activities inline where
   the idea is introduced.
6. **Accessible by default.** WCAG 2.2 AA contrast, keyboard operation, visible focus, text alternatives, reduced motion.

## 2. Tokens

| Group | Tokens | Notes |
|---|---|---|
| Type | `--los-font-sans` (system UI stack), `--los-font-mono`; sizes `xs 13px`, `sm 15px`, `base 17px`, `lg 20px`, `xl 26px`, `2xl 34px`, `3xl 46px` | System fonts only: lessons cannot load web fonts, and system fonts render fast and familiar on every OS. |
| Rhythm | `--los-leading 1.6`, `--los-leading-tight 1.2`, `--los-measure 68ch` | Body line length capped for reading. |
| Space | `--los-space-1..8` = 4, 8, 12, 16, 24, 32, 48, 72 px | |
| Shape | radius `6 / 10 / 16 px`, 1px borders | Radius grows with element size; hairlines over shadows. |
| Colour | `bg`, `surface`, `elevated`, `text`, `text-muted`, `border`, `border-strong`, `accent` (#2155cf), `accent-soft` | Light and dark themes; dark follows the system unless the learner chooses. |
| Status | `success`, `warning`, `danger`, `info`, each with `-soft` | Only for status and feedback, always with an icon or word. |
| Diagram | `diagram-node`, `-node-stroke`, `-edge`, `-focus`, `-muted`, `-flow`, `-fault` | Semantic colours for SVG figures. |
| Motion | `--los-duration-fast 120ms`, `--los-duration 200ms`, `--los-duration-slow 320ms`, `--los-ease` | Motion only answers a learner action; disabled under `prefers-reduced-motion`. |
| Focus | `--los-focus` (2px gap + 2px accent ring) | Never removed. |

Themes: `:root[data-theme="dark"]` or `prefers-color-scheme: dark`. The portal passes the learner's theme to each lesson
in the bridge's `init` message, so lessons match.

## 3. Learning status vocabulary

| Status | Symbol | Label | Meaning shown on hover |
|---|---|---|---|
| unassessed | ○ | Not assessed | No evidence yet; not the same as not knowing it. |
| insufficient_evidence | ◌ | Needs evidence | Some evidence, not enough for this level, or waiting for evaluation. |
| developing | ◐ | Developing | Latest evidence partial or not yet met. |
| demonstrated | ● | Demonstrated | Met, with some assistance. |
| demonstrated_independently | ★ | Independent | Met without hints or prompting. |
| requires_review | ↻ | Review needed | Demonstrated before; retention or later evidence says revisit. |

Answer feedback uses ✓ (met), ◐ (partly), ↻ (not yet), ◌ (waiting for evaluation), ! (not recorded). "Wrong" and red
crosses are not used for learning attempts: a not-yet answer is a normal part of learning.

## 4. Portal layout

```
┌──────────────┬──────────────────────────────────────────────┐
│ Learning OS  │  [sync banner, only when something is unsent]│
│              │                                              │
│ Overview     │  Working towards: <goal>                     │
│ Curriculum   │  Begin the next lesson                       │
│ Lessons      │  START: NETWORK ISOLATION        ← 46px bold │
│ Practice     │  reason · evidence ids                       │
│ Review       │  [Open]                                      │
│ Assessments  │                                              │
│ Knowledge    │  Progress by module   │  Needs attention     │
│ Analytics    │  ───────────────────  │  ─────────────────   │
│ Settings     │  hairline lists, no card grids               │
└──────────────┴──────────────────────────────────────────────┘
```

- Left text navigation (top bar on small screens), `aria-current` on the active page, a skip link, focus moved to the
  main region on navigation.
- Content column max 1040px, left aligned. Sections are titled lists separated by hairlines rather than grids of cards.
- The Curriculum page opens with **Why this plan**: the goals it was built for, success criteria, what is out of
  scope and what was left out on purpose, with a notice when the requirements changed after the plan was made. Each
  module shows its one-line rationale.
- The **Bloom ladder** shows the six levels for a lesson; levels it targets carry their status, others are faint.
- The **concept map** draws prerequisites left to right by depth (SVG, `role="img"` with a title) and is followed by
  the same information as an accessible list.

## 5. Lesson components (`lesson.css`)

| Component | Class / attribute | Use |
|---|---|---|
| Page | `.los-lesson` with `header .los-eyebrow / h1 / .los-lede` | Every lesson. |
| Objectives | `.los-objectives` with `.los-bloom` labels | Top of lesson. |
| Activity | `form.los-activity[data-los=quiz|prediction|explain|feynman|reflection|practice]` with `.los-activity-kind`, `.los-activity-title` | All recorded interactions. |
| Choices | `.los-choices` (fieldset with visually hidden legend) | Choice items. |
| Hints | `[data-los-hint]` button + `ol.los-hints[data-los-hints]` | Sequential hints; level 5 asks for confirmation. |
| Feedback | `.los-feedback[data-los-feedback]` with `data-outcome=met|partially_met|not_met|error` | Runtime result, `role=status`. |
| Reveal after predicting | `[data-los-reveal-after="<question id>"]` | Predict → explore → explain. |
| Callouts | `.los-callout` + `.los-key-insight`, `.los-misconception`, `.los-socratic`, `.los-worked-example` | One idea each; title in `.los-callout-title`. |
| Compare | `.los-compare` | Side-by-side contrasts. |
| Figures | `figure.los-figure.los-diagram` with SVG classes `node`, `edge`, `flow`, `fault`, `focus`, `label-muted` | Diagrams; SVG needs `<title>` and `<desc>`. |
| Simulation | `.los-sim-controls`, `.los-sim-readout` (`aria-live`) | Controls with a live text readout so the result is not only visual. |
| Summary / sources | `.los-summary`, `.los-sources` | End of lesson. |
| Save status | `.los-status` pill | Added automatically by the SDK: "All work saved", "Saved on this device…", errors. |

## 6. Writing

- Sentence case everywhere; no all-caps labels.
- Buttons say what happens: "Check", "Lock in prediction", "Submit for evaluation", "Finish session".
- Errors say what happened and what to do ("Start it with `los serve`; your saved work is not lost").
- Empty states invite the next action ("Tell your agent what you want to learn…").
- Never praise effort or completion as achievement; feedback describes the work.

## 7. Accessibility checklist

- Contrast AA in both themes (status text colours are darkened for light mode).
- All controls reachable and operable by keyboard; focus ring always visible.
- Every SVG figure has a title and description or a text equivalent next to it.
- Live regions for feedback, sync status and simulation readouts.
- Audio (e.g. the music keyboard) is optional: every note is also shown as text.
- `prefers-reduced-motion` disables transitions.
