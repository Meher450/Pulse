import logging
import os
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import and_, case, or_
from sqlalchemy import false as sql_false
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

from database_operations.freshdesk_client import FreshdeskClient
from models.models import User, db
from models.project import Project
from models.task import Task
from models.time_entry import TimeEntry
from models.ticket import (
    FreshdeskGroup,
    FreshdeskTicket,
    ProjectSupportDeveloper,
    RoundRobinTracker,
    TicketAuditLog,
    TicketCoDeveloper,
)

# Leave is tracked through the existing Time Entries module, not a separate
# table: a user is "on leave" on a date if they've logged a time entry against
# the Task named "Leave" for that date. This name is the one already used by
# the org's existing time-entry workflow.
LEAVE_TASK_NAME = "Leave"

logger = logging.getLogger(__name__)

CLOSED_STATUSES = {"Resolved", "Closed"}
OPEN_STATUSES = {"Open"}
# Any other status (incl. account-specific custom ones like "Awaiting
# Response from Client/Support") is still in-flight work, so it counts as pending.

# Only tickets created on or after this date are eligible for round-robin assignment.
# Set via TICKET_ASSIGNMENT_CUTOFF_DATE env var (format: YYYY-MM-DD).
# Leave unset to assign all tickets regardless of creation date.
_cutoff_str = os.environ.get("TICKET_ASSIGNMENT_CUTOFF_DATE", "")
ASSIGNMENT_CUTOFF_DATE: Optional[datetime] = (
    datetime.strptime(_cutoff_str, "%Y-%m-%d") if _cutoff_str else None
)


def sync_freshdesk_groups(client: FreshdeskClient) -> None:
    """Fetch all Freshdesk support groups and upsert into freshdesk_groups table.
    Called once per sync cycle before ticket processing begins.
    """
    raw_groups = client.list_groups()
    if not raw_groups:
        return
    now = datetime.now(timezone.utc)
    for g in raw_groups:
        gid = g.get("id")
        name = g.get("name") or f"Group {gid}"
        existing = FreshdeskGroup.query.filter_by(freshdesk_group_id=gid).first()
        if existing:
            existing.name = name
            existing.updated_at = now
        else:
            db.session.add(FreshdeskGroup(freshdesk_group_id=gid, name=name, created_at=now, updated_at=now))
    try:
        db.session.commit()
    except SQLAlchemyError as exc:
        logger.error("Failed to sync Freshdesk groups: %s", exc)
        db.session.rollback()


def list_freshdesk_groups() -> list[dict]:
    """Return all active Freshdesk groups from DB, sorted by name."""
    groups = FreshdeskGroup.query.filter_by(is_active=True).order_by(FreshdeskGroup.name).all()
    return [{"id": g.freshdesk_group_id, "name": g.name} for g in groups]


# Both maps are fixed for this Freshdesk account. Priority codes are universal
# across all Freshdesk accounts. Status codes 2-5 are standard; 8, 9, 9000 are
# this account's custom statuses, confirmed via GET /ticket_fields on 2026-07-09.
FD_PRIORITY_MAP = {1: "Low", 2: "Medium", 3: "High", 4: "Urgent"}
FD_STATUS_MAP = {
    2: "Open",
    3: "Pending",
    4: "Resolved",
    5: "Closed",
    8: "Awaiting Response from Client",
    9: "Awaiting Response from Support",
    9000: "Assigned to AI Agent",
}


def _fd_priority_label(code) -> str:
    return FD_PRIORITY_MAP.get(code, f"Priority {code}")


# ---------------------------------------------------------------------------
# Freshdesk sync
# ---------------------------------------------------------------------------

def _parse_fd_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    # Freshdesk returns ISO 8601 with a trailing 'Z'.
    return datetime.strptime(value.replace("Z", ""), "%Y-%m-%dT%H:%M:%S")


