CREATE TABLE IF NOT EXISTS project (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    path        TEXT UNIQUE NOT NULL,
    name        TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    debt_summary TEXT,
    identity_sha256 TEXT,
    identity_file_count INTEGER,
    identity_byte_count INTEGER
);

CREATE TABLE IF NOT EXISTS concept (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL,
    name        TEXT NOT NULL,
    file_path   TEXT,
    line        INTEGER,
    kind        TEXT,
    status      TEXT DEFAULT 'pending',
    first_seen  TEXT NOT NULL,
    UNIQUE(project_id, name, file_path, line),
    FOREIGN KEY (project_id) REFERENCES project(id)
);

CREATE TABLE IF NOT EXISTS session (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL,
    file_path   TEXT,
    line        INTEGER,
    started_at  TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES project(id)
);

CREATE TABLE IF NOT EXISTS message (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  INTEGER NOT NULL,
    role        TEXT NOT NULL,
    content     TEXT NOT NULL,
    ts          TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES session(id)
);

CREATE TABLE IF NOT EXISTS agent_history (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL,
    source          TEXT NOT NULL,
    session_uuid    TEXT,
    ts              TEXT,
    role            TEXT,
    content         TEXT NOT NULL,
    mentioned_files TEXT,
    FOREIGN KEY (project_id) REFERENCES project(id)
);

CREATE TABLE IF NOT EXISTS daily_summary (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER,
    date            TEXT NOT NULL,
    summary         TEXT NOT NULL,
    sessions_count  INTEGER DEFAULT 0,
    messages_count  INTEGER DEFAULT 0,
    concepts_learned INTEGER DEFAULT 0,
    created_at      TEXT NOT NULL,
    UNIQUE(project_id, date)
);

