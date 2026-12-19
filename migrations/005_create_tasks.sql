-- Tasks and assignees (PostgreSQL)
-- task_type: GENERAL (org-wide), REGULAR (all project members), SPECIFIC (explicit assignees).
-- GENERAL tasks have NULL project_id. REGULAR/SPECIFIC tasks must have a project.
-- po_id is only set when is_billable = TRUE.

CREATE TABLE task (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(150) NOT NULL,
    description TEXT,
    start_date  DATE,
    end_date    DATE,
    status      VARCHAR(20) NOT NULL DEFAULT 'not_started',
    priority    VARCHAR(20) NOT NULL DEFAULT 'medium',
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    project_id  INTEGER REFERENCES project (id),
    is_billable BOOLEAN NOT NULL DEFAULT FALSE,
    task_type   VARCHAR(20) NOT NULL DEFAULT 'SPECIFIC',
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    po_id       INTEGER REFERENCES purchase_order (id),
    CONSTRAINT task_type_check CHECK (task_type IN ('GENERAL', 'REGULAR', 'SPECIFIC')),
    CONSTRAINT task_project_logic CHECK (
        (task_type = 'GENERAL' AND project_id IS NULL)
        OR (task_type IN ('REGULAR', 'SPECIFIC') AND project_id IS NOT NULL)
    )
);

-- Explicit assignees (used only for SPECIFIC tasks)
CREATE TABLE task_assignees (
    task_id INTEGER NOT NULL REFERENCES task (id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES "user" (id) ON DELETE CASCADE,
    PRIMARY KEY (task_id, user_id)
);

CREATE INDEX idx_task_type       ON task (task_type);
CREATE INDEX idx_task_project_id ON task (project_id) WHERE project_id IS NOT NULL;
CREATE INDEX idx_task_po_id      ON task (po_id)      WHERE po_id IS NOT NULL;
CREATE INDEX idx_task_active     ON task (is_active)  WHERE is_active = TRUE;
