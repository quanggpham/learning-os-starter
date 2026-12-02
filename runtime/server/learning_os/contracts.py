"""Versioned data contracts (schema_version 1) for learning content and learning events."""
from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, field_validator, model_validator

SCHEMA_VERSION = 1

Id = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]{0,79}$")]
EventId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{8,80}$")]
Bloom = Literal["remember", "understand", "apply", "analyze", "evaluate", "create"]
BLOOM_ORDER = ["remember", "understand", "apply", "analyze", "evaluate", "create"]
KnowledgeType = Literal["factual", "conceptual", "procedural", "metacognitive"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- curriculum

class Goal(Strict):
    id: Id
    description: str
    target_bloom: Bloom | None = None


class Relationship(Strict):
    target: Id
    type: Literal["related", "part_of", "contrasts_with", "example_of", "applies_to"] = "related"


class Concept(Strict):
    id: Id
    title: str
    module: Id | None = None
    definition: str = ""
    description: str = ""
    prerequisites: list[Id] = []
    related: list[Relationship] = []


class Module(Strict):
    id: Id
    title: str
    description: str = ""
    lessons: list[Id] = []


class Curriculum(Strict):
    schema_version: Literal[1]
    id: Id
    title: str
    domain: str
    description: str = ""
    goals: list[Goal] = []
    modules: list[Module] = []
    concepts: list[Concept] = []


# ---------------------------------------------------------------- lesson manifest

ArtifactType = Literal[
    "interactive_lesson", "notes", "practice", "assessment", "flashcards", "diagram", "animation",
    "visualization", "simulation", "knowledge_map", "timeline", "map", "playground", "audio", "image",
]
# Artifact types the browser may load directly (inside the sandbox). Everything else is served
# through the API in a filtered form, or never (assessment keys, flashcard answers, solutions).
BROWSER_ARTIFACTS = {
    "interactive_lesson", "diagram", "animation", "visualization", "simulation", "knowledge_map",
    "timeline", "map", "playground", "audio", "image",
}


class Objective(Strict):
    id: Id
    concept_id: Id
    bloom: Bloom
    knowledge_type: KnowledgeType | None = None
    description: str


class Artifact(Strict):
    type: ArtifactType
    path: str
    title: str | None = None
    description: str | None = None  # text alternative for visual artifacts

    @field_validator("path")
    @classmethod
    def safe_relative(cls, value: str) -> str:
        parts = value.replace("\\", "/").split("/")
        if value.startswith(("/", "\\")) or ":" in value or ".." in parts or not value.strip():
            raise ValueError("artifact path must be relative to the lesson folder and stay inside it")
        return value.replace("\\", "/")


class Source(Strict):
    url: str | None = None
    title: str | None = None
    type: Literal[
        "official_documentation", "primary_source", "peer_reviewed", "textbook", "standard",
        "reference_work", "secondary_source", "community", "other",
    ] = "other"
    accessed: str | None = None
    note: str | None = None

    @model_validator(mode="after")
    def has_identity(self):
        if not (self.url or self.title):
            raise ValueError("a source needs a url or a title")
        if self.url and not self.url.startswith(("https://", "http://")):
            raise ValueError("source url must be http(s)")
        return self


class LessonManifest(Strict):
    schema_version: Literal[1]
    id: Id
    title: str
    version: int = Field(ge=1)
    description: str = ""
    module: Id | None = None
    prerequisites: list[Id] = []
    objectives: list[Objective] = Field(min_length=1)
    estimated_minutes: int | None = Field(default=None, ge=1)
    artifacts: list[Artifact] = []
    sources: list[Source] = []
    limitations: str = ""


# ---------------------------------------------------------------- assessments

ItemType = Literal[
    "multiple_choice", "true_false", "multiple_select", "short_answer", "open_explanation", "feynman",
    "scenario", "practical", "comparative_analysis", "critique", "design", "teach_back", "oral", "prediction",
]
DETERMINISTIC_TYPES = {"multiple_choice", "true_false", "multiple_select"}
RECOGNITION_TYPES = {"multiple_choice", "true_false", "multiple_select", "prediction"}


class Choice(Strict):
    id: Id
    text: str


class Item(Strict):
    id: Id
    type: ItemType
    objective_id: Id
    prompt: str
    choices: list[Choice] = []
    answer: Any = None  # choice id | [choice ids] | bool | [accepted strings] (short_answer)
    explanation: str = ""  # shown after answering (formative) or after submission (summative)
    hints: list[str] = Field(default=[], max_length=4)  # levels 1-4; level 5 = explanation
    rubric_id: Id | None = None
    choice_feedback: dict[str, str] = {}
    transfer: bool = False  # a new context, not seen in the lesson

    @model_validator(mode="after")
    def check_shape(self):
        ids = [c.id for c in self.choices]
        if len(ids) != len(set(ids)):
            raise ValueError(f"item {self.id}: duplicate choice ids")
        if self.type in ("multiple_choice", "prediction") and self.choices:
            if self.answer is not None and self.answer not in ids:
                raise ValueError(f"item {self.id}: answer must be one of the choice ids")
        if self.type == "multiple_choice" and (not self.choices or self.answer is None):
            raise ValueError(f"item {self.id}: multiple_choice needs choices and an answer")
        if self.type == "multiple_select":
            if not isinstance(self.answer, list) or not set(self.answer) <= set(ids) or not self.answer:
                raise ValueError(f"item {self.id}: multiple_select answer must be a non-empty list of choice ids")
        if self.type == "true_false" and not isinstance(self.answer, bool):
            raise ValueError(f"item {self.id}: true_false answer must be true or false")
        if self.type == "short_answer" and self.answer is not None:
            if not (isinstance(self.answer, list) and all(isinstance(a, str) for a in self.answer)):
                raise ValueError(f"item {self.id}: short_answer answer must be a list of accepted strings")
        if self.type not in DETERMINISTIC_TYPES | {"short_answer", "prediction"} and not self.rubric_id:
            raise ValueError(f"item {self.id}: open-ended items need a rubric_id")
        return self


class Criterion(Strict):
    id: Id
    description: str


class Rubric(Strict):
    id: Id
    version: int = Field(ge=1)
    objective_id: Id
    expected_evidence: list[str] = Field(min_length=1)
    criteria: list[Criterion] = Field(min_length=1)
    acceptable_alternatives: list[str] = []
    common_misconceptions: list[str] = []
    partial_achievement: str = ""
    independence_requirements: str = ""
    limitations: str = ""


class Assessment(Strict):
    id: Id
    version: int = Field(ge=1)
    title: str
    mode: Literal["diagnostic", "checkpoint", "practice", "summative"]
    description: str = ""
    instructions: str = ""
    success_criteria: list[str] = []
    items: list[Item] = Field(min_length=1)


class AssessmentFile(Strict):
    schema_version: Literal[1]
    assessments: list[Assessment] = Field(min_length=1)
    rubrics: list[Rubric] = []


class Flashcard(Strict):
    id: Id
    concept_id: Id
    objective_id: Id | None = None
    front: str
    back: str


class FlashcardFile(Strict):
    schema_version: Literal[1]
    cards: list[Flashcard] = Field(min_length=1)


# ---------------------------------------------------------------- learning events

EventType = Literal[
    "session_started", "session_paused", "session_resumed", "session_completed",
    "lesson_started", "lesson_completed", "quiz_answered", "hint_requested", "prediction_submitted",
    "simulation_interacted", "simulation_explanation_submitted", "feynman_submitted", "practice_started",
    "practice_submitted", "assessment_submitted", "assessment_evaluated", "reflection_submitted",
    "review_completed",
]
# Events an untrusted lesson frame may emit through the bridge. Session control, assessment
# submission, review scheduling and evaluation are reserved for the trusted portal/agent.
LESSON_EVENT_TYPES = {
    "lesson_started", "lesson_completed", "quiz_answered", "hint_requested", "prediction_submitted",
    "simulation_interacted", "simulation_explanation_submitted", "feynman_submitted", "practice_started",
    "practice_submitted", "reflection_submitted",
}
BROWSER_EVENT_TYPES = (LESSON_EVENT_TYPES | {
    "session_started", "session_paused", "session_resumed", "session_completed",
    "assessment_submitted", "review_completed",
})


class AnswerPayload(Strict):
    answer: Any
    assessment_id: Id | None = None
    attempt_id: str | None = None
    attempt_number: int = Field(default=1, ge=1)
    confidence: int | None = Field(default=None, ge=1, le=5)
    hints_used: int | None = None  # informational only; the server counts hint events itself
    correct: Any = None  # ignored: browsers never decide correctness


class TextPayload(Strict):
    response: str = Field(min_length=1, max_length=20000)
    assessment_id: Id | None = None
    confidence: int | None = Field(default=None, ge=1, le=5)


class HintPayload(Strict):
    hint_level: int = Field(ge=1, le=5)
    assessment_id: Id | None = None
    after_attempt: bool = False
    explicit_request: bool = False


class ReflectionPayload(Strict):
    response: str = Field(min_length=1, max_length=20000)
    prompt: str | None = None
    confidence: int | None = Field(default=None, ge=1, le=5)


class SimulationPayload(Strict):
    action: str = Field(max_length=200)
    state: dict = {}


class ReviewPayload(Strict):
    review_item_id: str
    rating: int = Field(ge=1, le=4)  # FSRS Again/Hard/Good/Easy (self-reported)
    response: str = Field(default="", max_length=20000)


class AssessmentSubmitPayload(Strict):
    attempt_id: str


class EmptyPayload(BaseModel):
    model_config = ConfigDict(extra="allow")  # free-form context (e.g. client info), stored verbatim


PAYLOAD_MODELS: dict[str, type[BaseModel]] = {
    "quiz_answered": AnswerPayload,
    "prediction_submitted": AnswerPayload,
    "practice_submitted": TextPayload,
    "feynman_submitted": TextPayload,
    "simulation_explanation_submitted": TextPayload,
    "hint_requested": HintPayload,
    "reflection_submitted": ReflectionPayload,
    "simulation_interacted": SimulationPayload,
    "review_completed": ReviewPayload,
    "assessment_submitted": AssessmentSubmitPayload,
}


class LearningEvent(Strict):
    schema_version: Literal[1]
    event_id: EventId
    event_type: EventType
    session_id: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    lesson_id: Id | None = None
    lesson_version: int | None = None
    concept_id: Id | None = None
    objective_id: Id | None = None
    question_id: Id | None = None
    occurred_at: str
    payload: dict = {}

    @model_validator(mode="after")
    def check_payload(self):
        model = PAYLOAD_MODELS.get(self.event_type, EmptyPayload)
        try:
            self.payload = model.model_validate(self.payload).model_dump(exclude_none=True)
        except ValidationError as exc:
            detail = "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:5])
            raise ValueError(f"payload invalid for {self.event_type}: {detail}") from None
        if self.event_type in ("quiz_answered", "hint_requested", "practice_submitted") and not self.question_id:
            raise ValueError(f"{self.event_type} requires question_id")
        if self.event_type == "feynman_submitted" and not (self.concept_id or self.question_id):
            raise ValueError("feynman_submitted requires concept_id or question_id")
        return self