CREATE TABLE IF NOT EXISTS exercise_attempt (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      INTEGER,
    project_id      INTEGER,
    lesson_id       TEXT,
    code            TEXT NOT NULL,
    stdout          TEXT,
    stderr          TEXT,
    exit_code       INTEGER,
    elapsed_ms      INTEGER,
    ts              TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS practice_draft (
    project_id      INTEGER NOT NULL,
    language        TEXT NOT NULL,
    code            TEXT NOT NULL DEFAULT '',
    updated_at      TEXT NOT NULL,
    PRIMARY KEY (project_id, language),
    FOREIGN KEY (project_id) REFERENCES project(id)
);

CREATE TABLE IF NOT EXISTS user_knowledge (
    concept_name    TEXT PRIMARY KEY,
    mastery         TEXT NOT NULL DEFAULT 'learning',  -- pending / learning / mastered
    category        TEXT,                              -- Python基础/标准库/第三方/项目特有, MVP 留 NULL
    first_seen      TEXT NOT NULL,
    last_updated    TEXT NOT NULL,
    source_projects TEXT NOT NULL DEFAULT '[]',        -- JSON list of project_ids
    sessions_count  INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_concept_project ON concept(project_id);
CREATE INDEX IF NOT EXISTS idx_message_session ON message(session_id);
CREATE INDEX IF NOT EXISTS idx_agent_history_project ON agent_history(project_id);
CREATE INDEX IF NOT EXISTS idx_daily_summary_date ON daily_summary(date);
CREATE INDEX IF NOT EXISTS idx_message_ts ON message(ts);
CREATE INDEX IF NOT EXISTS idx_user_knowledge_mastery ON user_knowledge(mastery);

CREATE TABLE IF NOT EXISTS learning_event (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type      TEXT NOT NULL,
    evidence_key    TEXT UNIQUE NOT NULL,
    project_id      INTEGER,
    lesson_id       TEXT,
    grade           TEXT,
    xp              INTEGER NOT NULL DEFAULT 0,
    meaningful      INTEGER NOT NULL DEFAULT 0,
    occurred_at     TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES project(id)
);

CREATE TABLE IF NOT EXISTS learning_progress (
    id                  INTEGER PRIMARY KEY CHECK (id = 1),
    total_xp            INTEGER NOT NULL DEFAULT 0,
    current_streak      INTEGER NOT NULL DEFAULT 0,
    longest_streak      INTEGER NOT NULL DEFAULT 0,
    last_learning_date  TEXT,
    updated_at          TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_learning_event_occurred_at
ON learning_event(occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_learning_event_lesson
ON learning_event(project_id, lesson_id, occurred_at DESC);

CREATE TABLE IF NOT EXISTS mastery_evidence (
    evidence_key    TEXT PRIMARY KEY,
    project_id      INTEGER NOT NULL,
    lesson_id       TEXT NOT NULL,
    concept_name    TEXT NOT NULL,
    outcome         TEXT NOT NULL,
    previous_level  INTEGER NOT NULL,
    new_level       INTEGER NOT NULL,
    occurred_at     TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES project(id)
);

CREATE INDEX IF NOT EXISTS idx_mastery_evidence_lesson
ON mastery_evidence(project_id, lesson_id, occurred_at DESC);

CREATE TABLE IF NOT EXISTS concept_review_schedule (
    project_id          INTEGER NOT NULL,
    concept_name        TEXT NOT NULL,
    mastery_level       INTEGER NOT NULL DEFAULT 0,
    last_practiced_at   TEXT NOT NULL,
    next_review_due_at  TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    PRIMARY KEY (project_id, concept_name),
    FOREIGN KEY (project_id) REFERENCES project(id)
);

CREATE INDEX IF NOT EXISTS idx_concept_review_schedule_due
ON concept_review_schedule(project_id, next_review_due_at);

CREATE TABLE IF NOT EXISTS learning_node_state (
    project_id          INTEGER NOT NULL,
    lesson_id           TEXT NOT NULL,
    part                INTEGER NOT NULL DEFAULT 1,
    state               TEXT NOT NULL DEFAULT 'available',
    support_level       INTEGER NOT NULL DEFAULT 0,
    checkpoint_index    INTEGER NOT NULL DEFAULT 0,
    micro_goal          TEXT NOT NULL DEFAULT '',
    review_due_at       TEXT,
    updated_at          TEXT NOT NULL,
    PRIMARY KEY (project_id, lesson_id),
    FOREIGN KEY (project_id) REFERENCES project(id)
);

CREATE INDEX IF NOT EXISTS idx_learning_node_state_route
ON learning_node_state(project_id, part, state, lesson_id);

CREATE TABLE IF NOT EXISTS learning_quest_run (
    project_id          INTEGER NOT NULL,
    lesson_id           TEXT NOT NULL,
    beat                TEXT NOT NULL DEFAULT 'story_intro',
    checkpoint_index    INTEGER NOT NULL DEFAULT 0,
    correct_chain       INTEGER NOT NULL DEFAULT 0,
    best_chain          INTEGER NOT NULL DEFAULT 0,
    mistakes            INTEGER NOT NULL DEFAULT 0,
    updated_at          TEXT NOT NULL,
    PRIMARY KEY (project_id, lesson_id),
    FOREIGN KEY (project_id) REFERENCES project(id)
);

CREATE INDEX IF NOT EXISTS idx_learning_quest_run_updated
ON learning_quest_run(project_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS grade_result_receipt (
    project_id          INTEGER NOT NULL,
    lesson_key          TEXT NOT NULL,
    exercise_sha256     TEXT NOT NULL,
    answer_sha256       TEXT NOT NULL,
    grade               TEXT NOT NULL CHECK (grade IN ('correct', 'partial', 'wrong')),
    feedback            TEXT NOT NULL,
    model_route         TEXT NOT NULL DEFAULT '',
    created_at          TEXT NOT NULL,
    PRIMARY KEY (project_id, lesson_key),
    FOREIGN KEY (project_id) REFERENCES project(id)
);