# Freshdesk's /tickets endpoint defaults to "created in the last 30 days" when
# no updated_since is passed -- silently dropping older history. On a brand new
# install (no tickets synced yet) we backfill from this date instead.
#
# Set via TICKET_SYNC_START_DATE env var (format: YYYY-MM-DD, e.g. "2026-07-13")
# to control what the very first sync backfills from -- e.g. the prod deploy
# date so day one only pulls same-day tickets. Only matters for the first sync
# (empty table); every sync after that uses the latest fd_updated_at already
# stored, regardless of this var, so it's safe to leave set indefinitely.
#
# If unset, defaults to 2026-07-13 (this deploy's date) rather than full
# history, so a fresh install never silently pulls years of backlog by accident.
_sync_start_str = os.environ.get("TICKET_SYNC_START_DATE", "2026-07-13")
FIRST_SYNC_BACKFILL_DATE = datetime.strptime(_sync_start_str, "%Y-%m-%d")

# Batch size for the bulk upsert. Postgres handles larger batches fine but
# keeping this bounded avoids very large parameter lists in a single statement.
_UPSERT_BATCH = 500


def _build_row(raw: dict, project_map: dict, now: datetime) -> dict:
    """Convert one raw Freshdesk ticket dict into a DB row dict."""
    group_id = raw.get("group_id")
    status_code = raw.get("status")
    return {
        "freshdesk_ticket_id": raw["id"],
        "subject": raw.get("subject") or "(no subject)",
        "status": FD_STATUS_MAP.get(status_code, f"Status {status_code}"),
        "priority": _fd_priority_label(raw.get("priority")),
        "freshdesk_group_id": group_id,
        "project_id": project_map.get(group_id),
        "freshdesk_assignee": None,
        "fd_created_at": _parse_fd_datetime(raw.get("created_at")) or now,
        "fd_updated_at": _parse_fd_datetime(raw.get("updated_at")) or now,
        "synced_at": now,
        "created_at": now,
        "updated_at": now,
        "is_active": True,
    }


