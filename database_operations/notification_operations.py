from models.responsibility import db, Notification
import logging

logger = logging.getLogger(__name__)

def create_notification(user_id, message, reference_id=None, n_type=None):
    """Adds notification to the session only — caller is responsible for commit."""
    notification = Notification(
        user_id=user_id,
        message=message,
        reference_id=reference_id,
        type=n_type
    )
    db.session.add(notification)
    return notification

def get_user_notifications(user_id, limit=50):
    try:
        return Notification.query.filter_by(user_id=user_id).order_by(Notification.created_at.desc()).limit(limit).all()
    except Exception as e:
        logger.error(f"Error fetching notifications for user {user_id}: {str(e)}")
        return []

def get_unread_count(user_id):
    try:
        return Notification.query.filter_by(user_id=user_id, is_read=False).count()
    except Exception as e:
        logger.error(f"Error fetching unread count for user {user_id}: {str(e)}")
        return 0

def mark_as_read(notification_id, user_id):
    try:
        notification = Notification.query.filter_by(id=notification_id, user_id=user_id).first()
        if notification:
            notification.is_read = True
            db.session.commit()
            return True
        return False
    except Exception as e:
        logger.error(f"Error marking notification as read: {str(e)}")
        db.session.rollback()
        return False

def mark_all_as_read(user_id):
    try:
        Notification.query.filter_by(user_id=user_id, is_read=False).update({Notification.is_read: True})
        db.session.commit()
        return True
    except Exception as e:
        logger.error(f"Error marking all notifications as read: {str(e)}")
        db.session.rollback()
        return False

def delete_notification(notification_id, user_id):
    try:
        notification = Notification.query.filter_by(id=notification_id, user_id=user_id).first()
        if notification:
            db.session.delete(notification)
            db.session.commit()
            return True
        return False
    except Exception as e:
        logger.error(f"Error deleting notification: {str(e)}")
        db.session.rollback()
        return False
