"""Purchase Order operations.

Design: PO is scoped to one project and assigned at task level.
Time entries inherit po_id from the task at creation time.
No auto-pick, no expiry logic, no blocking on budget overrun --
consumption is displayed as a percentage (red when > 100%).
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from models.models import db
from models.project import Project
from models.purchase_order import PurchaseOrder, PurchaseOrderStatus
from models.task import Task
from models.time_entry import TimeEntry, TimeEntryStatus

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Consumption helpers
# ---------------------------------------------------------------------------

def get_consumed_amount(po_id: int, valid_from: Optional[date] = None) -> Decimal:
    """Sum of billed_amount across non-rejected time entries for this PO.

    Only counts entries whose work date is on or after valid_from so that
    entries logged before the PO window don't inflate consumption.
    """
    filters = [
        TimeEntry.po_id == po_id,
        TimeEntry.status != TimeEntryStatus.REJECTED,
        TimeEntry.is_active == True,
    ]
    if valid_from:
        filters.append(TimeEntry.date >= valid_from)
    total = (
        db.session.query(func.coalesce(func.sum(TimeEntry.billed_amount), 0))
        .filter(*filters)
        .scalar()
    )
    return Decimal(total or 0)


def get_po_summary(po: PurchaseOrder) -> dict:
    consumed = get_consumed_amount(po.id, valid_from=po.valid_from)
    total = Decimal(po.amount_total)
    percent_used = float((consumed / total) * 100) if total > 0 else 0.0
    return {
        "id": po.id,
        "po_number": po.po_number,
        "description": po.description,
        "amount_total": total,
        "amount_consumed": consumed,
        "amount_remaining": total - consumed,
        "percent_used": round(percent_used, 1),
        "currency": po.currency,
        "valid_from": po.valid_from,
        "valid_until": po.valid_until,
        "status": po.status,
        "project_id": po.project_id,
    }


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

def create_purchase_order(
    po_number: str,
    amount_total: Decimal,
    valid_from: date,
    project_id: int,
    created_by: int,
    valid_until: Optional[date] = None,
    description: Optional[str] = None,
    currency: str = "INR",
) -> Optional[PurchaseOrder]:
    if amount_total <= 0:
        logger.error("PO %s: amount_total must be positive", po_number)
        return None
    if valid_until and valid_from > valid_until:
        logger.error("PO %s: valid_from is after valid_until", po_number)
        return None
    try:
        po = PurchaseOrder(
            po_number=po_number.strip(),
            description=description,
            amount_total=amount_total,
            currency=currency,
            valid_from=valid_from,
            valid_until=valid_until,
            status=PurchaseOrderStatus.ACTIVE,
            created_by=created_by,
            project_id=project_id,
        )
        db.session.add(po)
        db.session.commit()
        logger.info("Created PO %s for project %s", po_number, project_id)
        return po
    except SQLAlchemyError as exc:
        logger.error("Error creating PO %s: %s", po_number, exc)
        db.session.rollback()
        return None


def get_purchase_order(po_id: int) -> Optional[PurchaseOrder]:
    return PurchaseOrder.query.get(po_id)


def list_purchase_orders(project_id: Optional[int] = None) -> list[PurchaseOrder]:
    query = PurchaseOrder.query
    if project_id:
        query = query.filter(PurchaseOrder.project_id == project_id)
    return query.order_by(PurchaseOrder.created_at.desc()).all()


def cancel_purchase_order(po_id: int) -> bool:
    try:
        po = PurchaseOrder.query.get(po_id)
        if not po:
            return False
        po.status = PurchaseOrderStatus.CANCELLED
        db.session.commit()
        return True
    except SQLAlchemyError as exc:
        logger.error("Error cancelling PO %s: %s", po_id, exc)
        db.session.rollback()
        return False


# ---------------------------------------------------------------------------
# Task-level PO assignment
# ---------------------------------------------------------------------------

def assign_po_to_task(task_id: int, po_id: Optional[int]) -> tuple[bool, str]:
    """Assign or clear a PO on a task. Returns (ok, message)."""
    try:
        task = Task.query.get(task_id)
        if not task:
            return False, "Task not found"
        if po_id is not None:
            po = PurchaseOrder.query.get(po_id)
            if not po:
                return False, "PO not found"
            if po.project_id != task.project_id:
                return False, "PO does not belong to this task's project"
            if task.start_date and task.start_date < po.valid_from:
                return (
                    False,
                    f"Task start date ({task.start_date}) is before PO valid from ({po.valid_from}). "
                    "Assign a PO that starts on or before the task's start date.",
                )
        task.po_id = po_id
        db.session.commit()
        return True, "PO assigned"
    except SQLAlchemyError as exc:
        logger.error("Error assigning PO to task %s: %s", task_id, exc)
        db.session.rollback()
        return False, "Database error"


def inherit_po_on_time_entry(entry: TimeEntry) -> None:
    """Copy task.po_id → entry.po_id and snapshot billed_rate/billed_amount.

    Called at time-entry creation and update. Never raises — worst case the
    entry is saved with po_id=None and zero billing fields.
    """
    task = Task.query.get(entry.task_id)
    if task is None or not task.is_billable or not task.po_id:
        entry.po_id = None
        entry.billed_rate = None
        entry.billed_amount = None
        return

    po = PurchaseOrder.query.get(task.po_id)
    # Don't link if the entry date falls before the PO's validity window.
    if po and entry.date and entry.date < po.valid_from:
        entry.po_id = None
        entry.billed_rate = None
        entry.billed_amount = None
        return

    project = Project.query.get(task.project_id) if task.project_id else None
    rate = Decimal(str(project.default_hourly_rate)) if (project and project.default_hourly_rate) else None

    entry.po_id = task.po_id
    if rate and rate > 0:
        entry.billed_rate = rate
        entry.billed_amount = (Decimal(str(entry.hours)) * rate).quantize(Decimal("0.01"))
    else:
        entry.billed_rate = None
        entry.billed_amount = None
