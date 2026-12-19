-- Migration 016: Store Freshdesk groups in DB instead of fetching live from API.
-- Groups are synced once per ticket sync cycle via sync_freshdesk_groups().
-- The project mapping dropdown reads from this table instead of calling /groups.

CREATE TABLE IF NOT EXISTS freshdesk_groups (
    id                  SERIAL PRIMARY KEY,
    freshdesk_group_id  BIGINT NOT NULL UNIQUE,
    name                VARCHAR(200) NOT NULL,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_freshdesk_groups_active ON freshdesk_groups (is_active);
