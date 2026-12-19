from models.responsibility import (
    db, Responsibility, ResponsibilityAssignee, ResponsibilityComment,
    ResponsibilityStatus, ResponsibilityPriority, ResponsibilityType,
    ResponsibilityVisibility, AssigneeStatus, ResponsibilityActivity, PinnedResponsibility,
    RecurrenceType
)
from models.models import User, UserRole
import logging
from datetime import datetime, date, timedelta, time
import calendar

from database_operations.notification_operations import create_notification
import re

logger = logging.getLogger(__name__)

MAX_PIN = 5

def get_last_day_of_month(year, month):
    return calendar.monthrange(year, month)[1]

def check_and_reset_recurring_responsibilities():
    """
    Check all recurring responsibilities and reset them to Pending if their recurrence time has reached.
    """
    try:
        today = date.today()
        # Find all recurring responsibilities
        recurring_resps = Responsibility.query.filter_by(task_type=ResponsibilityType.RECURRING, is_active=True).all()
        
        resets_count = 0
        for resp in recurring_resps:
            # We reset if it's COMPLETED or if it's past due (depending on interpretation)
            # User requirement: "When a recurring task reaches its recurrence time"
            # It usually means if it was completed, or just every cycle.
            # Most common logic: if it's completed, we check if it's time for next cycle.
            # Or if it's already Pending, we don't need to do anything.
            
            if resp.status == ResponsibilityStatus.PENDING:
                continue

            # Calculate if it's time to reset
            # We'll use either due_date or completion_date as the reference point
            ref_date = resp.completion_date.date() if resp.completion_date else (resp.due_date if resp.due_date else resp.created_at.date())
            
            should_reset = False
            rec_type = resp.recurrence_type
            
            if rec_type == RecurrenceType.DAILY:
                if today > ref_date:
                    should_reset = True
            elif rec_type == RecurrenceType.WEEKLY:
                if today >= ref_date + timedelta(days=7):
                    should_reset = True
            elif rec_type == RecurrenceType.BIWEEKLY:
                if today >= ref_date + timedelta(days=14):
                    should_reset = True
            elif rec_type == RecurrenceType.MONTHLY:
                # Reset once we're in a new month and have reached the target day
                if today.month != ref_date.month or today.year != ref_date.year:
                    selected_day = resp.recurrence_day or ref_date.day
                    last_day = get_last_day_of_month(today.year, today.month)
                    target_day = min(selected_day, last_day)
                    if today.day >= target_day:
                        should_reset = True
            elif rec_type == RecurrenceType.QUARTERLY:
                # Every 3 months
                month_diff = (today.year - ref_date.year) * 12 + (today.month - ref_date.month)
                if month_diff >= 3:
                    # Handle months with fewer days
                    selected_day = resp.recurrence_day or ref_date.day
                    last_day = get_last_day_of_month(today.year, today.month)
                    target_day = min(selected_day, last_day)
                    
                    if today.day >= target_day or month_diff > 3:
                        should_reset = True

            if should_reset:
                old_status = resp.status
                resp.status = ResponsibilityStatus.PENDING
                resp.completion_date = None
                resp.completed_late = False
                resp.reminder_sent = False
                
                # Reset assignee statuses
                for asg in resp.assignees:
                    asg.status = AssigneeStatus.PENDING
                
                # Log activity
                activity = ResponsibilityActivity(
                    responsibility_id=resp.id,
                    user_id=resp.created_by, # Use creator as actor for system reset
                    action="SYSTEM_RESET",
                    from_status=old_status,
                    to_status=ResponsibilityStatus.PENDING
                )
                db.session.add(activity)
                resets_count += 1
                logger.info(f"System reset recurring responsibility {resp.id} to Pending ({rec_type})")

        if resets_count > 0:
            db.session.commit()
            
    except Exception as e:
        logger.error(f"Error checking recurring responsibilities: {str(e)}")
        db.session.rollback()

def is_overdue(resp):
    """Derived logic: dueDate < today and not completed"""
    if not resp.due_date or resp.status == ResponsibilityStatus.COMPLETED:
        return False
    return resp.due_date < date.today()