def sync_tickets_from_freshdesk(client: Optional[FreshdeskClient] = None) -> dict:
    """Pull tickets from Freshdesk and bulk-upsert locally.

    Uses a single INSERT ... ON CONFLICT DO UPDATE per batch of 500 tickets
    instead of one commit per ticket, cutting DB round-trips by ~500×.
    After the bulk write, any new unassigned open tickets are processed for
    round-robin assignment individually (that path is inherently per-ticket).
    """
    client = client or FreshdeskClient()
    summary = {"synced": 0, "new": 0, "assigned": 0, "errors": []}

    sync_freshdesk_groups(client)

    # Pre-load the group→project map so _build_row never needs a per-ticket query.
    project_map: dict[int, int] = {
        p.freshdesk_group_id: p.id
        for p in Project.query.filter(
            Project.freshdesk_group_id.isnot(None), Project.is_active == True
        ).all()
    }

    latest_seen = db.session.query(db.func.max(FreshdeskTicket.fd_updated_at)).scalar()
    updated_since = latest_seen or FIRST_SYNC_BACKFILL_DATE

    raw_tickets = client.list_tickets(updated_since=updated_since)
    if not raw_tickets:
        logger.info("Freshdesk sync complete: %s", summary)
        return summary

    now = datetime.now(timezone.utc)

    # Snapshot of existing tickets so we can detect new vs updated and capture
    # old statuses for audit log entries — one query for the whole batch.
    fd_ids = [r["id"] for r in raw_tickets]
    existing: dict[int, FreshdeskTicket] = {
        t.freshdesk_ticket_id: t
        for t in FreshdeskTicket.query.filter(
            FreshdeskTicket.freshdesk_ticket_id.in_(fd_ids)
        ).all()
    }

    # Build rows and collect audit log entries before touching the DB.
    rows = []
    audit_entries = []
    for raw in raw_tickets:
        try:
            row = _build_row(raw, project_map, now)
            rows.append(row)

            existing_ticket = existing.get(raw["id"])
            if existing_ticket and existing_ticket.status != row["status"]:
                audit_entries.append({
                    "ticket_fd_id": raw["id"],
                    "event_type": "status_change",
                    "old_value": existing_ticket.status,
                    "new_value": row["status"],
                    "changed_at": now,
                })
        except Exception as exc:
            logger.error("Error preparing ticket %s: %s", raw.get("id"), exc)
            summary["errors"].append(str(raw.get("id")))

    # Bulk upsert in batches.
    # ON CONFLICT: update everything except project_id and assigned_user_id when
    # they're already set — don't overwrite a manually-assigned developer just
    # because Freshdesk still shows the old assignee.
    table = FreshdeskTicket.__table__
    for i in range(0, len(rows), _UPSERT_BATCH):
        batch = rows[i: i + _UPSERT_BATCH]
        try:
            stmt = pg_insert(table).values(batch)
            stmt = stmt.on_conflict_do_update(
                index_elements=["freshdesk_ticket_id"],
                set_={
                    "subject": stmt.excluded.subject,
                    "status": stmt.excluded.status,
                    "priority": stmt.excluded.priority,
                    "freshdesk_group_id": stmt.excluded.freshdesk_group_id,
                    # Only set project_id when not already mapped locally
                    "project_id": db.func.coalesce(table.c.project_id, stmt.excluded.project_id),
                    "freshdesk_assignee": stmt.excluded.freshdesk_assignee,
                    "fd_updated_at": stmt.excluded.fd_updated_at,
                    "synced_at": stmt.excluded.synced_at,
                    "updated_at": stmt.excluded.updated_at,
                    "is_active": stmt.excluded.is_active,
                },
            )
            db.session.execute(stmt)
            db.session.commit()
            summary["synced"] += len(batch)
        except SQLAlchemyError as exc:
            logger.error("Bulk upsert batch %d failed: %s", i // _UPSERT_BATCH, exc)
            db.session.rollback()
            summary["errors"].extend(str(r["freshdesk_ticket_id"]) for r in batch)

    summary["new"] = len(rows) - len(existing)

    # Insert audit log entries (status changes only — assignments are added below).
    if audit_entries:
        # Resolve freshdesk_ticket_id → local PK for the FK.
        id_map: dict[int, int] = {
            t.freshdesk_ticket_id: t.id
            for t in FreshdeskTicket.query.filter(
                FreshdeskTicket.freshdesk_ticket_id.in_(
                    [e["ticket_fd_id"] for e in audit_entries]
                )
            ).all()
        }
        audit_rows = [
            {
                "ticket_id": id_map[e["ticket_fd_id"]],
                "event_type": e["event_type"],
                "old_value": e["old_value"],
                "new_value": e["new_value"],
                "changed_at": e["changed_at"],
            }
            for e in audit_entries
            if e["ticket_fd_id"] in id_map
        ]
        if audit_rows:
            try:
                db.session.execute(TicketAuditLog.__table__.insert(), audit_rows)
                db.session.commit()
            except SQLAlchemyError as exc:
                logger.error("Audit log batch insert failed: %s", exc)
                db.session.rollback()

    # Round-robin assignment for all unassigned open tickets (new or pre-existing).
    # Pre-existing tickets are included so that adding support devs to a project
    # retroactively assigns any backlog tickets that arrived before devs were configured.
    unassigned_open_tickets = FreshdeskTicket.query.filter(
        FreshdeskTicket.project_id.isnot(None),
        FreshdeskTicket.assigned_user_id.is_(None),
        FreshdeskTicket.status.notin_(CLOSED_STATUSES),
        FreshdeskTicket.is_active == True,
    ).all()
    for ticket in unassigned_open_tickets:
        try:
            developer = assign_next_developer(ticket.project_id, ticket, client=client)
            if developer:
                summary["assigned"] += 1
        except Exception as exc:
            logger.error("Assignment failed for ticket %s: %s", ticket.freshdesk_ticket_id, exc)

    logger.info("Freshdesk sync complete: %s", summary)
    return summary


# ---------------------------------------------------------------------------
# Round robin assignment
# ---------------------------------------------------------------------------

def assign_next_developer(
    project_id: int, ticket: FreshdeskTicket, client: Optional[FreshdeskClient] = None
) -> Optional[User]:
    """Pick the next eligible support developer for a project and assign the ticket.

    Eligibility = tagged as a support developer for the project AND not on
    leave today. "On leave" is read from Time Entries -- a logged entry against
    the "Leave" task for today's date -- rather than a separate leave table.
    Order follows project_support_developers.sort_order and wraps around from
    round_robin_tracker.last_user_id.
    """
    if ticket.status in CLOSED_STATUSES:
        logger.info("Skipping assignment for ticket %s — status is '%s'", ticket.freshdesk_ticket_id, ticket.status)
        return None

    if ASSIGNMENT_CUTOFF_DATE and ticket.fd_created_at < ASSIGNMENT_CUTOFF_DATE:
        logger.info("Skipping assignment for ticket %s — created before cutoff %s", ticket.freshdesk_ticket_id, ASSIGNMENT_CUTOFF_DATE.date())
        return None

    developers = (
        ProjectSupportDeveloper.query
        .filter_by(project_id=project_id, is_active=True)
        .order_by(ProjectSupportDeveloper.sort_order)
        .all()
    )
    if not developers:
        logger.info("No support developers configured for project %s, skipping assignment", project_id)
        return None

    today = date.today()
    on_leave_ids = {
        entry.user_id
        for entry in (
            TimeEntry.query
            .join(Task, TimeEntry.task_id == Task.id)
            .filter(
                TimeEntry.user_id.in_([d.user_id for d in developers]),
                TimeEntry.date == today,
                TimeEntry.is_active == True,
                Task.name == LEAVE_TASK_NAME,
            )
            .all()
        )
    }

    eligible = [d.user_id for d in developers if d.user_id not in on_leave_ids]
    if not eligible:
        logger.warning("All support developers for project %s are on leave today, skipping assignment", project_id)
        return None

    tracker = RoundRobinTracker.query.get(project_id)
    start_index = 0
    if tracker and tracker.last_user_id in eligible:
        start_index = (eligible.index(tracker.last_user_id) + 1) % len(eligible)

    next_user_id = eligible[start_index]
    developer = User.query.get(next_user_id)
    if not developer:
        return None

    ticket.assigned_user_id = developer.id

    if tracker:
        tracker.last_user_id = developer.id
    else:
        tracker = RoundRobinTracker(project_id=project_id, last_user_id=developer.id)
        db.session.add(tracker)

    db.session.add(TicketAuditLog(
        ticket=ticket, event_type='assignment', new_value=developer.email, user_id=developer.id
    ))

    if developer.freshdesk_agent_id:
        client = client or FreshdeskClient()
        pushed = client.update_ticket_assignee(ticket.freshdesk_ticket_id, developer.freshdesk_agent_id)
        if not pushed:
            logger.warning(
                "Assigned ticket %s to %s locally but failed to push to Freshdesk",
                ticket.freshdesk_ticket_id, developer.email,
            )
    else:
        logger.warning(
            "Developer %s has no freshdesk_agent_id set -- skipping Freshdesk assignee push for ticket %s",
            developer.email, ticket.freshdesk_ticket_id,
        )

    try:
        db.session.commit()
    except SQLAlchemyError as exc:
        logger.error("Failed to commit assignment for ticket %s: %s", ticket.freshdesk_ticket_id, exc)
        db.session.rollback()
        return None

    logger.info("Assigned ticket %s to %s (project %s)", ticket.freshdesk_ticket_id, developer.email, project_id)
    return developer


# ---------------------------------------------------------------------------
# Project support developers
# ---------------------------------------------------------------------------

def get_support_developers(project_id: int) -> list[User]:
    rows = (
        ProjectSupportDeveloper.query
        .filter_by(project_id=project_id, is_active=True)
        .order_by(ProjectSupportDeveloper.sort_order)
        .all()
    )
    return [row.user for row in rows]


def set_support_developers(project_id: int, user_ids: list[int]) -> tuple[bool, str]:
    """Replace the full ordered list of support developers for a project."""
    try:
        ProjectSupportDeveloper.query.filter_by(project_id=project_id, is_active=True).delete()
        for index, user_id in enumerate(user_ids):
            db.session.add(ProjectSupportDeveloper(project_id=project_id, user_id=user_id, sort_order=index))
        db.session.commit()
        logger.info("Set %s support developers for project %s", len(user_ids), project_id)
        return True, "Support developers updated"
    except SQLAlchemyError as exc:
        logger.error("Error setting support developers for project %s: %s", project_id, exc)
        db.session.rollback()
        return False, "Database error"


# ---------------------------------------------------------------------------
# Ticket co-developers
# ---------------------------------------------------------------------------

def get_eligible_co_developers(ticket_id: int) -> list[User]:
    """Other support developers on the ticket's project, excluding whoever's
    already assigned or already a co-developer -- the candidate pool for the
    'Add Co-Developer' picker."""
    ticket = FreshdeskTicket.query.get(ticket_id)
    if not ticket or not ticket.project_id:
        return []

    excluded_ids = {ticket.assigned_user_id} | {
        cd.user_id for cd in ticket.co_developers.filter_by(is_active=True)
    }
    return [
        dev for dev in get_support_developers(ticket.project_id)
        if dev.id not in excluded_ids
    ]


def add_co_developer(ticket_id: int, user_id: int, added_by_user_id: int) -> tuple[bool, str]:
    """Add a co-developer to a ticket -- visibility/collaboration only, no
    round robin impact. Restricted to other support devs on the same project.
    """
    ticket = FreshdeskTicket.query.get(ticket_id)
    if not ticket:
        return False, "Ticket not found"
    if not ticket.project_id:
        return False, "Ticket has no mapped project"

    project_dev_ids = {dev.id for dev in get_support_developers(ticket.project_id)}
    if user_id not in project_dev_ids:
        return False, "User is not a support developer on this project"
    if user_id == ticket.assigned_user_id:
        return False, "User is already assigned to this ticket"

    existing = TicketCoDeveloper.query.filter_by(ticket_id=ticket_id, user_id=user_id).first()
    if existing and existing.is_active:
        return False, "User is already a co-developer on this ticket"

    try:
        if existing:
            # Previously removed (soft-deleted) -- re-add by reactivating
            # rather than inserting a second row, which would violate the
            # (ticket_id, user_id) unique constraint.
            existing.is_active = True
            existing.added_by_user_id = added_by_user_id
        else:
            db.session.add(TicketCoDeveloper(
                ticket_id=ticket_id, user_id=user_id, added_by_user_id=added_by_user_id,
            ))
        db.session.commit()
        logger.info("Added co-developer %s to ticket %s (by user %s)", user_id, ticket_id, added_by_user_id)
        return True, "Co-developer added"
    except SQLAlchemyError as exc:
        logger.error("Error adding co-developer to ticket %s: %s", ticket_id, exc)
        db.session.rollback()
        return False, "Database error"


def remove_co_developer(ticket_id: int, user_id: int) -> bool:
    row = TicketCoDeveloper.query.filter_by(ticket_id=ticket_id, user_id=user_id, is_active=True).first()
    if not row:
        return False
    try:
        row.is_active = False
        db.session.commit()
        return True
    except SQLAlchemyError as exc:
        logger.error("Error removing co-developer %s from ticket %s: %s", user_id, ticket_id, exc)
        db.session.rollback()
        return False


# ---------------------------------------------------------------------------
# Dashboard / reporting
# ---------------------------------------------------------------------------

PAGE_SIZE = 50


# Work-in-progress statuses sort before closed ones; unrecognized/custom
# statuses (else_ below) are treated as still in-flight and sort alongside
# "Awaiting Response from Client" rather than at either extreme.
_STATUS_SORT_ORDER = {
    "Open": 0,
    "Pending": 1,
    "Awaiting Response from Client": 2,
    "Awaiting Response from Support": 3,
    "Assigned to AI Agent": 3,
    "Resolved": 4,
    "Closed": 4,
}


def list_tickets(
    project_id: Optional[int] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    assigned_user_id: Optional[int] = None,
    search: Optional[str] = None,
    visible_project_ids: Optional[list] = None,
    personal_user_id: Optional[int] = None,
    page: int = 1,
) -> dict:
    """Return a page of tickets plus pagination metadata.

    Visibility gate: a ticket is visible if EITHER its project is in
    visible_project_ids OR it's personally relevant to personal_user_id
    (assigned to them, or they're an active co-developer on it). This OR is
    what lets a manager see a ticket assigned to them on a project they don't
    manage (e.g. they're only a support developer there), and what lets an
    employee see a ticket they're a co-developer on outside their own
    assignments. Passing visible_project_ids=None and personal_user_id=None
    skips the gate entirely (admin path -- sees everything).
    search, when provided, filters to tickets whose subject contains the
    term (case-insensitive). All filters below are ANDed on top of the gate.
    """
    query = FreshdeskTicket.query.filter(FreshdeskTicket.is_active == True)

    if visible_project_ids is not None or personal_user_id is not None:
        conditions = []
        if visible_project_ids:
            conditions.append(FreshdeskTicket.project_id.in_(visible_project_ids))
        if personal_user_id is not None:
            conditions.append(FreshdeskTicket.assigned_user_id == personal_user_id)
            conditions.append(FreshdeskTicket.co_developers.any(and_(
                TicketCoDeveloper.user_id == personal_user_id,
                TicketCoDeveloper.is_active == True,
            )))
        query = query.filter(or_(*conditions)) if conditions else query.filter(sql_false())

    if project_id:
        query = query.filter(FreshdeskTicket.project_id == project_id)
    if status:
        query = query.filter(FreshdeskTicket.status == status)
    if priority:
        query = query.filter(FreshdeskTicket.priority == priority)
    if assigned_user_id:
        query = query.filter(FreshdeskTicket.assigned_user_id == assigned_user_id)
    if search:
        query = query.filter(FreshdeskTicket.subject.ilike(f"%{search}%"))

    status_rank = case(_STATUS_SORT_ORDER, value=FreshdeskTicket.status, else_=2)
    query = query.order_by(status_rank, FreshdeskTicket.fd_created_at.desc())
    pagination = query.paginate(page=page, per_page=PAGE_SIZE, error_out=False)
    return {
        "tickets": pagination.items,
        "page": pagination.page,
        "total_pages": pagination.pages,
        "total": pagination.total,
        "has_prev": pagination.has_prev,
        "has_next": pagination.has_next,
    }


def get_ticket(ticket_id: int) -> Optional[FreshdeskTicket]:
    return FreshdeskTicket.query.get(ticket_id)


_BLEACH_ALLOWED_TAGS = ['p', 'br', 'b', 'i', 'ul', 'ol', 'li', 'a', 'img', 'strong', 'em', 'span', 'div']
_BLEACH_ALLOWED_ATTRS = {'a': ['href', 'title', 'target'], 'img': ['src', 'alt', 'width', 'height']}


def _sanitize_html(raw_html: Optional[str]) -> Optional[str]:
    if not raw_html:
        return raw_html
    import bleach
    return bleach.clean(raw_html, tags=_BLEACH_ALLOWED_TAGS, attributes=_BLEACH_ALLOWED_ATTRS, strip=True)


def get_ticket_full_detail(ticket_id: int, client: Optional[FreshdeskClient] = None) -> Optional[dict]:
    """Combine our local FreshdeskTicket row (status/assignee/history) with a
    live, read-only Freshdesk fetch for description/attachments/conversations --
    Phase 1's local schema doesn't store those, so they're always fetched fresh.
    """
    ticket = FreshdeskTicket.query.get(ticket_id)
    if not ticket:
        return None

    client = client or FreshdeskClient()
    fd_detail = client.get_ticket(ticket.freshdesk_ticket_id)
    if fd_detail is None:
        return {
            "ticket": ticket,
            "description_html": None,
            "attachments": [],
            "conversations": [],
            "freshdesk_unavailable": True,
        }

    conversations = client.list_conversations(ticket.freshdesk_ticket_id)

    return {
        "ticket": ticket,
        # HTML version (not description_text) -- Freshdesk embeds inline images
        # as <img> tags only in the HTML body, never in the plain-text one.
        # Sanitized with bleach here (first layer); DOMPurify is the second layer in the browser.
        "description_html": _sanitize_html(fd_detail.get("description")),
        "attachments": fd_detail.get("attachments") or [],
        "conversations": sorted(conversations, key=lambda c: c.get("created_at") or ""),
        "freshdesk_unavailable": False,
    }


def add_ticket_comment(
    ticket_id: int, body: str, private: bool, client: Optional[FreshdeskClient] = None
) -> tuple[bool, str]:
    """Post a comment from Sync to the underlying Freshdesk ticket -- a private
    note (internal-only) or a public reply (emailed to the requester). Respects
    FreshdeskClient's dry_run flag, so this is safe to wire up before write
    access to the real account is confirmed.
    """
    ticket = FreshdeskTicket.query.get(ticket_id)
    if not ticket:
        return False, "Ticket not found"
    if not body or not body.strip():
        return False, "Comment cannot be empty"

    client = client or FreshdeskClient()
    if private:
        result = client.add_note(ticket.freshdesk_ticket_id, body.strip(), private=True)
    else:
        result = client.add_reply(ticket.freshdesk_ticket_id, body.strip())

    if result is None:
        return False, "Failed to post comment to Freshdesk"
    return True, "Comment posted"


def list_distinct_statuses() -> list[str]:
    """Statuses actually present in synced tickets -- includes any account-specific
    custom statuses (e.g. 'Awaiting Response from Client'), so the
    dashboard filter dropdown isn't limited to Freshdesk's 4 default labels.
    """
    rows = (
        db.session.query(FreshdeskTicket.status)
        .filter(FreshdeskTicket.is_active == True)
        .distinct()
        .order_by(FreshdeskTicket.status)
        .all()
    )
    return [r[0] for r in rows]


def get_dashboard_stats(managed_project_ids: list[int] = None,
                        filter_project_id: int = None,
                        filter_user_id: int = None,
                        personal_user_id: int = None) -> dict:
    """personal_user_id ORs in tickets personally assigned to (or co-developed
    by) the caller on top of managed_project_ids -- same visibility gate as
    list_tickets, so a manager's stats include a ticket round robin gave them
    on a project they don't manage, not just their managed projects' tickets.
    """
    query = FreshdeskTicket.query.filter(FreshdeskTicket.is_active == True)

    if managed_project_ids is not None or personal_user_id is not None:
        conditions = []
        if managed_project_ids:
            conditions.append(FreshdeskTicket.project_id.in_(managed_project_ids))
        if personal_user_id is not None:
            conditions.append(FreshdeskTicket.assigned_user_id == personal_user_id)
            conditions.append(FreshdeskTicket.co_developers.any(and_(
                TicketCoDeveloper.user_id == personal_user_id,
                TicketCoDeveloper.is_active == True,
            )))
        query = query.filter(or_(*conditions)) if conditions else query.filter(sql_false())

    if filter_project_id:
        query = query.filter(FreshdeskTicket.project_id == filter_project_id)
    if filter_user_id:
        query = query.filter(FreshdeskTicket.assigned_user_id == filter_user_id)
    tickets = query.all()

    open_count = pending_count = closed_count = unassigned_count = 0
    by_project: dict[str, int] = {}
    by_developer: dict[str, int] = {}

    for t in tickets:
        if t.status in OPEN_STATUSES:
            open_count += 1
        elif t.status in CLOSED_STATUSES:
            closed_count += 1
        else:
            pending_count += 1

        if t.assigned_user_id is None and t.status not in CLOSED_STATUSES:
            unassigned_count += 1

        if t.status not in CLOSED_STATUSES:
            project_name = t.project.name if t.project else "Unassigned"
            by_project[project_name] = by_project.get(project_name, 0) + 1
            dev_name = t.assigned_user.email if t.assigned_user else "Unassigned"
            by_developer[dev_name] = by_developer.get(dev_name, 0) + 1

    return {
        "total": len(tickets),
        "open": open_count,
        "pending": pending_count,
        "closed": closed_count,
        "unassigned": unassigned_count,
        "by_project": by_project,
        "by_developer": by_developer,
    }
