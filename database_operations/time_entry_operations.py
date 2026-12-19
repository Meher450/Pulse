from models.time_entry import db, TimeEntry, TimeEntryStatus
from models.task import Task, TaskType, TaskStatus
from models.models import User
from datetime import datetime
import logging
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import not_, func
from database_operations.po_operations import inherit_po_on_time_entry
from utils.week_summary import build_week, week_bounds

logger = logging.getLogger(__name__)

def create_or_update_time_entry(entry_id, user_id, task_id, date, hours, comments=None, status=TimeEntryStatus.DRAFT):
    try:
        if entry_id:
            # Update existing entry
            entry = TimeEntry.query.get(entry_id)
            if not entry:
                logger.error(f"Time entry {entry_id} not found")
                return None
            if entry.user_id != user_id:
                logger.error(f"User {user_id} not authorized to update entry {entry_id}")
                return None
            
            entry.hours = round(float(hours) * 2) / 2
            entry.comments = comments
            # Re-run PO attachment because hours/amount may have changed.
            inherit_po_on_time_entry(entry)
            logger.info(f"Updated time entry {entry_id} for user {user_id}")
        else:
            # Create new entry
            entry = TimeEntry(
                user_id=user_id,
                task_id=task_id,
                date=datetime.strptime(date, '%Y-%m-%d').date(),
                hours=round(float(hours) * 2) / 2,
                comments=comments,
                status=status
            )
            db.session.add(entry)
            db.session.flush()  # Need entry.task_id resolved before PO attach.
            inherit_po_on_time_entry(entry)
            logger.info(f"Created new time entry for user {user_id}")

        db.session.commit()
        return entry
    except SQLAlchemyError as e:
        logger.error(f"Database error: {str(e)}")
        db.session.rollback()
        return None
    except Exception as e:
        logger.error(f"Error creating/updating time entry: {str(e)}")
        db.session.rollback()
        return None

def get_user_time_entries(user_id, date):
    try:
        entries = TimeEntry.query.filter_by(
            user_id=user_id,
            date=datetime.strptime(date, '%Y-%m-%d').date(),
            is_active=True
        ).all()
        return entries
    except Exception as e:
        logger.error(f"Error getting time entries: {str(e)}")
        return []

def get_available_tasks_for_date(user_id, date, task_type_filter=None, project_filter=None):
    try:
        from models.task import Task, TaskStatus, TaskType
        from models.project import Project
        from models.models import User
        from sqlalchemy import not_, or_
        
        date_obj = datetime.strptime(date, '%Y-%m-%d').date()
        user = User.query.get(user_id)
        if not user:
            return []
        
        # Base filter: exclude soft-deleted/completed tasks and tasks with existing
        # active time entries for this date.
        base_filter = [
            Task.is_active == True,
            Task.status != TaskStatus.COMPLETED,
            not_(Task.id.in_(
                db.session.query(TimeEntry.task_id).filter(
                    TimeEntry.user_id == user_id,
                    TimeEntry.date == date_obj,
                    TimeEntry.is_active == True
                )
            ))
        ]
        
        # Build task visibility conditions
        task_conditions = []
        
        # 1. GENERAL tasks - visible to ALL users (no project_id required)
        general_tasks = Task.task_type == TaskType.GENERAL
        task_conditions.append(general_tasks)
        
        # 2. REGULAR tasks - visible to project members AND project managers
        project_ids_with_access = []
        
        # Add projects where user is a member (active only)
        active_member_projects = user.member_projects.filter(Project.is_active == True).all()
        if active_member_projects:
            project_ids_with_access.extend([p.id for p in active_member_projects])

        # Add projects where user is a manager (active only)
        active_managed_projects = user.projects.filter(Project.is_active == True).all()
        if active_managed_projects:
            project_ids_with_access.extend([p.id for p in active_managed_projects])
        
        # Remove duplicates and create REGULAR task condition
        if project_ids_with_access:
            unique_project_ids = list(set(project_ids_with_access))
            project_tasks = db.and_(
                Task.task_type == TaskType.REGULAR,
                Task.project_id.in_(unique_project_ids)
            )
            task_conditions.append(project_tasks)

        # 3. SPECIFIC tasks - visible to assigned users only
        regular_tasks = db.and_(
            Task.task_type == TaskType.SPECIFIC,
            Task.assignees.any(id=user_id)
        )
        task_conditions.append(regular_tasks)
        
        # Combine all conditions
        query = Task.query.filter(
            db.and_(*base_filter),  # Apply base filters
            or_(*task_conditions)   # Apply visibility conditions
        )
        
        # Apply additional filters
        if task_type_filter:
            query = query.filter(Task.task_type == task_type_filter)
        
        if project_filter:
            if project_filter == 'none':
                query = query.filter(Task.project_id.is_(None))
            else:
                query = query.filter(Task.project_id == int(project_filter))
        
        tasks = query.all()
        return tasks
    except Exception as e:
        logger.error(f"Error getting available tasks: {str(e)}")
        return []

