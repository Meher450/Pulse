from apscheduler.schedulers.background import BackgroundScheduler
from database_operations.responsibility_operations import (
    check_due_reminders,
    check_and_reset_recurring_responsibilities
)
from database_operations.ticket_operations import sync_tickets_from_freshdesk
from app_init import app
import logging
import os
import atexit

logger = logging.getLogger(__name__)

def start_scheduler():
    # Under Flask dev server, skip the reloader parent — only the child sets WERKZEUG_RUN_MAIN.
    # Under gunicorn, this is called via post_fork for worker 1 only (gunicorn.conf.py).
    is_flask_dev_parent = (
        os.environ.get('WERKZEUG_RUN_MAIN') is None
        and 'gunicorn' not in os.environ.get('SERVER_SOFTWARE', '').lower()
    )
    if is_flask_dev_parent:
        logger.info("Skipping scheduler start (Flask reloader parent process)")
        return

    try:
        scheduler = BackgroundScheduler(daemon=True)

        @scheduler.scheduled_job('interval', hours=1)
        def scheduled_due_reminders():
            with app.app_context():
                logger.info("Running background task: check_due_reminders")
                check_due_reminders()

        @scheduler.scheduled_job('cron', hour=0, minute=5)
        def scheduled_recurring_reset():
            with app.app_context():
                logger.info("Running background task: recurring reset")
                check_and_reset_recurring_responsibilities()

        @scheduler.scheduled_job('interval', minutes=2)
        def scheduled_ticket_sync():
            with app.app_context():
                try:
                    logger.info("Running background task: sync_tickets_from_freshdesk")
                    sync_tickets_from_freshdesk()
                except Exception as exc:
                    logger.error("Ticket sync failed: %s", exc, exc_info=True)

        scheduler.start()
        logger.info("Background scheduler started successfully")
        atexit.register(lambda: scheduler.shutdown())

    except Exception as e:
        logger.error(f"Failed to start background scheduler: {str(e)}")

if __name__ == '__main__':
    with app.app_context():
        check_due_reminders()
        check_and_reset_recurring_responsibilities()