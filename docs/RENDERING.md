# Semantic Content & Rendering Contract

Agents do not need to hand-write CSS or boilerplate HTML for standard lessons. Instead, separate **pedagogical structure** (`lesson.yaml`) from **presentation** (`los render` + `/sdk/lesson.css`).

```text
Agent-authored lesson.yaml
  → Pydantic schema + assessment cross-check (`validate_lesson_document`)
  → Deterministic HTML5 compiler (`render_lesson_html` / `los render`)
  → Sandboxed lesson.html + /sdk/lesson.css + /sdk/learning-sdk.js
```

## CLI usage

```bash
los render learning/01-topic/lesson.yaml          # writes learning/01-topic/lesson.html
los render learning/01-topic/lesson.yaml --check  # verifies lesson.html matches lesson.yaml
los validate                                      # validates manifest, assessment, and lesson.yaml
```

Whenever a lesson folder contains `lesson.yaml`, `los validate` automatically validates its schema, `reveal_after` targets, and that every `question_id` exists in `assessment.json`.

## `lesson.yaml` top-level schema (`schema_version: 1`)

```yaml
schema_version: 1
lesson_id: network-isolation          # matches manifest.yaml id
archetype: lesson                     # lesson | lab | assessment | artifact
lang: en                              # e.g. en, vi
eyebrow: "Container networking · Lesson 1"
title: "Network isolation and naming"
lede: "One-sentence summary of what the lesson resolves."
estimated_minutes: 15
prerequisites: ["docker run basics"]
objectives:
  - bloom: understand
    description: "Explain what a network namespace isolates."
sections:
  - id: problem
    title: "A puzzle to start"
    blocks:
      - type: paragraph
        text: "Prose with `inline code`, **bold**, and *italic*."
summary:
  - "Concise takeaway."
reflection:
  type: reflection
  concept_id: network-namespace
  prompt: "What surprised you?"
complete_button: true
sources:
  - title: "Official documentation"
    url: "https://example.org/docs"
limitations: "Explicit scope boundaries and simplifications."
```

## Semantic block types (`blocks[]`)

| `type` | Required fields | Optional fields | Notes |
|---|---|---|---|
| `paragraph` | `text` | — | Escaped HTML; supports `` `code` ``, `**bold**`, `*italic*`. |
| `heading` | `text` | `level` (`2\|3`), `id` | Sub-headings inside a section. |
| `list` | `items[]` | `ordered` (`false`) | Bullet or numbered list. |
| `steps` | `items[]` | — | Connected vertical step sequence (interactive step-by-step progression). |
| `definition` | `term`, `definition` | `note` | Left-accented term definition. |
| `callout` | `kind`, `title`, `body` | — | `kind`: `key_insight \| misconception \| socratic \| note`. |
| `worked_example` | `title`, `steps[]` | `problem`, `takeaway` | Step-by-step worked example before practice. |
| `comparison` | `columns[]` (`title`, `points[]`) | — | 2–4 side-by-side columns. |
| `code` | `code` | `language`, `caption` | Syntax block with copy button. |
| `math` | `expression` | `caption`, `display` | Accessible formula display (`role="math"`). |
| `quiz` | `question_id`, `prompt` | `input_type`, `choices[]`, `hints`, `confidence`, `kind_label`, `submit_label`, `objective_id`, `assessment_id` | `input_type`: `multiple_choice \| true_false \| multiple_select \| short_answer`. |
| `prediction` | `question_id`, `prompt`, `choices[]` | `kind_label`, `confidence`, `submit_label`, `objective_id` | Predict-first checkpoint; pair with `reveal_after`. |
| `feynman` | `prompt` | `question_id`, `concept_id`, `objective_id`, `kind_label`, `placeholder`, `confidence`, `submit_label` | Includes live word counter; always graded by rubric. |
| `explain` | `prompt` | `question_id`, `concept_id`, `objective_id`, `kind_label`, `placeholder`, `confidence`, `submit_label` | Post-simulation explanation prompt. |
| `practice` | `question_id`, `prompt` | `criteria[]`, `kind_label`, `placeholder`, `confidence`, `submit_label`, `objective_id` | Deliberate practice submission. |
| `reflection` | `prompt` | `concept_id`, `confidence`, `submit_label` | End-of-lesson metacognitive reflection. |
| `visualization` | `title`, `description`, (`svg` or `html`) | `caption`, `controls_html`, `readout_id`, `script` | Context-aware custom interactive visual inheriting tokens. |
| `reveal_after` | `question_id`, `blocks[]` | — | Hidden until `<question_id>` is submitted. Scope tightly. |

## When to write custom HTML instead of `lesson.yaml`

If an artifact is a **standalone full-viewport interactive tool** (e.g. a dedicated algorithm sandbox, interactive music keyboard, or canvas physics explorer) where `lesson.yaml` prose sections would get in the way, author a custom HTML file using `data-archetype="lab"` or `"artifact"`, linking `/sdk/lesson.css` and `/sdk/learning-sdk.js`, and consuming only `--los-*` tokens.