def create_responsibility(title, created_by, description=None, priority=ResponsibilityPriority.MEDIUM,
                          task_type=ResponsibilityType.ONE_TIME, visibility=ResponsibilityVisibility.PRIVATE,
                          due_date=None, assignee_ids=None, recurrence_type=None, recurrence_day=None,
                          due_time=None):
    try:
        # Visibility simplification: Always Private
        visibility = ResponsibilityVisibility.PRIVATE

        new_resp = Responsibility(
            title=title,
            description=description,
            priority=priority,
            task_type=task_type,
            visibility=visibility,
            created_by=created_by,
            status=ResponsibilityStatus.PENDING,
            recurrence_type=recurrence_type,
            recurrence_day=recurrence_day
        )
        
        if due_date:
            if isinstance(due_date, str):
                due_date_obj = datetime.strptime(due_date, '%Y-%m-%d').date()
            else:
                due_date_obj = due_date
            new_resp.due_date = due_date_obj
            new_resp.due_time = time(0, 0, 0)
        
        db.session.add(new_resp)
        db.session.flush() # Get ID
        
        if assignee_ids:
            for uid in assignee_ids:
                assignee = ResponsibilityAssignee(
                    responsibility_id=new_resp.id,
                    user_id=uid,
                    status=AssigneeStatus.PENDING
                )
                db.session.add(assignee)
                # Send notification to assignee (if not the creator)
                if uid != created_by:
                    create_notification(
                        user_id=uid,
                        message=f"You have been assigned a new responsibility: {title}",
                        reference_id=new_resp.id,
                        n_type='assignment'
                    )
        
        # Log creation
        activity = ResponsibilityActivity(
            responsibility_id=new_resp.id,
            user_id=created_by,
            action="CREATED",
            to_status=ResponsibilityStatus.PENDING
        )
        db.session.add(activity)
        
        db.session.commit()
        logger.info(f"Created responsibility: {title}")
        return new_resp
    except Exception as e:
        logger.error(f"Error creating responsibility: {str(e)}")
        db.session.rollback()
        return None

def get_responsibilities(user_id, role):
    try:
        if role == UserRole.ADMIN:
            return Responsibility.query.filter_by(is_active=True).all()

        responsibilities = Responsibility.query.filter(
            Responsibility.is_active == True,
            (Responsibility.created_by == user_id) |
            (Responsibility.assignees.any(user_id=user_id))
        ).distinct().all()

        return responsibilities
    except Exception as e:
        logger.error(f"Error fetching responsibilities: {str(e)}")
        return []

def get_responsibility_by_id(responsibility_id):
    try:
        resp = db.session.get(Responsibility, responsibility_id)
        if resp and not resp.is_active:
            return None
        return resp
    except Exception as e:
        logger.error(f"Error fetching responsibility {responsibility_id}: {str(e)}")
        return None

def update_responsibility_status(responsibility_id, user_id, new_status, user_role=None):
    try:
        resp = db.session.get(Responsibility, responsibility_id)
        if not resp:
            return False
        
        # Permission check: Only admin, creator, or assigned team members can change the status
        if user_role != UserRole.ADMIN and resp.created_by != user_id:
            is_assignee = any(asg.user_id == user_id for asg in resp.assignees)
            if not is_assignee:
                logger.warning(f"User {user_id} tried to update status of responsibility {responsibility_id} but is not assigned.")
                return False

        old_status = resp.status
        if old_status == new_status:
            return True

        # Update overall status
        resp.status = new_status
        
        # Logic for Completion
        if new_status == ResponsibilityStatus.COMPLETED:
            resp.completion_date = datetime.now()
            # If due_date exists and today > due_date, mark as late
            if resp.due_date and date.today() > resp.due_date:
                resp.completed_late = True
            else:
                resp.completed_late = False
                
            # Update all assignees to Completed
            for asg in resp.assignees:
                asg.status = AssigneeStatus.COMPLETED
        
        elif new_status == ResponsibilityStatus.ACTIVE:
            # If moving back from Completed, clear completion details
            if old_status == ResponsibilityStatus.COMPLETED:
                resp.completion_date = None
                resp.completed_late = False
                
            # Update all assignees to WIP if they were Pending or Completed
            for asg in resp.assignees:
                if asg.status in [AssigneeStatus.PENDING, AssigneeStatus.COMPLETED]:
                    asg.status = AssigneeStatus.WIP
        
        elif new_status == ResponsibilityStatus.PENDING:
            # If moving back from Completed, clear completion details
            if old_status == ResponsibilityStatus.COMPLETED:
                resp.completion_date = None
                resp.completed_late = False
                
            # Update all assignees to Pending
            for asg in resp.assignees:
                asg.status = AssigneeStatus.PENDING
        
        # Log activity
        activity = ResponsibilityActivity(
            responsibility_id=responsibility_id,
            user_id=user_id,
            action="STATUS_CHANGED",
            from_status=old_status,
            to_status=new_status
        )
        db.session.add(activity)
        
        db.session.commit()
        return True
    except Exception as e:
        logger.error(f"Error updating responsibility status: {str(e)}")
        db.session.rollback()
        return False

