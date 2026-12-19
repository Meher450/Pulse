-- Migration 014: Widen Freshdesk ID columns from INTEGER to BIGINT
-- Freshdesk uses 64-bit IDs (e.g. group_id=30000056538) which overflow
-- PostgreSQL's 32-bit INTEGER. All three Freshdesk-originated ID columns
-- must be BIGINT to avoid NumericValueOutOfRange on insert.

ALTER TABLE freshdesk_tickets ALTER COLUMN freshdesk_ticket_id TYPE BIGINT;
ALTER TABLE freshdesk_tickets ALTER COLUMN freshdesk_group_id   TYPE BIGINT;
ALTER TABLE project           ALTER COLUMN freshdesk_group_id   TYPE BIGINT;
ALTER TABLE "user"            ALTER COLUMN freshdesk_agent_id   TYPE BIGINT;
