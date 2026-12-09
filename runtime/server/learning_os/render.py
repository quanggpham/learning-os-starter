"""Semantic content model and deterministic HTML renderer for Learning OS lessons and artifacts.

Separates pedagogical authoring (YAML/JSON semantic blocks) from visual presentation (/sdk/lesson.css + /sdk/learning-sdk.js).
All prose and attributes are HTML-escaped; custom visualizations live in explicit `visualization` blocks that inherit
design tokens and require an accessible text description.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Annotated, Literal, Union

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .contracts import Bloom, Id


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- Semantic blocks

class ObjectiveItem(Strict):
    bloom: Bloom
    description: str = Field(min_length=1)


class ChoiceOption(Strict):
    id: str = Field(min_length=1)
    text: str = Field(min_length=1)


class ComparisonColumn(Strict):
    title: str = Field(min_length=1)
    points: list[str] = Field(min_length=1)


class SourceEntry(Strict):
    title: str = Field(min_length=1)
    url: str | None = None
    note: str | None = None


class HeadingBlock(Strict):
    type: Literal["heading"]
    level: Literal[2, 3] = 2
    id: str | None = None
    text: str = Field(min_length=1)


class ParagraphBlock(Strict):
    type: Literal["paragraph"]
    text: str = Field(min_length=1)


class ListBlock(Strict):
    type: Literal["list"]
    ordered: bool = False
    items: list[str] = Field(min_length=1)


class StepsBlock(Strict):
    type: Literal["steps"]
    items: list[str] = Field(min_length=1)


class DefinitionBlock(Strict):
    type: Literal["definition"]
    term: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    note: str | None = None


class CalloutBlock(Strict):
    type: Literal["callout"]
    kind: Literal["key_insight", "misconception", "socratic", "note"]
    title: str = Field(min_length=1)
    body: str = Field(min_length=1)


class WorkedExampleBlock(Strict):
    type: Literal["worked_example"]
    title: str = Field(min_length=1)
    problem: str = ""
    steps: list[str] = Field(min_length=1)
    takeaway: str | None = None


class ComparisonBlock(Strict):
    type: Literal["comparison"]
    columns: list[ComparisonColumn] = Field(min_length=2, max_length=4)


class CodeBlock(Strict):
    type: Literal["code"]
    language: str = "text"
    caption: str | None = None
    code: str = Field(min_length=1)


class MathBlock(Strict):
    type: Literal["math"]
    expression: str = Field(min_length=1)
    caption: str | None = None
    display: bool = True


class QuizBlock(Strict):
    type: Literal["quiz"]
    question_id: Id
    kind_label: str = "Check your understanding"
    prompt: str = Field(min_length=1)
    input_type: Literal["multiple_choice", "true_false", "multiple_select", "short_answer"] = "multiple_choice"
    choices: list[ChoiceOption] = []
    hints: int = Field(default=0, ge=0, le=4)
    confidence: bool = False
    submit_label: str = "Check"
    objective_id: Id | None = None
    assessment_id: Id | None = None

    @model_validator(mode="after")
    def check_choices(self):
        if self.input_type in ("multiple_choice", "multiple_select") and len(self.choices) < 2:
            raise ValueError(f"quiz '{self.question_id}' ({self.input_type}) needs at least 2 choices")
        return self


class PredictionBlock(Strict):
    type: Literal["prediction"]
    question_id: Id
    kind_label: str = "Predict first"
    prompt: str = Field(min_length=1)
    choices: list[ChoiceOption] = Field(min_length=2)
    confidence: bool = False
    submit_label: str = "Lock in prediction"
    objective_id: Id | None = None


class FeynmanBlock(Strict):
    type: Literal["feynman"]
    question_id: Id | None = None
    concept_id: Id | None = None
    objective_id: Id | None = None
    kind_label: str = "Feynman explanation"
    prompt: str = Field(min_length=1)
    placeholder: str = "Explain in plain words as if to a friend..."
    confidence: bool = False
    submit_label: str = "Submit my explanation"


class ExplainBlock(Strict):
    type: Literal["explain"]
    question_id: Id | None = None
    concept_id: Id | None = None
    objective_id: Id | None = None
    kind_label: str = "Explain what you observed"
    prompt: str = Field(min_length=1)
    placeholder: str = "Describe why this happens in your own words..."
    confidence: bool = False
    submit_label: str = "Submit explanation"


class PracticeBlock(Strict):
    type: Literal["practice"]
    question_id: Id
    kind_label: str = "Practice task"
    prompt: str = Field(min_length=1)
    criteria: list[str] = []
    placeholder: str = "Write your solution or diagnosis..."
    confidence: bool = False
    submit_label: str = "Submit practice"
    objective_id: Id | None = None


class ReflectionBlock(Strict):
    type: Literal["reflection"]
    prompt: str = Field(min_length=1)
    concept_id: Id | None = None
    confidence: bool = True
    submit_label: str = "Save reflection"


class VisualizationBlock(Strict):
    type: Literal["visualization"]
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)  # accessible text alternative
    caption: str | None = None
    controls_html: str | None = None
    svg: str | None = None
    html: str | None = None
    readout_id: str | None = None
    script: str | None = None

    @model_validator(mode="after")
    def has_visual_payload(self):
        if not (self.svg or self.html):
            raise ValueError("visualization block needs `svg` or `html`")
        return self


class RevealAfterBlock(Strict):
    type: Literal["reveal_after"]
    question_id: Id
    blocks: list["ContentBlock"] = Field(min_length=1)


ContentBlock = Annotated[
    Union[
        HeadingBlock,
        ParagraphBlock,
        ListBlock,
        StepsBlock,
        DefinitionBlock,
        CalloutBlock,
        WorkedExampleBlock,
        ComparisonBlock,
        CodeBlock,
        MathBlock,
        QuizBlock,
        PredictionBlock,
        FeynmanBlock,
        ExplainBlock,
        PracticeBlock,
        ReflectionBlock,
        VisualizationBlock,
        RevealAfterBlock,
    ],
    Field(discriminator="type"),
]
RevealAfterBlock.model_rebuild()


class SectionSpec(Strict):
    id: str | None = None
    title: str = Field(min_length=1)
    blocks: list[ContentBlock] = Field(min_length=1)


class LessonDocument(Strict):
    schema_version: Literal[1] = 1
    lesson_id: Id
    archetype: Literal["lesson", "lab", "assessment", "artifact"] = "lesson"
    lang: str = "en"
    eyebrow: str = ""
    title: str = Field(min_length=1)
    lede: str = ""
    estimated_minutes: int | None = Field(default=None, ge=1)
    prerequisites: list[str] = []
    objectives: list[ObjectiveItem] = []
    sections: list[SectionSpec] = Field(min_length=1)
    summary: list[str] = []
    reflection: ReflectionBlock | None = None
    complete_button: bool = True
    complete_label: str = "I have finished this lesson"
    sources: list[SourceEntry] = []
    limitations: str = ""


# ---------------------------------------------------------------- Inline formatting & escaping

_CODE_RE = re.compile(r"`([^`]+)`")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_ITALIC_RE = re.compile(r"(?<!\*)\*([^*]+?)\*(?!\*)")


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


def _format_inline(text: str) -> str:
    """Escape HTML, then render lightweight inline `code`, **bold**, and *italic*."""
    placeholders: list[str] = []

    def stash_code(m: re.Match) -> str:
        idx = len(placeholders)
        placeholders.append(f"<code>{_esc(m.group(1))}</code>")
        return f"\x00CODE{idx}\x00"

    stashed = _CODE_RE.sub(stash_code, text)
    escaped = _esc(stashed)
    escaped = _BOLD_RE.sub(r"<strong>\1</strong>", escaped)
    escaped = _ITALIC_RE.sub(r"<em>\1</em>", escaped)
    for idx, snippet in enumerate(placeholders):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", snippet)
    return escaped


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "section"


# ---------------------------------------------------------------- Block renderers

def _render_confidence(include: bool) -> str:
    if not include:
        return ""
    return (
        '<label>Confidence '
        '<select name="confidence">'
        '<option value="">—</option>'
        '<option value="1">1 guess</option>'
        '<option value="3">3 fairly sure</option>'
        '<option value="5">5 certain</option>'
        "</select></label>"
    )


def _render_block(b: ContentBlock, scripts: list[str]) -> str:
    if b.type == "heading":
        tag = f"h{b.level}"
        id_attr = f' id="{_esc(b.id)}"' if b.id else ""
        return f"<{tag}{id_attr}>{_format_inline(b.text)}</{tag}>"

    if b.type == "paragraph":
        return f"<p>{_format_inline(b.text)}</p>"

    if b.type == "list":
        tag = "ol" if b.ordered else "ul"
        items = "".join(f"<li>{_format_inline(item)}</li>" for item in b.items)
        return f"<{tag}>{items}</{tag}>"

    if b.type == "steps":
        items = "".join(f"<li>{_format_inline(item)}</li>" for item in b.items)
        return f'<ol class="los-steps">{items}</ol>'

    if b.type == "definition":
        note = f'<p class="los-muted">{_format_inline(b.note)}</p>' if b.note else ""
        return (
            '<div class="los-definition">'
            f'<span class="los-definition-term">{_format_inline(b.term)}</span>'
            f"<p>{_format_inline(b.definition)}</p>{note}"
            "</div>"
        )

    if b.type == "callout":
        cls = {
            "key_insight": "los-key-insight",
            "misconception": "los-misconception",
            "socratic": "los-socratic",
            "note": "los-note",
        }[b.kind]
        return (
            f'<aside class="los-callout {cls}">'
            f'<span class="los-callout-title">{_format_inline(b.title)}</span>'
            f"<p>{_format_inline(b.body)}</p>"
            "</aside>"
        )

    if b.type == "worked_example":
        problem = f"<p>{_format_inline(b.problem)}</p>" if b.problem else ""
        steps = "".join(f"<li>{_format_inline(s)}</li>" for s in b.steps)
        takeaway = f'<p class="los-muted">{_format_inline(b.takeaway)}</p>' if b.takeaway else ""
        return (
            '<aside class="los-callout los-worked-example">'
            f'<span class="los-callout-title">{_format_inline(b.title)}</span>'
            f"{problem}<ol>{steps}</ol>{takeaway}"
            "</aside>"
        )

    if b.type == "comparison":
        cols = []
        for col in b.columns:
            pts = "".join(f"<li>{_format_inline(p)}</li>" for p in col.points)
            cols.append(f"<div><h3>{_format_inline(col.title)}</h3><ul>{pts}</ul></div>")
        return f'<div class="los-compare">{"".join(cols)}</div>'

    if b.type == "code":
        lang = _esc(b.language or "text")
        cap = f" · {_esc(b.caption)}" if b.caption else ""
        return (
            '<div class="los-code-block">'
            f'<div class="los-code-header"><span>{lang}{cap}</span>'
            '<button type="button" class="los-code-copy" data-los-copy>Copy</button></div>'
            f"<pre><code>{_esc(b.code.rstrip())}</code></pre>"
            "</div>"
        )

    if b.type == "math":
        cap = f'<p class="los-math-caption">{_format_inline(b.caption)}</p>' if b.caption else ""
        return f'<div class="los-math" role="math" aria-label="{_esc(b.expression)}">{_esc(b.expression)}{cap}</div>'

    if b.type == "quiz":
        attrs = [f'data-los="quiz"', f'data-question="{_esc(b.question_id)}"', f'data-type="{_esc(b.input_type)}"']
        if b.hints:
            attrs.append(f'data-hints="{b.hints}"')
        if b.objective_id:
            attrs.append(f'data-objective="{_esc(b.objective_id)}"')
        if b.assessment_id:
            attrs.append(f'data-assessment="{_esc(b.assessment_id)}"')
        if b.input_type == "short_answer":
            input_html = (
                f'<label class="visually-hidden" for="in-{_esc(b.question_id)}">Your answer</label>'
                f'<input id="in-{_esc(b.question_id)}" type="text" name="answer" autocomplete="off">'
            )
        else:
            options = (
                [ChoiceOption(id="true", text="True"), ChoiceOption(id="false", text="False")]
                if b.input_type == "true_false"
                else b.choices
            )
            itype = "checkbox" if b.input_type == "multiple_select" else "radio"
            labels = "".join(
                f'<label><input type="{itype}" name="answer" value="{_esc(c.id)}"> {_format_inline(c.text)}</label>'
                for c in options
            )
            legend = "Select all that apply" if b.input_type == "multiple_select" else "Choose one"
            input_html = f'<fieldset class="los-choices"><legend class="visually-hidden">{legend}</legend>{labels}</fieldset>'
        hint_btn = '<button type="button" data-los-hint>Hint</button>' if b.hints else ""
        hint_list = '<ol class="los-hints" data-los-hints></ol>' if b.hints else ""
        return (
            f'<form class="los-activity" {" ".join(attrs)}>'
            f'<span class="los-activity-kind">{_esc(b.kind_label)}</span>'
            f'<span class="los-activity-title">{_format_inline(b.prompt)}</span>'
            f"{input_html}"
            f'<div class="los-row">{_render_confidence(b.confidence)}'
            f'<button type="submit">{_esc(b.submit_label)}</button>{hint_btn}</div>'
            f"{hint_list}<div class=\"los-feedback\" data-los-feedback></div>"
            "</form>"
        )

    if b.type == "prediction":
        attrs = ['data-los="prediction"', f'data-question="{_esc(b.question_id)}"']
        if b.objective_id:
            attrs.append(f'data-objective="{_esc(b.objective_id)}"')
        labels = "".join(
            f'<label><input type="radio" name="answer" value="{_esc(c.id)}"> {_format_inline(c.text)}</label>'
            for c in b.choices
        )
        return (
            f'<form class="los-activity" {" ".join(attrs)}>'
            f'<span class="los-activity-kind">{_esc(b.kind_label)}</span>'
            f'<span class="los-activity-title">{_format_inline(b.prompt)}</span>'
            f'<fieldset class="los-choices"><legend class="visually-hidden">Your prediction</legend>{labels}</fieldset>'
            f'<div class="los-row">{_render_confidence(b.confidence)}'
            f'<button type="submit">{_esc(b.submit_label)}</button></div>'
            '<div class="los-feedback" data-los-feedback></div>'
            "</form>"
        )

    if b.type in ("feynman", "explain", "practice"):
        kind = b.type
        fid = f"{kind}-{_esc(b.question_id or b.concept_id or 'item')}"
        attrs = [f'data-los="{kind}"']
        if b.question_id:
            attrs.append(f'data-question="{_esc(b.question_id)}"')
        if getattr(b, "concept_id", None):
            attrs.append(f'data-concept="{_esc(b.concept_id)}"')
        if b.objective_id:
            attrs.append(f'data-objective="{_esc(b.objective_id)}"')
        criteria_html = ""
        if b.type == "practice" and b.criteria:
            lis = "".join(f"<li>{_format_inline(c)}</li>" for c in b.criteria)
            criteria_html = f'<ul class="los-muted">{lis}</ul>'
        return (
            f'<form class="los-activity" {" ".join(attrs)}>'
            f'<span class="los-activity-kind">{_esc(b.kind_label)}</span>'
            f'<label class="los-activity-title" for="{fid}">{_format_inline(b.prompt)}</label>'
            f"{criteria_html}"
            f'<textarea id="{fid}" name="response" placeholder="{_esc(b.placeholder)}"></textarea>'
            f'<div class="los-row">{_render_confidence(b.confidence)}'
            f'<button type="submit">{_esc(b.submit_label)}</button></div>'
            '<div class="los-feedback" data-los-feedback></div>'
            "</form>"
        )

    if b.type == "reflection":
        attrs = ['data-los="reflection"', f'data-prompt="{_esc(b.prompt)}"']
        if b.concept_id:
            attrs.append(f'data-concept="{_esc(b.concept_id)}"')
        fid = f"reflect-{_slug(b.prompt[:24])}"
        return (
            f'<form class="los-activity" {" ".join(attrs)}>'
            f'<span class="los-activity-kind">Reflection</span>'
            f'<label class="los-activity-title" for="{fid}">{_format_inline(b.prompt)}</label>'
            f'<textarea id="{fid}" name="response"></textarea>'
            f'<div class="los-row">{_render_confidence(b.confidence)}'
            f'<button type="submit">{_esc(b.submit_label)}</button></div>'
            '<div class="los-feedback" data-los-feedback></div>'
            "</form>"
        )

    if b.type == "visualization":
        if b.script:
            scripts.append(b.script)
        controls = f'<div class="los-sim-controls">{b.controls_html}</div>' if b.controls_html else ""
        stage = b.svg if b.svg else b.html
        cap = f"<figcaption>{_format_inline(b.caption)}</figcaption>" if b.caption else ""
        readout = (
            f'<p class="los-sim-readout" id="{_esc(b.readout_id)}" role="status" aria-live="polite"></p>'
            if b.readout_id
            else ""
        )
        return (
            '<div class="los-lab">'
            '<div class="los-lab-header">'
            f'<p class="los-lab-title">{_format_inline(b.title)}</p>'
            "</div>"
            f'<p class="visually-hidden">{_esc(b.description)}</p>'
            f"{controls}"
            f'<figure class="los-figure los-diagram">{stage}{cap}</figure>'
            f"{readout}"
            "</div>"
        )

    if b.type == "reveal_after":
        inner = "\n".join(_render_block(child, scripts) for child in b.blocks)
        return f'<div data-los-reveal-after="{_esc(b.question_id)}" hidden>\n{inner}\n</div>'

    return ""


def render_lesson_html(doc: LessonDocument) -> str:
    """Compile a validated LessonDocument into self-contained HTML linked to /sdk/lesson.css & learning-sdk.js."""
    scripts: list[str] = []
    parts: list[str] = []

    eyebrow = f'<p class="los-eyebrow">{_format_inline(doc.eyebrow)}</p>' if doc.eyebrow else ""
    lede = f'<p class="los-lede">{_format_inline(doc.lede)}</p>' if doc.lede else ""
    meta_bits: list[str] = []
    if doc.estimated_minutes:
        meta_bits.append(f"<span>About {doc.estimated_minutes} min</span>")
    if doc.prerequisites:
        meta_bits.append(f"<span>Prerequisites: {_format_inline(', '.join(doc.prerequisites))}</span>")
    meta_row = f'<div class="los-meta-row">{"".join(meta_bits)}</div>' if meta_bits else ""
    parts.append(f"<header>\n  {eyebrow}\n  <h1>{_format_inline(doc.title)}</h1>\n  {lede}\n  {meta_row}\n</header>")

    if doc.objectives:
        objs = "\n    ".join(
            f'<li><span class="los-bloom">{_esc(o.bloom)}</span><span>{_format_inline(o.description)}</span></li>'
            for o in doc.objectives
        )
        parts.append(
            '<section aria-labelledby="goals">\n'
            '  <h2 id="goals">By the end you can</h2>\n'
            f'  <ul class="los-objectives">\n    {objs}\n  </ul>\n'
            "</section>"
        )

    for sec in doc.sections:
        sid = _esc(sec.id or _slug(sec.title))
        body = "\n  ".join(_render_block(b, scripts) for b in sec.blocks)
        parts.append(
            f'<section aria-labelledby="{sid}">\n'
            f'  <h2 id="{sid}">{_format_inline(sec.title)}</h2>\n'
            f"  {body}\n"
            "</section>"
        )

    if doc.summary:
        items = "\n    ".join(f"<li>{_format_inline(s)}</li>" for s in doc.summary)
        parts.append(f'<section class="los-summary" aria-labelledby="summary">\n  <h2 id="summary">Summary</h2>\n  <ul>\n    {items}\n  </ul>\n</section>')

    if doc.reflection or doc.complete_button:
        reflect_body = _render_block(doc.reflection, scripts) if doc.reflection else ""
        complete_html = (
            f'\n  <p class="los-row"><button type="button" data-los-complete class="los-button-primary">{_esc(doc.complete_label)}</button></p>'
            '\n  <p class="los-muted">Finishing records that you studied the lesson. It does not count as showing mastery: the final check does.</p>'
            if doc.complete_button
            else ""
        )
        parts.append(f'<section aria-labelledby="reflect">\n  <h2 id="reflect">Reflect</h2>\n  {reflect_body}{complete_html}\n</section>')

    if doc.sources or doc.limitations:
        src_items = "\n    ".join(
            "<li>"
            + (f'<a href="{_esc(s.url)}" rel="noreferrer">{_esc(s.title)}</a>' if s.url else _esc(s.title))
            + (f" — {_format_inline(s.note)}" if s.note else "")
            + "</li>"
            for s in doc.sources
        )
        src_list = f"\n  <ol>\n    {src_items}\n  </ol>" if doc.sources else ""
        lim_html = f"\n  <p>{_format_inline(doc.limitations)}</p>" if doc.limitations else ""
        parts.append(f'<footer class="los-sources">\n  <h2>Sources and limitations</h2>{src_list}{lim_html}\n</footer>')

    script_tags = "\n".join(f"<script>\n{s.strip()}\n</script>" for s in scripts)
    main_html = "\n\n".join(parts)
    return (
        "<!DOCTYPE html>\n"
        f'<html lang="{_esc(doc.lang)}">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_esc(doc.title)}</title>\n"
        '<link rel="stylesheet" href="/sdk/lesson.css">\n'
        '<script src="/sdk/learning-sdk.js" defer></script>\n'
        "</head>\n"
        "<body>\n"
        f'<main class="los-lesson" data-archetype="{_esc(doc.archetype)}" data-lesson-id="{_esc(doc.lesson_id)}">\n\n'
        f"{main_html}\n\n"
        "</main>\n"
        f"{script_tags}\n"
        "</body>\n"
        "</html>\n"
    )


def _walk_blocks(blocks: list[ContentBlock]):
    for b in blocks:
        yield b
        if b.type == "reveal_after":
            yield from _walk_blocks(b.blocks)


def validate_lesson_document(
    path: Path, assessment_item_ids: set[str] | None = None
) -> tuple[LessonDocument | None, list[str]]:
    """Parse and validate a semantic lesson file (lesson.yaml or lesson.json)."""
    errors: list[str] = []
    rel = path.name
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw) if path.suffix == ".json" else yaml.safe_load(raw)
    except Exception as exc:
        return None, [f"{rel}: cannot parse ({exc.__class__.__name__}: {exc})"]

    try:
        doc = LessonDocument.model_validate(data)
    except ValidationError as exc:
        for err in exc.errors():
            loc = ".".join(str(p) for p in err["loc"])
            errors.append(f"{rel}: {loc}: {err['msg']}")
        return None, errors

    all_blocks = [b for s in doc.sections for b in _walk_blocks(s.blocks)]
    question_ids = {
        b.question_id
        for b in all_blocks
        if b.type != "reveal_after" and getattr(b, "question_id", None)
    }
    for b in all_blocks:
        if b.type == "reveal_after" and b.question_id not in question_ids:
            errors.append(f"{rel}: reveal_after references unknown question_id '{b.question_id}' in this lesson")
        elif assessment_item_ids is not None and getattr(b, "question_id", None):
            qid = getattr(b, "question_id")
            if qid not in assessment_item_ids:
                errors.append(f"{rel}: question_id '{qid}' is not defined in assessment.json")

    return (None if errors else doc), errors


def render_file(source: Path, out_path: Path | None = None, check: bool = False) -> dict:
    """Validate and render a semantic lesson file to HTML (or check that the existing HTML matches)."""
    assessment_ids: set[str] | None = None
    assessment_file = source.parent / "assessment.json"
    if assessment_file.is_file():
        try:
            adata = json.loads(assessment_file.read_text(encoding="utf-8"))
            assessment_ids = {i["id"] for a in adata.get("assessments", []) for i in a.get("items", []) if "id" in i}
        except Exception:
            assessment_ids = None

    doc, errors = validate_lesson_document(source, assessment_ids)
    if errors or doc is None:
        raise ValueError("; ".join(errors))

    target = out_path or (source.parent / "lesson.html")
    rendered = render_lesson_html(doc)
    if check:
        existing = target.read_text(encoding="utf-8") if target.is_file() else ""
        in_sync = existing == rendered
        if not in_sync:
            raise ValueError(f"{target} is out of date with {source}; run `los render {source}`")
        return {"source": str(source), "output": str(target), "in_sync": True}

    target.write_text(rendered, encoding="utf-8")
    return {"source": str(source), "output": str(target), "bytes": len(rendered.encode("utf-8"))}
