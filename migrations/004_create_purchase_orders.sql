-- Purchase Orders (PostgreSQL)
-- One PO belongs to one project. Tasks are assigned to a PO individually.
-- valid_until is optional (open-ended POs are allowed).
-- Budget is advisory only — consumption can exceed 100%, shown in red.

CREATE TABLE purchase_order (
    id           SERIAL PRIMARY KEY,
    po_number    VARCHAR(50) NOT NULL UNIQUE,
    description  TEXT,
    amount_total NUMERIC(12,2) NOT NULL CHECK (amount_total > 0),
    currency     VARCHAR(3) NOT NULL DEFAULT 'INR',
    valid_from   DATE NOT NULL,
    valid_until  DATE,
    status       VARCHAR(20) NOT NULL DEFAULT 'active',
    created_by   INTEGER NOT NULL REFERENCES "user" (id),
    created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    project_id   INTEGER REFERENCES project (id),
    CONSTRAINT po_status_check  CHECK (status IN ('active', 'cancelled')),
    CONSTRAINT po_date_order    CHECK (valid_until IS NULL OR valid_until >= valid_from)
);

CREATE INDEX idx_po_project_id ON purchase_order (project_id);
CREATE INDEX idx_po_status     ON purchase_order (status);
