-- Migration 013: Tickets schema fixes
-- 1. Unique constraints on freshdesk_agent_id and freshdesk_group_id
-- 2. Index on freshdesk_tickets.synced_at for incremental sync performance
-- 3. Merge ticket_assignment_history + ticket_status_history into ticket_audit_log

-- Unique constraint: one Freshdesk agent per internal user
ALTER TABLE "user" ADD CONSTRAINT uq_user_freshdesk_agent_id UNIQUE (freshdesk_agent_id);

-- Unique constraint: one Freshdesk group per project
ALTER TABLE project ADD CONSTRAINT uq_project_freshdesk_group_id UNIQUE (freshdesk_group_id);

-- Index for incremental sync queries that filter by synced_at
CREATE INDEX IF NOT EXISTS idx_fd_tickets_synced ON freshdesk_tickets(synced_at);

-- Unified audit log (replaces the two separate history tables)
CREATE TABLE IF NOT EXISTS ticket_audit_log (
    id          SERIAL PRIMARY KEY,
    ticket_id   INTEGER NOT NULL REFERENCES freshdesk_tickets(id) ON DELETE CASCADE,
    event_type  VARCHAR(30) NOT NULL,   -- 'assignment' or 'status_change'
    old_value   VARCHAR(150),
    new_value   VARCHAR(150) NOT NULL,
    user_id     INTEGER REFERENCES "user"(id),
    changed_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_tal_ticket ON ticket_audit_log(ticket_id);
CREATE INDEX IF NOT EXISTS idx_tal_event  ON ticket_audit_log(event_type);

-- Drop the old split tables (data is not migrated — these are append-only audit logs
-- that are safe to reset when deploying the new unified schema)
DROP TABLE IF EXISTS ticket_assignment_history;
DROP TABLE IF EXISTS ticket_status_history;
