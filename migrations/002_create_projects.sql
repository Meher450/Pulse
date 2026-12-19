-- Projects and membership tables (PostgreSQL)

CREATE TABLE project (
    id                   SERIAL PRIMARY KEY,
    name                 VARCHAR(150) NOT NULL,
    description          TEXT,
    created_at           TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status               VARCHAR(20) NOT NULL DEFAULT 'planning',
    is_active            BOOLEAN NOT NULL DEFAULT TRUE,
    default_hourly_rate  NUMERIC(10,2)
);

-- Managers assigned to a project (many-to-many)
CREATE TABLE project_managers (
    project_id INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES "user" (id) ON DELETE CASCADE,
    PRIMARY KEY (project_id, user_id)
);

-- Members of a project (many-to-many; controls PROJECT-task visibility)
CREATE TABLE project_members (
    project_id INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES "user" (id) ON DELETE CASCADE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (project_id, user_id)
);

CREATE INDEX idx_project_is_active        ON project (is_active);
CREATE INDEX idx_project_members_project  ON project_members (project_id);
CREATE INDEX idx_project_members_user     ON project_members (user_id);