def get_total_hours(user_id, date):
    try:
        entries = get_user_time_entries(user_id, date)
        return sum(entry.hours for entry in entries)
    except Exception as e:
        logger.error(f"Error calculating total hours: {str(e)}")
        return 0

def get_week_hours(user_id, day):
    """Hours per day for the Sunday-Saturday week containing `day` (a date).

    One grouped query instead of seven. Returns None on a DB error so the UI
    can hide the week strip rather than show misleading zeros.
    """
    try:
        start, end = week_bounds(day)
        rows = db.session.query(TimeEntry.date, func.sum(TimeEntry.hours)).filter(
            TimeEntry.user_id == user_id,
            TimeEntry.date >= start,
            TimeEntry.date <= end,
            TimeEntry.is_active == True
        ).group_by(TimeEntry.date).all()
        return build_week(day, {row_date: total for row_date, total in rows})
    except SQLAlchemyError as e:
        logger.error(f"Error getting week hours for user {user_id}: {str(e)}")
        return None

def delete_time_entry(entry_id, user_id):
    """Soft-delete a draft time entry. We never hard-delete because the entry's
    PO debit (billed_amount) continues to count towards consumption -- losing
    the row would silently inflate the PO's remaining budget.
    """
    try:
        # Convert entry_id to integer to ensure correct type
        entry_id = int(entry_id)

        entry = TimeEntry.query.get(entry_id)
        if not entry:
            logger.error(f"Time entry {entry_id} not found")
            return False

        # Verify the entry belongs to the user
        if entry.user_id != user_id:
            logger.error(f"User {user_id} not authorized to delete entry {entry_id}")
            return False

        # Only allow deletion of draft entries
        if entry.status != TimeEntryStatus.DRAFT:
            logger.error(f"Cannot delete non-draft entry {entry_id}")
            return False

        entry.is_active = False
        db.session.commit()
        logger.info(f"Soft-deleted time entry {entry_id}")
        return True
    except Exception as e:
        logger.error(f"Error deleting time entry: {str(e)}")
        db.session.rollback()
        return False

def update_time_entry_status(entry_id, status):
    try:
        entry = TimeEntry.query.get(entry_id)
        if entry and status in [s.value for s in TimeEntryStatus]:
            entry.status = status
            db.session.commit()
            logger.info(f"Updated status for time entry {entry_id}")
            return True
        return False
    except Exception as e:
        logger.error(f"Error updating time entry status: {str(e)}")
        db.session.rollback()
        return False

def get_user_time_entries_for_month(user_id, year, month):
    try:
        from datetime import datetime, date
        from calendar import monthrange
        
        # Get the first and last day of the month
        _, last_day = monthrange(year, month)
        start_date = date(year, month, 1)
        end_date = date(year, month, last_day)
        
        # Query time entries for the month
        entries = TimeEntry.query.filter(
            TimeEntry.user_id == user_id,
            TimeEntry.date >= start_date,
            TimeEntry.date <= end_date,
            TimeEntry.is_active == True
        ).all()
        
        return entries
    except Exception as e:
        logger.error(f"Error getting monthly time entries: {str(e)}")
        return []