-- Learning OS schema v1. All timestamps are UTC ISO-8601 strings ("...Z").

CREATE TABLE learner (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    display_name TEXT NOT NULL DEFAULT 'Learner',
    language TEXT NOT NULL DEFAULT 'en',
    weekly_minutes INTEGER,
    prior_knowledge TEXT NOT NULL DEFAULT '',
    intended_outcomes TEXT NOT NULL DEFAULT '',
    constraints_text TEXT NOT NULL DEFAULT '',
    preferences_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE learning_goals (
    id TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    target_bloom TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'achieved', 'dropped')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Registered content references (synced from learning/ manifests; files are the source).
CREATE TABLE modules (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL
);

CREATE TABLE concepts (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    module_id TEXT,
    definition TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT ''
);

CREATE TABLE concept_relationships (
    source_id TEXT NOT NULL,
    target_id TEXT NOT NULL,
    type TEXT NOT NULL,
    PRIMARY KEY (source_id, target_id, type)
);

CREATE TABLE lessons (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    module_id TEXT,
    path TEXT NOT NULL,
    current_version INTEGER NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1,
    registered_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE lesson_versions (
    lesson_id TEXT NOT NULL REFERENCES lessons(id),
    version INTEGER NOT NULL,
    content_hash TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    registered_at TEXT NOT NULL,
    PRIMARY KEY (lesson_id, version)
);

CREATE TABLE objectives (
    id TEXT PRIMARY KEY,
    lesson_id TEXT NOT NULL REFERENCES lessons(id),
    concept_id TEXT NOT NULL,
    bloom TEXT NOT NULL CHECK (bloom IN ('remember','understand','apply','analyze','evaluate','create')),
    knowledge_type TEXT,
    description TEXT NOT NULL
);

CREATE TABLE assessments (
    id TEXT PRIMARY KEY,
    lesson_id TEXT NOT NULL REFERENCES lessons(id),
    title TEXT NOT NULL,
    mode TEXT NOT NULL,
    current_version INTEGER NOT NULL
);

CREATE TABLE assessment_versions (
    assessment_id TEXT NOT NULL REFERENCES assessments(id),
    version INTEGER NOT NULL,
    content_hash TEXT NOT NULL,
    definition_json TEXT NOT NULL,
    registered_at TEXT NOT NULL,
    PRIMARY KEY (assessment_id, version)
);

-- Episodic memory.
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('lesson','practice','assessment','review','conversation')),
    lesson_id TEXT,
    lesson_version INTEGER,
    state TEXT NOT NULL CHECK (state IN ('planned','active','paused','awaiting_assessment','assessed','completed','abandoned')),
    origin TEXT NOT NULL DEFAULT 'portal',
    resume_state_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    ended_at TEXT
);
CREATE INDEX idx_sessions_state ON sessions(state, updated_at);
CREATE INDEX idx_sessions_lesson ON sessions(lesson_id);

