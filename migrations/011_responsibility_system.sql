-- Responsibility system: consolidated migration (replaces 011–016)

-- Core responsibility table (final schema)
CREATE TABLE responsibility (
    id                SERIAL PRIMARY KEY,
    title             VARCHAR(255) NOT NULL,
    description       TEXT,
    priority          VARCHAR(20)  DEFAULT 'Medium',
    task_type         VARCHAR(20)  DEFAULT 'One-Time',
    visibility        VARCHAR(20)  DEFAULT 'Private',
    due_date          DATE,
    due_time          TIME,
    created_by        INTEGER      NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
    status            VARCHAR(20)  DEFAULT 'Pending',
    completed_late    BOOLEAN      DEFAULT FALSE,
    completion_date   TIMESTAMP,
    recurrence_type   VARCHAR(20),
    recurrence_day    INTEGER,
    reminder_sent     BOOLEAN      DEFAULT FALSE,
    is_active         BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at        TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    updated_at        TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

-- Per-user assignment + individual status tracking
CREATE TABLE responsibility_assignees (
    id                  SERIAL PRIMARY KEY,
    responsibility_id   INTEGER NOT NULL REFERENCES responsibility(id) ON DELETE CASCADE,
    user_id             INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
    status              VARCHAR(20) DEFAULT 'Pending'
);

-- Comments thread per responsibility
CREATE TABLE responsibility_comments (
    id                  SERIAL PRIMARY KEY,
    responsibility_id   INTEGER NOT NULL REFERENCES responsibility(id) ON DELETE CASCADE,
    user_id             INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
    comment             TEXT    NOT NULL,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Audit trail for status changes and actions
CREATE TABLE responsibility_activity_log (
    id                  SERIAL PRIMARY KEY,
    responsibility_id   INTEGER     NOT NULL REFERENCES responsibility(id) ON DELETE CASCADE,
    user_id             INTEGER     NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
    action              VARCHAR(50) NOT NULL,
    from_status         TEXT,
    to_status           TEXT,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Per-user pinned responsibilities
CREATE TABLE pinned_responsibilities (
    id                  SERIAL PRIMARY KEY,
    user_id             INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
    responsibility_id   INTEGER NOT NULL REFERENCES responsibility(id) ON DELETE CASCADE,
    pinned_at           TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, responsibility_id)
);

-- In-app notifications (used by responsibility reminders and other modules)
CREATE TABLE notifications (
    id           SERIAL PRIMARY KEY,
    user_id      INTEGER  NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
    message      TEXT     NOT NULL,
    reference_id INTEGER,
    type         VARCHAR(50),
    is_read      BOOLEAN  DEFAULT FALSE,
    created_at   TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Indexes
CREATE INDEX idx_activity_resp         ON responsibility_activity_log(responsibility_id);
CREATE INDEX idx_pinned_user           ON pinned_responsibilities(user_id);
CREATE INDEX idx_notifications_user_id ON notifications(user_id);
CREATE INDEX idx_notifications_is_read ON notifications(is_read);
