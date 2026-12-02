-- Learning requirements specification: one row per version, never rewritten (history of decisions).
CREATE TABLE learning_requirements (
    version INTEGER PRIMARY KEY,
    spec_json TEXT NOT NULL,
    change_reason TEXT NOT NULL DEFAULT '',
    origin TEXT NOT NULL DEFAULT 'agent',
    created_at TEXT NOT NULL
);

CREATE TRIGGER learning_requirements_append_only BEFORE UPDATE ON learning_requirements
BEGIN SELECT RAISE(ABORT, 'learning requirements are versioned; save a new version instead'); END;