def update_responsibility_due_date(responsibility_id, user_id, new_due_date, user_role=None):
    try:
        resp = db.session.get(Responsibility, responsibility_id)
        if not resp:
            return False
        
        # Permission check: Only admin, creator, or assigned team members can update due date
        if user_role != UserRole.ADMIN and resp.created_by != user_id:
            is_assignee = any(asg.user_id == user_id for asg in resp.assignees)
            if not is_assignee:
                logger.warning(f"User {user_id} tried to update due date of responsibility {responsibility_id} but is not assigned.")
                return False

        old_due_date = resp.due_date

        if isinstance(new_due_date, str):
            new_due_date_obj = datetime.strptime(new_due_date, '%Y-%m-%d').date()
        else:
            new_due_date_obj = new_due_date

        if old_due_date == new_due_date_obj:
            return True

        resp.due_date = new_due_date_obj
        resp.reminder_sent = False

        # If status is COMPLETED, re-evaluate completed_late
        if resp.status == ResponsibilityStatus.COMPLETED and resp.completion_date:
            if resp.due_date and resp.completion_date.date() > resp.due_date:
                resp.completed_late = True
            else:
                resp.completed_late = False

        # Log activity
        old_due_date_str = old_due_date.strftime('%Y-%m-%d') if old_due_date else 'None'
        new_due_date_str = new_due_date_obj.strftime('%Y-%m-%d') if new_due_date_obj else 'None'
        
        activity = ResponsibilityActivity(
            responsibility_id=responsibility_id,
            user_id=user_id,
            action="DUE_DATE_CHANGED",
            from_status=old_due_date_str,
            to_status=new_due_date_str
        )
        db.session.add(activity)
        
        db.session.commit()
        return True
    except Exception as e:
        logger.error(f"Error updating responsibility due date: {str(e)}")
        db.session.rollback()
        return False

def stop_responsibility_recurrence(responsibility_id, user_id, user_role=None):
    try:
        resp = db.session.get(Responsibility, responsibility_id)
        if not resp:
            return False
        
        # Permission check: Same as due date edit
        if user_role != UserRole.ADMIN and resp.created_by != user_id:
            is_assignee = any(asg.user_id == user_id for asg in resp.assignees)
            if not is_assignee:
                return False

        if resp.task_type != ResponsibilityType.RECURRING:
            return False

        old_type = resp.task_type
        resp.task_type = ResponsibilityType.ONE_TIME
        resp.status = ResponsibilityStatus.COMPLETED
        resp.completion_date = datetime.now()
        
        # If due_date exists and today > due_date, mark as late
        if resp.due_date and date.today() > resp.due_date:
            resp.completed_late = True
        else:
            resp.completed_late = False
            
        # Update all assignees to Completed
        for asg in resp.assignees:
            asg.status = AssigneeStatus.COMPLETED

        # Log activity
        activity = ResponsibilityActivity(
            responsibility_id=responsibility_id,
            user_id=user_id,
            action="RECURRENCE_STOPPED",
            from_status=old_type,
            to_status=ResponsibilityStatus.COMPLETED
        )
        db.session.add(activity)
        db.session.commit()
        return True
    except Exception as e:
        logger.error(f"Error stopping recurrence: {str(e)}")
        db.session.rollback()
        return False

def update_responsibility_recurrence(responsibility_id, user_id, recurrence_type, recurrence_day=None, user_role=None):
    try:
        resp = db.session.get(Responsibility, responsibility_id)
        if not resp:
            return False
        
        # Permission check: Same as due date edit
        if user_role != UserRole.ADMIN and resp.created_by != user_id:
            is_assignee = any(asg.user_id == user_id for asg in resp.assignees)
            if not is_assignee:
                return False

        if resp.task_type != ResponsibilityType.RECURRING:
            return False

        old_rec_type = resp.recurrence_type
        old_rec_day = resp.recurrence_day
        
        resp.recurrence_type = recurrence_type
        if recurrence_type in [RecurrenceType.MONTHLY, RecurrenceType.QUARTERLY]:
            if not recurrence_day:
                return False
            resp.recurrence_day = int(recurrence_day)
        else:
            resp.recurrence_day = None

        # Log activity
        old_info = f"{old_rec_type}" + (f" ({old_rec_day})" if old_rec_day else "")
        new_info = f"{recurrence_type}" + (f" ({recurrence_day})" if recurrence_day else "")
        
        activity = ResponsibilityActivity(
            responsibility_id=responsibility_id,
            user_id=user_id,
            action="RECURRENCE_UPDATED",
            from_status=old_info,
            to_status=new_info
        )
        db.session.add(activity)
        db.session.commit()
        return True
    except Exception as e:
        logger.error(f"Error updating recurrence: {str(e)}")
        db.session.rollback()
        return False

