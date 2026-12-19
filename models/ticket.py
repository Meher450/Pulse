from models.models import db
from datetime import datetime, timezone


def _now():
    return datetime.now(timezone.utc)


class FreshdeskTicket(db.Model):
    __tablename__ = "freshdesk_tickets"

    id = db.Column(db.Integer, primary_key=True)
    freshdesk_ticket_id = db.Column(db.BigInteger, unique=True, nullable=False)
    subject = db.Column(db.String(500), nullable=False)
    status = db.Column(db.String(30), nullable=False)
    priority = db.Column(db.String(20), nullable=False)
    freshdesk_group_id = db.Column(db.BigInteger, nullable=True)

    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=True)
    project = db.relationship("Project", backref=db.backref("freshdesk_tickets", lazy="dynamic"))

    # Display-only snapshot of Freshdesk's own assignee at sync time -- never used for matching.
    freshdesk_assignee = db.Column(db.String(150), nullable=True)

    assigned_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    assigned_user = db.relationship("User", foreign_keys=[assigned_user_id])

    # Freshdesk's own timestamps -- distinct from our created_at/updated_at below,
    # which track this row's local lifecycle, not the ticket's lifecycle in Freshdesk.
    fd_created_at = db.Column(db.DateTime, nullable=False)
    fd_updated_at = db.Column(db.DateTime, nullable=False)
    synced_at = db.Column(db.DateTime, nullable=False, default=_now)

    created_at = db.Column(db.DateTime, nullable=False, default=_now)
    updated_at = db.Column(db.DateTime, default=_now, onupdate=_now)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class ProjectSupportDeveloper(db.Model):
    __tablename__ = "project_support_developers"

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    sort_order = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=_now)
    updated_at = db.Column(db.DateTime, default=_now, onupdate=_now)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    project = db.relationship("Project", backref=db.backref("support_developers", lazy="dynamic"))
    user = db.relationship("User")

    __table_args__ = (db.UniqueConstraint("project_id", "user_id", name="uq_project_support_developer"),)


class TicketCoDeveloper(db.Model):
    __tablename__ = "ticket_co_developers"

    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("freshdesk_tickets.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    added_by_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=_now)
    updated_at = db.Column(db.DateTime, default=_now, onupdate=_now)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    ticket = db.relationship("FreshdeskTicket", backref=db.backref("co_developers", lazy="dynamic"))
    user = db.relationship("User", foreign_keys=[user_id])
    added_by = db.relationship("User", foreign_keys=[added_by_user_id])

    __table_args__ = (db.UniqueConstraint("ticket_id", "user_id", name="uq_ticket_co_developer"),)


class TicketAuditLog(db.Model):
    """Unified audit log for both assignment events and status changes.

    event_type is 'assignment' or 'status_change'.
    Append-only — no is_active, no soft-delete.
    """
    __tablename__ = "ticket_audit_log"

    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("freshdesk_tickets.id"), nullable=False)
    event_type = db.Column(db.String(30), nullable=False)
    old_value = db.Column(db.String(150), nullable=True)
    new_value = db.Column(db.String(150), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    changed_at = db.Column(db.DateTime, nullable=False, default=_now)

    ticket = db.relationship("FreshdeskTicket", backref=db.backref("audit_log", lazy="dynamic"))
    user = db.relationship("User")


class RoundRobinTracker(db.Model):
    __tablename__ = "round_robin_tracker"

    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), primary_key=True)
    last_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=_now)
    updated_at = db.Column(db.DateTime, default=_now, onupdate=_now)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class FreshdeskGroup(db.Model):
    __tablename__ = "freshdesk_groups"

    id = db.Column(db.Integer, primary_key=True)
    freshdesk_group_id = db.Column(db.BigInteger, unique=True, nullable=False)
    name = db.Column(db.String(200), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_now)
    updated_at = db.Column(db.DateTime, nullable=False, default=_now, onupdate=_now)
