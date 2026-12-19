-- Migration 015: Performance indexes
-- Addresses full-table-scan patterns identified during load testing.

-- Composite index used by the paginated ticket list (WHERE is_active ORDER BY fd_created_at DESC).
-- Eliminates a seq-scan of 26k rows on every /tickets page load.
CREATE INDEX IF NOT EXISTS idx_fd_tickets_active_created
    ON freshdesk_tickets(is_active, fd_created_at DESC);

-- Used by @login_required pages that call User.query.filter(User.is_active == True)
CREATE INDEX IF NOT EXISTS idx_user_is_active ON "user"(is_active);

-- Used by manager visibility checks that join through project_managers
CREATE INDEX IF NOT EXISTS idx_project_managers_user ON project_managers(user_id);