def check_due_reminders():
    """
    Send a one-time morning reminder for all responsibilities due today.
    Runs hourly via scheduler; reminder_sent flag ensures only one notification per task.
    """
    try:
        today = date.today()

        pending_resps = Responsibility.query.filter(
            Responsibility.is_active == True,
            Responsibility.status != ResponsibilityStatus.COMPLETED,
            Responsibility.reminder_sent == False,
            Responsibility.due_date == today
        ).all()

        reminders_count = 0
        for resp in pending_resps:
            notify_users = {resp.created_by}
            for asg in resp.assignees:
                if asg.status != AssigneeStatus.COMPLETED:
                    notify_users.add(asg.user_id)

            for uid in notify_users:
                create_notification(
                    user_id=uid,
                    message=f"Reminder: [{resp.title}] is due today",
                    reference_id=resp.id,
                    n_type='due_reminder'
                )

            resp.reminder_sent = True
            reminders_count += 1
            logger.info(f"Sent due reminder for responsibility {resp.id}")

        if reminders_count > 0:
            db.session.commit()

    except Exception as e:
        logger.error(f"Error checking due reminders: {str(e)}")
        db.session.rollback()

def update_responsibility(responsibility_id, user_id, user_role=None, title=None, description=None,
                          priority=None, assignee_ids=None, task_type=None,
                          recurrence_type=None, recurrence_day=None):
    try:
        resp = db.session.get(Responsibility, responsibility_id)
        if not resp or not resp.is_active:
            return False, "Responsibility not found"

        # Only creator or admin can edit
        if resp.created_by != user_id and user_role != UserRole.ADMIN:
            return False, "Only the creator or admin can edit this responsibility"

        changes = []

        if title and title != resp.title:
            changes.append(f"title: '{resp.title}' → '{title}'")
            resp.title = title

        if description is not None and description != (resp.description or ''):
            resp.description = description
            changes.append("description updated")

        if priority and priority != resp.priority:
            changes.append(f"priority: {resp.priority} → {priority}")
            resp.priority = priority

        if task_type and task_type != resp.task_type:
            changes.append(f"type: {resp.task_type} → {task_type}")
            resp.task_type = task_type
            if task_type == ResponsibilityType.ONE_TIME:
                resp.recurrence_type = None
                resp.recurrence_day = None
            elif task_type == ResponsibilityType.RECURRING:
                resp.recurrence_type = recurrence_type
                resp.recurrence_day = int(recurrence_day) if recurrence_day else None
        elif task_type == resp.task_type and task_type == ResponsibilityType.RECURRING:
            if recurrence_type and recurrence_type != resp.recurrence_type:
                changes.append(f"recurrence: {resp.recurrence_type} → {recurrence_type}")
                resp.recurrence_type = recurrence_type
            if recurrence_day is not None:
                new_day = int(recurrence_day) if recurrence_day else None
                if new_day != resp.recurrence_day:
                    changes.append(f"recurrence day: {resp.recurrence_day} → {new_day}")
                    resp.recurrence_day = new_day

        # Handle assignee changes
        if assignee_ids is not None:
            current_assignee_ids = {asg.user_id for asg in resp.assignees}
            new_assignee_ids = set(assignee_ids)

            # Remove dropped assignees
            for asg in list(resp.assignees):
                if asg.user_id not in new_assignee_ids:
                    db.session.delete(asg)
                    changes.append(f"removed assignee {asg.user_id}")

            # Add new assignees
            for uid in new_assignee_ids - current_assignee_ids:
                new_asg = ResponsibilityAssignee(
                    responsibility_id=responsibility_id,
                    user_id=uid,
                    status=AssigneeStatus.PENDING
                )
                db.session.add(new_asg)
                changes.append(f"added assignee {uid}")
                if uid != user_id:
                    create_notification(
                        user_id=uid,
                        message=f"You have been assigned to: {resp.title}",
                        reference_id=responsibility_id,
                        n_type='assignment'
                    )

        if changes:
            activity = ResponsibilityActivity(
                responsibility_id=responsibility_id,
                user_id=user_id,
                action="EDITED",
                from_status=None,
                to_status=", ".join(changes)
            )
            db.session.add(activity)

        db.session.commit()
        return True, None
    except Exception as e:
        logger.error(f"Error updating responsibility {responsibility_id}: {str(e)}")
        db.session.rollback()
        return False, str(e)


