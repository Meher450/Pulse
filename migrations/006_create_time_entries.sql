-- Time entries (PostgreSQL)
-- po_id, billed_rate, billed_amount are inherited from the task at save time
-- and frozen as snapshots — future rate changes never corrupt historical billing.
-- Time entries are never hard-deleted (is_active = FALSE is the soft-delete).

CREATE TABLE time_entry (
    id            SERIAL PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES "user" (id),
    task_id       INTEGER NOT NULL REFERENCES task (id),
    date          DATE NOT NULL,
    hours         FLOAT NOT NULL,
    comments      TEXT,
    status        VARCHAR(20) NOT NULL DEFAULT 'draft',
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    po_id         INTEGER REFERENCES purchase_order (id),
    billed_rate   NUMERIC(10,2),
    billed_amount NUMERIC(10,2),
    is_active     BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE INDEX idx_time_entry_user     ON time_entry (user_id);
CREATE INDEX idx_time_entry_task     ON time_entry (task_id);
CREATE INDEX idx_time_entry_po_id    ON time_entry (po_id) WHERE po_id IS NOT NULL;
CREATE INDEX idx_time_entry_active   ON time_entry (is_active) WHERE is_active = TRUE;
