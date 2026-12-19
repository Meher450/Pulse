-- Tickets module: Freshdesk sync + round robin assignment (Phase 1)
-- Mirrors the responsibility/PO system style. Not auto-applied by the app
-- (RUN_MIGRATIONS is hardcoded False in app_init.py) -- apply manually.

-- Freshdesk tickets (synced copy)
CREATE TABLE freshdesk_tickets (
    id                  SERIAL PRIMARY KEY,
    freshdesk_ticket_id INTEGER NOT NULL UNIQUE,
    subject             VARCHAR(500) NOT NULL,
    status              VARCHAR(30)  NOT NULL,
    priority            VARCHAR(20)  NOT NULL,
    freshdesk_group_id  INTEGER,
    project_id          INTEGER REFERENCES project(id),
    freshdesk_assignee  VARCHAR(150),
    assigned_user_id    INTEGER REFERENCES "user"(id),
    -- Freshdesk's own timestamps -- distinct from created_at/updated_at below,
    -- which track this row's local lifecycle, not the ticket's lifecycle in Freshdesk.
    fd_created_at       TIMESTAMP NOT NULL,
    fd_updated_at       TIMESTAMP NOT NULL,
    synced_at           TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE INDEX idx_fd_tickets_project  ON freshdesk_tickets(project_id);
CREATE INDEX idx_fd_tickets_status   ON freshdesk_tickets(status);
CREATE INDEX idx_fd_tickets_assignee ON freshdesk_tickets(assigned_user_id);

-- Per-project ordered pool of support developers
CREATE TABLE project_support_developers (
    id          SERIAL PRIMARY KEY,
    project_id  INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
    sort_order  INTEGER NOT NULL,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (project_id, user_id)
);

CREATE INDEX idx_psd_project ON project_support_developers(project_id);

-- Leave is read from the existing Time Entries module (a logged entry against
-- the "Leave" task for a given date), not a separate table -- no schema needed.

-- Co-developers a ticket's assigned developer pulls in for help. Visibility-only:
-- no round robin impact, restricted to other support devs on the same project.
CREATE TABLE ticket_co_developers (
    id               SERIAL PRIMARY KEY,
    ticket_id        INTEGER NOT NULL REFERENCES freshdesk_tickets(id) ON DELETE CASCADE,
    user_id          INTEGER NOT NULL REFERENCES "user"(id),
    added_by_user_id INTEGER NOT NULL REFERENCES "user"(id),
    created_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_active        BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (ticket_id, user_id)
);

CREATE INDEX idx_tcd_ticket ON ticket_co_developers(ticket_id);
CREATE INDEX idx_tcd_user   ON ticket_co_developers(user_id);

-- Assignment audit trail
CREATE TABLE ticket_assignment_history (
    id          SERIAL PRIMARY KEY,
    ticket_id   INTEGER NOT NULL REFERENCES freshdesk_tickets(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES "user"(id),
    assigned_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE INDEX idx_tah_ticket ON ticket_assignment_history(ticket_id);

-- Status change audit trail (basis for future SLA tracking)
CREATE TABLE ticket_status_history (
    id          SERIAL PRIMARY KEY,
    ticket_id   INTEGER NOT NULL REFERENCES freshdesk_tickets(id) ON DELETE CASCADE,
    old_status  VARCHAR(30),
    new_status  VARCHAR(30) NOT NULL,
    changed_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_active   BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE INDEX idx_tsh_ticket ON ticket_status_history(ticket_id);

-- Round robin pointer per project (one row per project)
CREATE TABLE round_robin_tracker (
    project_id   INTEGER PRIMARY KEY REFERENCES project(id) ON DELETE CASCADE,
    last_user_id INTEGER REFERENCES "user"(id),
    created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_active    BOOLEAN NOT NULL DEFAULT TRUE
);

-- Freshdesk agent id, needed to push assignee updates back to Freshdesk via responder_id
ALTER TABLE "user" ADD COLUMN freshdesk_agent_id INTEGER;

-- Freshdesk group->project mapping, one group per project (Phase 1)
ALTER TABLE project ADD COLUMN freshdesk_group_id INTEGER;
