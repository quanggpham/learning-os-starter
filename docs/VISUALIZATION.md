# Educational Visualization Guidelines

Visualizations and simulations in Learning OS pair exploratory manipulation (learn by testing hypotheses) with context-aware visual selection (choose the right visual form for the subject). Every visual element must earn its place by making an invisible mechanism visible or letting the learner test a hypothesis.

## 1. Decision rule: when to visualize

- **Use plain text** for definitions, arguments, rules, and short examples. Never add a diagram just to decorate a page.
- **Use a static SVG diagram** (`figure.los-figure.los-diagram`) for spatial structure, containment, data flow, or prerequisites.
- **Use an interactive lab** (`visualization` block / `.los-lab`) when the objective requires **predict → manipulate → observe → explain** (algorithms, packet routing, state transitions, math functions, transactions, musical intervals).

## 2. Subject-to-format mapping

| Subject pattern | Recommended visual form |
|---|---|
| Step-by-step algorithm / execution | Play/Step/Reset state stepper with highlighted active line/node + variable trace readout. |
| Data structures & trees | SVG node-edge graph with `.focus`, `.flow`, and `.fault` transitions on state change. |
| Networking / protocols / transactions | Interactive topology + parameter selectors (`select` / range sliders) + live outcome readout. |
| Mathematical functions & geometry | SVG coordinate plot with range sliders updating curve, slope, or area in real time. |
| Chronology / historical causality | Horizontal or vertical hairline timeline with primary-source toggle details. |
| Code / configuration debugging | `.los-code-block` or side-by-side `.los-compare` showing broken vs fixed state. |

## 3. Inheriting the design system

Custom SVG and HTML visualizations run inside the lesson stylesheet (`/sdk/lesson.css`) and **must** use the semantic tokens rather than hardcoded colors:

- **SVG classes provided by `lesson.css`**:
  - `.node` (primary entity box/circle), `.node-alt` (secondary container), `.edge` (structural connector),
  - `.flow` (active valid path, `--los-diagram-flow`), `.warn` (caution state, `--los-diagram-warn`),
  - `.fault` (dashed error/blocked path, `--los-diagram-fault`), `.focus` (highlighted element, `--los-diagram-focus`),
  - `.label-muted` (secondary SVG text).
- **Direct token usage** for custom CSS or canvas drawing: read `getComputedStyle(document.documentElement).getPropertyValue("--los-accent")` etc., or style SVG/HTML with `var(--los-surface)`, `var(--los-border)`, `var(--los-text)`, `var(--los-font-mono)` so light and dark themes switch automatically.

## 4. Pedagogical & accessibility requirements

1. **Text alternative is mandatory:** Every `visualization` / SVG needs a clear `description` (`<title>` and `<desc>` on `<svg>`, `role="img"`).
2. **Live readout:** Every interactive simulation must update an `aria-live="polite"` `.los-sim-readout` element explaining *what happened and why* in words, so insight never depends on colour or sight alone.
3. **Keyboard operable:** Use native `<select>`, `<input type="range">`, `<input type="checkbox">`, and `<button>` controls inside `.los-sim-controls`.
4. **Record exploration:** Call `window.Learning.recordSimulation({ action, state, conceptId })` when controls change (automatically throttled to 1 event per 2s by the SDK).
5. **State simplifications honestly:** Explain in the caption or lesson limitations what the model leaves out (e.g. "Simplified to Linux bridge behavior; omits IPv6 and host-mode networking").
6. **No decorative motion:** Animate only in response to a learner action and respect `@media (prefers-reduced-motion: reduce)`.