-- Raw evidence: append-only (UPDATE is blocked by trigger; DELETE only via explicit privacy deletion).
CREATE TABLE events (
    event_id TEXT PRIMARY KEY,
    schema_version INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    session_id TEXT REFERENCES sessions(id),
    lesson_id TEXT,
    lesson_version INTEGER,
    concept_id TEXT,
    objective_id TEXT,
    question_id TEXT,
    occurred_at TEXT NOT NULL,
    received_at TEXT NOT NULL,
    source TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX idx_events_session ON events(session_id, occurred_at);
CREATE INDEX idx_events_type ON events(event_type, received_at);
CREATE TRIGGER events_append_only BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;

CREATE TABLE attempts (
    id TEXT PRIMARY KEY,
    assessment_id TEXT NOT NULL REFERENCES assessments(id),
    assessment_version INTEGER NOT NULL,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    status TEXT NOT NULL CHECK (status IN ('in_progress','submitted')),
    started_at TEXT NOT NULL,
    submitted_at TEXT
);

CREATE TABLE responses (
    id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE REFERENCES events(event_id),
    session_id TEXT REFERENCES sessions(id),
    attempt_id TEXT REFERENCES attempts(id),
    kind TEXT NOT NULL,
    assessment_id TEXT,
    assessment_version INTEGER,
    item_id TEXT,
    objective_id TEXT,
    concept_id TEXT,
    response_json TEXT NOT NULL,
    attempt_number INTEGER NOT NULL DEFAULT 1,
    max_hint_level INTEGER NOT NULL DEFAULT 0,
    confidence INTEGER,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_responses_objective ON responses(objective_id, created_at);
CREATE INDEX idx_responses_session ON responses(session_id);
CREATE TRIGGER responses_append_only BEFORE UPDATE ON responses
BEGIN SELECT RAISE(ABORT, 'responses are append-only'); END;

CREATE TABLE hints (
    event_id TEXT PRIMARY KEY REFERENCES events(event_id),
    session_id TEXT REFERENCES sessions(id),
    assessment_id TEXT,
    item_id TEXT NOT NULL,
    level INTEGER NOT NULL CHECK (level BETWEEN 1 AND 5),
    created_at TEXT NOT NULL
);
CREATE INDEX idx_hints_item ON hints(session_id, item_id);

-- Evaluations: pending -> final once; reevaluation inserts a new row and marks the old one superseded.
CREATE TABLE evaluations (
    id TEXT PRIMARY KEY,
    response_id TEXT NOT NULL REFERENCES responses(id),
    objective_id TEXT,
    status TEXT NOT NULL CHECK (status IN ('pending','final','superseded')),
    outcome TEXT CHECK (outcome IN ('met','partially_met','not_met')),
    score REAL,
    independent INTEGER,
    assistance_level INTEGER NOT NULL DEFAULT 0,
    evidence_format TEXT NOT NULL CHECK (evidence_format IN ('recognition','production')),
    evaluator_type TEXT NOT NULL CHECK (evaluator_type IN ('deterministic','agent','human')),
    evaluator TEXT,
    rubric_id TEXT,
    rubric_version INTEGER,
    evaluation_version INTEGER NOT NULL DEFAULT 1,
    rationale TEXT NOT NULL DEFAULT '',
    limitations TEXT NOT NULL DEFAULT '',
    feedback TEXT NOT NULL DEFAULT '',
    evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    supersedes_id TEXT REFERENCES evaluations(id),
    created_at TEXT NOT NULL,
    finalized_at TEXT
);
CREATE INDEX idx_evaluations_status ON evaluations(status, created_at);
CREATE INDEX idx_evaluations_objective ON evaluations(objective_id, status);

-- Learner model cache, derived from evaluations + review logs (recomputable at any time).
CREATE TABLE objective_mastery (
    objective_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    rationale TEXT NOT NULL,
    evidence_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE TABLE misconceptions (
    id TEXT PRIMARY KEY,
    concept_id TEXT NOT NULL,
    objective_id TEXT,
    description TEXT NOT NULL,
    learner_excerpt TEXT NOT NULL DEFAULT '',
    correction TEXT NOT NULL DEFAULT '',
    remediation TEXT NOT NULL DEFAULT '',
    severity TEXT NOT NULL DEFAULT 'medium' CHECK (severity IN ('low','medium','high')),
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','remediating','resolved')),
    first_observed_at TEXT NOT NULL,
    last_observed_at TEXT NOT NULL,
    resolved_at TEXT,
    resolution_evaluation_id TEXT REFERENCES evaluations(id)
);

CREATE TABLE misconception_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    misconception_id TEXT NOT NULL REFERENCES misconceptions(id),
    kind TEXT NOT NULL CHECK (kind IN ('observed','remediation_assigned','reassessed','resolved','reopened')),
    response_id TEXT REFERENCES responses(id),
    evaluation_id TEXT REFERENCES evaluations(id),
    session_id TEXT,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

-- Prospective memory: review items.
CREATE TABLE review_items (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('recall','reassessment','misconception')),
    scheduler TEXT NOT NULL CHECK (scheduler IN ('fsrs','interval')),
    concept_id TEXT,
    objective_id TEXT,
    lesson_id TEXT,
    misconception_id TEXT REFERENCES misconceptions(id),
    prompt TEXT NOT NULL,
    answer TEXT NOT NULL DEFAULT '',
    source_ref TEXT NOT NULL DEFAULT '',
    fsrs_card_json TEXT,
    interval_step INTEGER NOT NULL DEFAULT 0,
    due_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','retired')),
    created_at TEXT NOT NULL
);
CREATE INDEX idx_review_due ON review_items(status, due_at);

CREATE TABLE review_logs (
    event_id TEXT PRIMARY KEY REFERENCES events(event_id),
    review_item_id TEXT NOT NULL REFERENCES review_items(id),
    session_id TEXT,
    rating INTEGER CHECK (rating BETWEEN 1 AND 4),
    response_text TEXT NOT NULL DEFAULT '',
    response_id TEXT REFERENCES responses(id),
    reviewed_at TEXT NOT NULL,
    due_at_before TEXT NOT NULL,
    due_at_after TEXT NOT NULL
);
CREATE INDEX idx_review_logs_item ON review_logs(review_item_id, reviewed_at);

CREATE TABLE recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    reason TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    target_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Procedural memory: strategies observed to help (written by agents, always with evidence).
CREATE TABLE strategy_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    note TEXT NOT NULL,
    evidence_refs_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
