# SYNC — Database Design

Covers the core schema (timesheets/tasks/projects/users), the responsibility system, and the Tickets module (Freshdesk sync + round robin assignment).

## Core Tables

```
user
├── id (PK)
├── email (unique)
├── user_code, user_name
├── password_hash, role (admin/manager/employee)
├── is_active, activation_token
└── freshdesk_agent_id          ← added for Tickets module

user_managers (M:N self-join on user)
├── user_id (FK → user)
└── manager_id (FK → user)

project
├── id (PK)
├── name, description, status, is_active
├── default_hourly_rate
└── freshdesk_group_id          ← added for Tickets module

project_managers (M:N)          project_members (M:N)
├── project_id (FK → project)  ├── project_id (FK → project)
└── user_id (FK → user)        └── user_id (FK → user)

task
├── id (PK)
├── name, description, dates, status, priority, task_type
├── is_billable, is_active
├── project_id (FK → project, nullable)
└── po_id (FK → purchase_order, nullable)

task_assignees (M:N)
├── task_id (FK → task)
└── user_id (FK → user)

purchase_order
├── id (PK)
├── po_number (unique), amount_total, currency
├── valid_from, valid_until, status
├── project_id (FK → project)
└── created_by (FK → user)

time_entry
├── id (PK)
├── user_id (FK → user), task_id (FK → task)
├── date, hours, comments, status, is_active
├── po_id (FK → purchase_order, nullable)
└── billed_rate, billed_amount   (snapshotted, not recomputed)
```

## Responsibility System

```
responsibility
├── id (PK), title, description, priority, status
├── task_type (One-Time/Recurring), recurrence_type, recurrence_day
├── due_date, due_time, completion_date
└── created_by (FK → user)

responsibility_assignees          responsibility_comments
├── responsibility_id (FK)        ├── responsibility_id (FK)
├── user_id (FK → user)           ├── user_id (FK → user)
└── status                        └── comment, created_at

responsibility_activity_log       pinned_responsibilities
├── responsibility_id (FK)        ├── user_id (FK → user)
├── action, from_status,          └── responsibility_id (FK)
│   to_status
└── user_id (FK → user)

notifications
├── user_id (FK → user)
├── message, reference_id, type
└── is_read
```

## Tickets Module (Freshdesk sync + round robin)

All Tickets module tables follow the same created_at/updated_at/is_active
convention as the rest of the schema (omitted below for brevity, except
where a table also carries Freshdesk's own timestamps).

```
freshdesk_tickets
├── id (PK)
├── freshdesk_ticket_id (unique)     ← source-of-truth Freshdesk ID
├── subject, status, priority
├── freshdesk_group_id               ← raw FD group, used to resolve project_id
├── project_id (FK → project, nullable)
├── freshdesk_assignee                ← display-only label, never used for matching
├── assigned_user_id (FK → user, nullable)  ← who round robin picked
├── fd_created_at, fd_updated_at      ← Freshdesk's own timestamps, drive incremental sync
├── synced_at                         ← last time this row was synced
└── created_at, updated_at, is_active ← this row's own lifecycle (distinct from fd_*)

ticket_co_developers                  ← visibility/collaboration only, no round robin impact
├── id (PK)
├── ticket_id (FK → freshdesk_tickets)
├── user_id (FK → user)               ← the co-developer
├── added_by_user_id (FK → user)      ← always the ticket's assigned developer
└── created_at, updated_at, is_active ← removing a co-dev sets is_active = False

project_support_developers           ← the per-project rotation pool
├── id (PK)
├── project_id (FK → project)
├── user_id (FK → user)
└── sort_order                        ← rotation order

round_robin_tracker                   ← one row per project, the "pointer"
├── project_id (PK, FK → project)
└── last_user_id (FK → user)

ticket_assignment_history             ticket_status_history
├── ticket_id (FK → freshdesk_tickets) ├── ticket_id (FK → freshdesk_tickets)
├── user_id (FK → user)                ├── old_status, new_status
└── assigned_at                        └── changed_at
```

## Key Relationships

```
project ──1:1── round_robin_tracker
   │
   ├──1:N── project_support_developers ──N:1── user
   │
   └──1:N── freshdesk_tickets
                  │
                  ├──N:1── user (assigned_user_id)
                  ├──1:N── ticket_assignment_history ──N:1── user
                  └──1:N── ticket_status_history
```

## Design Notes

- `freshdesk_tickets.project_id` is resolved **once at sync time** from `freshdesk_group_id` matching a `project.freshdesk_group_id`. It's a cached lookup, not a live join — remapping a project's group later does not retroactively move already-linked tickets.
- `round_robin_tracker` only stores the *last* assignee per project. The actual rotation order lives in `project_support_developers.sort_order`; the tracker is just a pointer into that ordered list.
- `ticket_status_history` and `ticket_assignment_history` are append-only audit logs — nothing is ever deleted or updated. This is what the SLA-tracking and audit requirements rely on.
- No table stores ticket description, attachments, or conversation threads. Those are always fetched live from Freshdesk on demand (the ticket detail view), to avoid duplicating Freshdesk's content store and dealing with sync drift on large text/binary content.
- Leave isn't a separate table — round robin checks the existing `time_entry` table for a logged entry against the Task named "Leave" on the date in question. This reuses the org's existing leave-logging workflow instead of introducing a second source of truth.
- Migration files live in `migrations/`, applied manually — `RUN_MIGRATIONS` is hardcoded `False` in `app_init.py`, so nothing here auto-applies on deploy.

## Migration Files

| File | Adds |
|---|---|
| `001_create_users.sql` | `user` |
| `002_create_projects.sql` | `project` |
| `003_create_user_managers.sql` | `user_managers` |
| `004_create_purchase_orders.sql` | `purchase_order` |
| `005_create_tasks.sql` | `task`, `task_assignees` |
| `006_create_time_entries.sql` | `time_entry` |
| `011_responsibility_system.sql` | `responsibility` and related tables, `notifications` |
| `012_create_tickets_system.sql` | `freshdesk_tickets`, `project_support_developers`, `ticket_assignment_history`, `ticket_status_history`, `round_robin_tracker`, plus `user.freshdesk_agent_id` and `project.freshdesk_group_id` |