def delete_responsibility(responsibility_id, user_id, user_role=None):
    try:
        resp = db.session.get(Responsibility, responsibility_id)
        if not resp:
            return False

        # Admin or creator can block
        if resp.created_by != user_id and user_role != UserRole.ADMIN:
            logger.warning(f"User {user_id} tried to delete responsibility {responsibility_id} created by {resp.created_by}")
            return False

        resp.is_active = False
        db.session.commit()
        return True
    except Exception as e:
        logger.error(f"Error deleting responsibility {responsibility_id}: {str(e)}")
        db.session.rollback()
        return False

def add_responsibility_comment(responsibility_id, user_id, comment_text):
    try:
        resp = db.session.get(Responsibility, responsibility_id)
        if not resp:
            return None

        # Handle mentions and validation
        mentions = re.findall(r'@([\w.@-]+)', comment_text)
        mentioned_users = []
        if mentions:
            # Find users matching mentions (by user_name or email)
            mentioned_users = User.query.filter(
                (User.user_name.in_(mentions)) | (User.email.in_(mentions))
            ).all()
            
            # Validation: mentioned users must be creator or assignee
            allowed_ids = {resp.created_by}
            for asg in resp.assignees:
                allowed_ids.add(asg.user_id)
            
            for m_user in mentioned_users:
                if m_user.id not in allowed_ids:
                    logger.warning(f"User {user_id} tried to mention unauthorized user {m_user.id} on responsibility {responsibility_id}")
                    raise ValueError(f"Cannot mention @{m_user.user_name or m_user.email} — they are not part of this responsibility")

        new_comment = ResponsibilityComment(
            responsibility_id=responsibility_id,
            user_id=user_id,
            comment=comment_text
        )
        db.session.add(new_comment)
        db.session.flush() # Get ID and ensure comment is saved

        mentioned_ids = set()
        # Send notifications for valid mentions
        for m_user in mentioned_users:
            if m_user.id != user_id: # Don't notify self
                create_notification(
                    user_id=m_user.id,
                    message=f"You were mentioned in a comment on: {resp.title}",
                    reference_id=responsibility_id,
                    n_type='mention'
                )
                mentioned_ids.add(m_user.id)

        # Notify all related users (creator + assignees) who were NOT mentioned and are NOT the commenter
        related_user_ids = {resp.created_by}
        for asg in resp.assignees:
            related_user_ids.add(asg.user_id)
        
        for r_uid in related_user_ids:
            if r_uid != user_id and r_uid not in mentioned_ids:
                create_notification(
                    user_id=r_uid,
                    message=f"New comment added on: {resp.title}",
                    reference_id=responsibility_id,
                    n_type='comment'
                )

        db.session.commit()
        return new_comment
    except Exception as e:
        logger.error(f"Error adding comment: {str(e)}")
        db.session.rollback()
        return None

def get_responsibility_comments(responsibility_id):
    return ResponsibilityComment.query.filter_by(responsibility_id=responsibility_id).order_by(ResponsibilityComment.created_at.asc()).all()

# Pinning Logic
def toggle_pin_responsibility(user_id, responsibility_id):
    try:
        pinned = PinnedResponsibility.query.filter_by(user_id=user_id, responsibility_id=responsibility_id).first()
        if pinned:
            db.session.delete(pinned)
            db.session.commit()
            return {"success": True, "action": "unpinned"}
        
        # Check limit
        count = PinnedResponsibility.query.filter_by(user_id=user_id).count()
        if count >= MAX_PIN:
            return {"success": False, "error": f"You can only pin up to {MAX_PIN} responsibilities"}
        
        new_pin = PinnedResponsibility(user_id=user_id, responsibility_id=responsibility_id)
        db.session.add(new_pin)
        db.session.commit()
        return {"success": True, "action": "pinned"}
    except Exception as e:
        logger.error(f"Error toggling pin: {str(e)}")
        db.session.rollback()
        return {"success": False, "error": str(e)}

def get_pinned_data(user_id):
    pinned = PinnedResponsibility.query.filter_by(user_id=user_id).all()
    return {p.responsibility_id: p.pinned_at for p in pinned}

def get_pinned_ids(user_id):
    return list(get_pinned_data(user_id).keys())
