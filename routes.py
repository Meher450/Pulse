import secrets
from models.models import db, UserRole
from models.time_entry import TimeEntry
from datetime import datetime, date, timedelta, time
from calendar import monthcalendar
from sqlalchemy import and_, or_

import time
from database_operations import update_user_password
from sqlalchemy.orm import joinedload
from database_operations.time_entry_operations import create_or_update_time_entry

from database_operations.time_entry_operations import get_available_tasks_for_date

from models.project import Project

from database_operations.task_operations import get_user_tasks

from flask import jsonify, request, make_response, send_file
from models.task import Task
from models.time_entry import TimeEntry, TimeEntryStatus
from database_operations.time_entry_operations import (
    get_user_time_entries, get_total_hours, get_week_hours,
    update_time_entry_status, delete_time_entry
)

from database_operations.database_operations import update_user_manager

from app_init import app, login_required, verify_password, ADMIN_SIGNUP_KEY, check_admin_exists
import os
from sqlalchemy.orm import joinedload
from flask import render_template, session, redirect, url_for, request, flash
from functools import wraps
from database_operations.database_operations import (
    get_user_by_email, get_all_users, update_user_role,
    toggle_user_status, delete_user, create_user, invite_user,
    find_user_by_email
)
from database_operations.project_operations import (
    create_project, get_all_projects, get_project, update_project,
    assign_manager, remove_manager, delete_project
)
from database_operations.task_operations import (
    create_task, get_project_tasks, update_task, delete_task,
    update_task_status, get_user_tasks_paginated_by_status,
    create_general_task, create_project_task, create_regular_task
)
from models.models import User, UserRole
from models.task import TaskStatus, TaskPriority, TaskType
from models.responsibility import (
    Responsibility, ResponsibilityAssignee, ResponsibilityComment,
    ResponsibilityStatus, ResponsibilityPriority, ResponsibilityType,
    ResponsibilityVisibility, AssigneeStatus, RecurrenceType
)
from database_operations.responsibility_operations import (
    create_responsibility, get_responsibilities, update_responsibility_status,
    update_responsibility_due_date, stop_responsibility_recurrence,
    update_responsibility_recurrence, update_responsibility,
    add_responsibility_comment, get_responsibility_comments,
    get_responsibility_by_id, delete_responsibility, is_overdue,
    toggle_pin_responsibility, get_pinned_ids, get_pinned_data,
)
from database_operations.notification_operations import (
    get_user_notifications, get_unread_count, mark_as_read,
    mark_all_as_read, delete_notification
)
from models.ticket import FreshdeskTicket, TicketAuditLog, TicketCoDeveloper
from database_operations.ticket_operations import (
    sync_tickets_from_freshdesk, list_tickets, get_ticket, get_ticket_full_detail,
    list_distinct_statuses, get_support_developers, set_support_developers, list_freshdesk_groups,
    get_dashboard_stats, add_ticket_comment, get_eligible_co_developers, add_co_developer,
    remove_co_developer, FD_PRIORITY_MAP,
)
import logging

logger = logging.getLogger(__name__)

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('user_role') != 'admin':
            return redirect(url_for('profile_route'))
        return f(*args, **kwargs)
    return decorated_function

@app.route("/")
def landing_route():
    if 'user' in session:
        return redirect(url_for('dashboard_route'))
    return render_template("landing.html", admin_exists=check_admin_exists())

@app.route("/login", methods=['GET', 'POST'])
def login_route():
    if 'user' in session:
        return redirect(url_for('dashboard_route'))
        
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        user = find_user_by_email(email)

        if user and verify_password(user, password):
            if not user.is_active:
                flash('Account is not active', 'error')
                return render_template('login.html')
            
            session['user'] = {
                'user_email': user.email,
                'user_name': user.user_name,
                'photo_url': user.profile_picture
            }
            session['user_role'] = user.role
            return redirect(url_for('dashboard_route'))
        else:
            flash('Invalid email or password', 'error')
    
    return render_template('login.html')

@app.route("/signup", methods=['GET', 'POST'])
def signup_route():
    if 'user' in session:
        return redirect(url_for('profile_route'))
    
    # Check if admin already exists
    if check_admin_exists():
        flash('Admin already exists. Please log in or contact administrator.', 'error')
        return redirect(url_for('login_route'))
    
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        admin_key = request.form.get('admin_key')
        
        if admin_key != ADMIN_SIGNUP_KEY:
            flash('Invalid admin key', 'error')
            return render_template('signup.html')
        
        created, error = create_user(email=email, password=password, role=UserRole.ADMIN, is_active=True)
        if created:
            flash('Admin account created successfully. Please log in.', 'success')
            return redirect(url_for('login_route'))
        else:
            flash(error or 'Failed to create admin account', 'error')
    
    return render_template('signup.html')

@app.route("/dashboard")
@login_required
def dashboard_route():
    return render_dashboard_data()

@app.route("/demo")
def demo_dashboard_route():
    # Temporary, unauthenticated preview (no login, no DB reads/writes):
    # shows the dashboard with static numbers, same as prototype_dark_ui.html.
    # Not wired to login_required on purpose — remove this route once the
    # demo is no longer needed.
    from calendar import monthcalendar
    from datetime import datetime, date

    now = datetime.now()

    def adjust_calendar(cal):
        adjusted = []
        for week in cal:
            if all(d == 0 for d in week):
                adjusted.append(week)
                continue
            adjusted_week = [0] * 7
            for i, d in enumerate(week):
                adjusted_week[(i + 1) % 7] = d
            adjusted.append(adjusted_week)
        return adjusted

    cal = adjust_calendar(monthcalendar(now.year, now.month))
    demo_hours = [8, 7.5, 6, 9, 5]
    calendar_data = []
    for week in cal:
        week_data = []
        for day in week:
            if day == 0:
                week_data.append({'date': '', 'hours': 0, 'is_weekend': False, 'is_current_month': False})
            else:
                current = date(now.year, now.month, day)
                is_weekend = current.weekday() >= 5
                hours = 0 if is_weekend or day > now.day else demo_hours[day % len(demo_hours)]
                week_data.append({'date': day, 'hours': hours, 'is_weekend': is_weekend, 'is_current_month': True})
        calendar_data.append(week_data)

    return render_template(
        "dashboard.html",
        with_sidebar=True,
        demo_user_name="Demo User",
        current_month=now.strftime('%B %Y'),
        current_year=now.year,
        current_month_num=now.month,
        calendar_data=calendar_data,
        stats={
            'total_users': 24,
            'active_users': 21,
            'inactive_users': 3,
            'role_distribution': {'admin': 2, 'manager': 5, 'employee': 17},
        },
        task_stats={'total': 12, 'not_started': 3, 'in_progress': 5, 'blocked': 1},
    )

@app.route("/dashboard/calendar")
@login_required
def dashboard_calendar_route():
    return render_dashboard_data(calendar_only=True)

def render_dashboard_data(calendar_only=False):
    from calendar import monthcalendar, weekday
    from datetime import datetime, date
    
    # Adjust calendar to start with Sunday
    def adjust_calendar(cal):
        adjusted_cal = []
        for week in cal:
            # If the week starts with 0 (no day), it's an empty week
            if all(day == 0 for day in week):
                adjusted_cal.append(week)
                continue
            
            # Shift the week to start with Sunday
            adjusted_week = [0] * 7
            for i, day in enumerate(week):
                # Calculate the correct index for Sunday start
                new_index = (i + 1) % 7
                adjusted_week[new_index] = day
            
            adjusted_cal.append(adjusted_week)
        return adjusted_cal
    
    # Get current month and year from query parameters or use current date
    current_year = request.args.get('year', type=int, default=datetime.now().year)
    current_month = request.args.get('month', type=int, default=datetime.now().month)
    
    # Adjust year and month if month goes out of bounds
    if current_month < 1:
        current_month = 12
        current_year -= 1
    elif current_month > 12:
        current_month = 1
        current_year += 1
    
    # Get calendar weeks for current month with Sunday as first day
    cal = monthcalendar(current_year, current_month)
    cal = adjust_calendar(cal)
    
    # Rest of the function remains the same as before
    task_stats = None
    stats = None
    
    # Get current month and year from query parameters or use current date
    current_year = request.args.get('year', type=int, default=datetime.now().year)
    current_month = request.args.get('month', type=int, default=datetime.now().month)
    
    # Adjust year and month if month goes out of bounds
    if current_month < 1:
        current_month = 12
        current_year -= 1
    elif current_month > 12:
        current_month = 1
        current_year += 1
    
    # Get user's tasks statistics
    if 'user' in session:
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        if user:
            tasks = get_user_tasks(user['id'])
            task_stats = {
                'total': len(tasks),
                'not_started': sum(1 for task in tasks if task.status == 'not_started'),
                'in_progress': sum(1 for task in tasks if task.status == 'in_progress'),
                'blocked': sum(1 for task in tasks if task.status == 'blocked')
            }
    
    # Get admin statistics
    if session.get('user_role') == 'admin':
        users = get_all_users()
        stats = {
            'total_users': len(users),
            'active_users': sum(1 for user in users if user.is_active),
            'inactive_users': sum(1 for user in users if not user.is_active),
            'role_distribution': {
                'admin': sum(1 for user in users if user.role == 'admin'),
                'manager': sum(1 for user in users if user.role == 'manager'),
                'employee': sum(1 for user in users if user.role == 'employee')
            }
        }
    
    # Get calendar weeks for current month
    cal = monthcalendar(current_year, current_month)
    
    # Get user's time entries for the month
    if 'user' in session:
        user = get_user_by_email(session['user']['user_email'])
        if user:
            from database_operations.time_entry_operations import get_user_time_entries_for_month
            time_entries = get_user_time_entries_for_month(user['id'], current_year, current_month)
            
            # Create calendar data structure
            calendar_data = []
            for week in cal:
                week_data = []
                for day in week:
                    if day == 0:
                        # Day belongs to previous/next month
                        week_data.append({
                            'date': '',
                            'hours': 0,
                            'is_weekend': False,
                            'is_current_month': False
                        })
                    else:
                        current = date(current_year, current_month, day)
                        hours = sum(entry.hours for entry in time_entries if entry.date == current)
                        week_data.append({
                            'date': day,
                            'hours': hours,
                            'is_weekend': current.weekday() >= 5,
                            'is_current_month': True
                        })
                calendar_data.append(week_data)
    
    # Format current month display
    current_month_display = datetime(current_year, current_month, 1).strftime('%B %Y')
    
    if calendar_only:
        return jsonify({
            'current_month': current_month_display,
            'current_year': current_year,
            'current_month_num': current_month,
            'calendar_data': calendar_data
        })
    
    return render_template("dashboard.html", 
                         with_sidebar=True,
                         current_month=current_month_display,
                         current_year=current_year,
                         current_month_num=current_month,
                         calendar_data=calendar_data,
                         stats=stats,
                         task_stats=task_stats)

@app.route("/profile")
@login_required
def profile_route():
    return render_template("profile.html", 
                         with_sidebar=True,
                         get_user_by_email=get_user_by_email)

# ---------------------------------------------------------------------------
# Profile picture upload
# ---------------------------------------------------------------------------
AVATAR_MAX_BYTES = 2 * 1024 * 1024          # 2 MB
AVATAR_DIR = os.path.join(app.static_folder, 'uploads', 'avatars')

# The uploaded filename is attacker-controlled, so the type we store is decided
# by what the leading bytes actually are, never by the extension we were given.
_IMAGE_SIGNATURES = (
    (b'\x89PNG\r\n\x1a\n', 'png'),
    (b'\xff\xd8\xff', 'jpg'),
    (b'GIF87a', 'gif'),
    (b'GIF89a', 'gif'),
)


def _sniff_image_ext(head):
    """Return the extension matching `head`'s magic bytes, or None."""
    for signature, ext in _IMAGE_SIGNATURES:
        if head.startswith(signature):
            return ext
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':   # RIFF<size>WEBP
        return 'webp'
    return None


def _avatar_path_if_contained(stored_url):
    """Absolute path for a stored avatar URL, but only when it genuinely
    resolves inside AVATAR_DIR. profile_picture has several writers, so a value
    containing '..' must never be allowed to reach os.remove()."""
    if not stored_url or '/static/' not in stored_url:
        return None
    candidate = os.path.realpath(
        os.path.join(app.static_folder, stored_url.split('/static/', 1)[1]))
    root = os.path.realpath(AVATAR_DIR)
    try:
        if os.path.commonpath([candidate, root]) != root:
            return None
    except ValueError:
        return None
    return candidate if os.path.isfile(candidate) else None


@app.errorhandler(413)
def payload_too_large_handler(_error):
    """MAX_CONTENT_LENGTH aborts the request while the body is still arriving,
    which would otherwise reach the user as a bare Werkzeug error page."""
    limit_mb = app.config['MAX_CONTENT_LENGTH'] // (1024 * 1024)
    message = 'That file is larger than %d MB.' % limit_mb
    if request.path.startswith('/users/bulk-upload'):
        return jsonify({'success': False, 'error': message}), 413
    flash(message, 'error')
    return redirect(request.referrer or url_for('dashboard_route'))


@app.route("/profile/photo", methods=['POST'])
@login_required
def profile_photo_route():
    # get_user_by_email returns a dict; we need the model instance to persist.
    user = find_user_by_email(session['user']['user_email'])
    if not user:
        flash('Could not identify the signed-in user.', 'error')
        return redirect(url_for('profile_route'))

    file = request.files.get('photo')
    if not file or not file.filename:
        flash('Choose an image to upload.', 'error')
        return redirect(url_for('profile_route'))

    ext = _sniff_image_ext(file.read(12))
    file.seek(0)
    if ext is None:
        flash('Use a PNG, JPG, WEBP or GIF image.', 'error')
        return redirect(url_for('profile_route'))

    # Size is checked by seeking rather than trusting any client-sent header.
    file.seek(0, os.SEEK_END)
    size = file.tell()
    file.seek(0)
    if size > AVATAR_MAX_BYTES:
        flash('That image is larger than 2 MB.', 'error')
        return redirect(url_for('profile_route'))

    os.makedirs(AVATAR_DIR, exist_ok=True)

    # Name from the user id plus a random suffix: never the uploaded filename,
    # and changing it each time defeats browser caching of the old picture.
    filename = 'user_%d_%s.%s' % (user.id, secrets.token_hex(6), ext)
    saved = os.path.join(AVATAR_DIR, filename)
    file.save(saved)

    # Resolved before the write, removed only after it: deleting first meant a
    # failed commit left the row pointing at a file that no longer existed.
    previous = _avatar_path_if_contained(user.profile_picture)

    user.profile_picture = url_for('static', filename='uploads/avatars/' + filename)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        try:
            os.remove(saved)          # the row still refers to the old file
        except OSError:
            pass
        flash('Could not save the new photo. Please try again.', 'error')
        return redirect(url_for('profile_route'))

    if previous and previous != saved:
        try:
            os.remove(previous)
        except OSError:
            pass

    session['user'] = dict(session['user'], photo_url=user.profile_picture)
    flash('Profile photo updated.', 'success')
    return redirect(url_for('profile_route'))


@app.route("/profile/photo/remove", methods=['POST'])
@login_required
def profile_photo_remove_route():
    user = find_user_by_email(session['user']['user_email'])
    if user and user.profile_picture:
        previous = _avatar_path_if_contained(user.profile_picture)
        user.profile_picture = None
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            flash('Could not remove the photo. Please try again.', 'error')
            return redirect(url_for('profile_route'))

        if previous:
            try:
                os.remove(previous)
            except OSError:
                pass
        session['user'] = dict(session['user'], photo_url=None)
        flash('Profile photo removed.', 'success')
    return redirect(url_for('profile_route'))


@app.route("/change-password", methods=['POST'])
@login_required
def change_password_route():
    current_password = request.form.get('current_password')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')
    
    if not all([current_password, new_password, confirm_password]):
        flash('All password fields are required', 'error')
        return redirect(url_for('profile_route'))
    
    if new_password != confirm_password:
        flash('New passwords do not match', 'error')
        return redirect(url_for('profile_route'))
    
    user_email = session['user']['user_email']
    user = find_user_by_email(user_email)

    if not verify_password(user, current_password):
        flash('Current password is incorrect', 'error')
        return redirect(url_for('profile_route'))
    
    if update_user_password(user.id, new_password):
        flash('Password updated successfully', 'success')
    else:
        flash('Failed to update password', 'error')
    
    return redirect(url_for('profile_route'))

@app.route("/users")
@admin_required
def users_route():
    start_time = time.time()
    logger.info(f"Starting users route")
    
    try:
        users_fetch_start = time.time()
        # Optimize user and manager fetching with a single query
        users_query = User.query.options(
            joinedload(User.managers)
        )
        users = users_query.all()
        users_fetch_time = time.time() - users_fetch_start
        
        logger.info(f"Fetched {len(users)} users with managers in {users_fetch_time:.4f} seconds")
        
        # Log detailed users and managers information
        for user in users:
            logger.info(f"User: {user.email}, Managers: {[m.email for m in user.managers]}")
        
        managers_fetch_start = time.time()
        available_managers = User.query.filter(
            User.role.in_([UserRole.MANAGER, UserRole.ADMIN])
        ).options(
            joinedload(User.managers)
        ).all()
        managers_fetch_time = time.time() - managers_fetch_start
        
        logger.info(f"Fetched {len(available_managers)} available managers in {managers_fetch_time:.4f} seconds")
        
        total_time = time.time() - start_time
        logger.info(f"Total route execution time: {total_time:.4f} seconds")
        
    except Exception as e:
        logger.error(f"Error in users route: {str(e)}")
        users = []
        available_managers = []
    
    return render_template("users.html", with_sidebar=True, users=users, available_managers=available_managers)

@app.route("/users/bulk-upload", methods=['POST'])
@admin_required
def bulk_upload_users_route():
    if 'file' not in request.files:
        return jsonify({'success': False, 'error': 'No file uploaded'})
    
    file = request.files['file']
    if not file.filename:
        return jsonify({'success': False, 'error': 'No file selected'})
    
    # Check file extension
    if not file.filename.lower().endswith(('.csv', '.xlsx', '.xls')):
        return jsonify({'success': False, 'error': 'Invalid file format. Please upload CSV or Excel file'})
    
    try:
        import pandas as pd
        
        # Read file
        if file.filename.lower().endswith('.csv'):
            df = pd.read_csv(file)
        else:
            df = pd.read_excel(file)
        
        # Initialize results
        results = {
            'success': [],
            'failed': []
        }
        
        # Process each row
        for index, row in df.iterrows():
            try:
                # Validate email (required)
                if 'email' not in row or pd.isna(row['email']):
                    results['failed'].append({
                        'row': index + 2,
                        'reason': 'Email is required'
                    })
                    continue
                
                email = str(row['email']).strip()
                
                # Get optional fields
                user_code = str(row.get('user_code', '')).strip()[:5] if 'user_code' in row and not pd.isna(row['user_code']) else None
                user_name = str(row.get('user_name', '')).strip()[:50] if 'user_name' in row and not pd.isna(row['user_name']) else None
                role = str(row.get('role', 'employee')).strip().lower() if 'role' in row and not pd.isna(row['role']) else 'employee'
                password = str(row.get('password', email)).strip() if 'password' in row and not pd.isna(row['password']) else email
                
                # Validate role
                if role not in ['admin', 'manager', 'employee']:
                    role = 'employee'
                
                # Create user
                created, error = create_user(
                    email=email,
                    password=password,
                    role=role,
                    is_active=True,
                    user_code=user_code,
                    user_name=user_name
                )
                if created:
                    results['success'].append(email)
                else:
                    results['failed'].append({
                        'row': index + 2,
                        'email': email,
                        'reason': error or 'Failed to create user'
                    })
            
            except Exception as e:
                results['failed'].append({
                    'row': index + 2,
                    'reason': str(e)
                })
        
        return jsonify({
            'success': True,
            'results': results
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Error processing file: {str(e)}'
        })

def _users_page_response(payload):
    """JSON for fetch() callers; redirect + flash fallback for native form posts
    (e.g. a browser running stale cached JS that never intercepted the submit)."""
    accept = request.accept_mimetypes
    if accept['text/html'] > accept['application/json']:
        if payload.get('success'):
            flash(payload.get('message', 'Success'), 'success')
        else:
            flash(payload.get('error', 'Something went wrong'), 'error')
        return redirect(url_for('users_route'))
    return jsonify(payload)

@app.route("/users/create", methods=['POST'])
@admin_required
def create_user_route():
    email = request.form.get('email')
    password = request.form.get('password')
    role = request.form.get('role')
    user_code = request.form.get('user_code')
    user_name = request.form.get('user_name')
    manager_ids_str = request.form.get('manager_ids', '')
    manager_ids = [mid for mid in manager_ids_str.split(',') if mid] if manager_ids_str else []
    
    if not all([email, password, role]):
        return _users_page_response({'success': False, 'error': 'Email, password and role are required'})

    created, error = create_user(
        email=email,
        password=password,
        role=role,
        is_active=True,
        manager_ids=manager_ids,
        user_code=user_code,
        user_name=user_name
    )
    if created:
        logger.info(f"User {email} created successfully")
        return _users_page_response({'success': True, 'message': f'User {email} created successfully'})

    logger.error(f"Failed to create user {email}: {error}")
    return _users_page_response({'success': False, 'error': error or 'Failed to create user'})

@app.route("/users/update-role", methods=['POST'])
@admin_required
def update_user_role_route():
    user_id = request.form.get('user_id')
    new_role = request.form.get('role')

    if not all([user_id, new_role]):
        return _users_page_response({'success': False, 'error': 'User and role are required'})

    if update_user_role(user_id, new_role):
        logger.info(f"Role updated successfully for user {user_id} to {new_role}")
        return _users_page_response({'success': True, 'message': 'Role updated successfully'})

    logger.error(f"Failed to update role for user {user_id}")
    return _users_page_response({'success': False, 'error': 'Failed to update role'})

@app.route("/users/toggle-status", methods=['POST'])
@admin_required
def toggle_user_status_route():
    user_id = request.form.get('user_id')
    if not user_id:
        return _users_page_response({'success': False, 'error': 'User is required'})

    if toggle_user_status(user_id):
        user = User.query.get(user_id)
        logger.info(f"Status toggled successfully for user {user_id}")
        return _users_page_response({
            'success': True,
            'message': f"User is now {'active' if user.is_active else 'inactive'}",
            'is_active': user.is_active
        })

    logger.error(f"Failed to toggle status for user {user_id}")
    return _users_page_response({'success': False, 'error': 'Failed to toggle user status'})

@app.route("/users/delete", methods=['POST'])
@admin_required
def delete_user_route():
    user_id = request.form.get('user_id')
    if not user_id:
        return _users_page_response({'success': False, 'error': 'User is required'})

    if delete_user(user_id):
        logger.info(f"User {user_id} deleted successfully")
        return _users_page_response({'success': True, 'message': 'User deleted successfully'})

    logger.error(f"Failed to delete user {user_id}")
    return _users_page_response({'success': False, 'error': 'Failed to delete user'})

@app.route("/users/reset-password", methods=['POST'])
@admin_required
def reset_user_password_route():
    user_id = request.form.get('user_id') or request.form.get('reset_user_id')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')
    if not all([user_id, new_password, confirm_password]):
        return jsonify({'success': False, 'error': 'All fields are required'})
    if new_password != confirm_password:
        return jsonify({'success': False, 'error': 'Passwords do not match'})
    if len(new_password) < 6:
        return jsonify({'success': False, 'error': 'Password must be at least 6 characters'})
    if update_user_password(user_id, new_password):
        return jsonify({'success': True, 'message': 'Password updated successfully'})
    else:
        return jsonify({'success': False, 'error': 'Failed to update password'})

@app.route("/logout", methods=['POST'])
def logout_route():
    session.clear()
    return redirect(url_for('landing_route'))

@app.route("/users/invite", methods=['POST'])
@admin_required
def invite_user_route():
    email = request.form.get('email')
    role = request.form.get('role')
    
    activation_token = invite_user(email=email, role=role)
    if activation_token:
        flash('User invited successfully', 'success')
        logger.info(f"User {email} invited successfully")
    else:
        flash('Failed to invite user', 'error')
        logger.error(f"Failed to invite user {email}")
    
    return redirect(url_for('users_route'))

@app.route("/projects")
@login_required
def projects_route():
    projects = get_all_projects()
    available_managers = []
    all_users = []

    if session.get('user_role') == 'admin':
        # Only show users with manager or admin roles in the dropdown
        available_managers = User.query.filter(User.role.in_([UserRole.MANAGER, UserRole.ADMIN])).all()
        logger.info(f"Found {len(available_managers)} available managers")
        # Get all users for member selection
        all_users = User.query.all()
    elif session.get('user_role') == 'manager':
        # Managers can see all users for member selection
        all_users = User.query.all()

    user_email = session['user']['user_email']
    current_user = get_user_by_email(user_email)

    groups = list_freshdesk_groups()
    freshdesk_group_names = {g['id']: g['name'] for g in groups}

    return render_template("projects.html",
                         with_sidebar=True,
                         projects=projects,
                         available_managers=available_managers,
                         all_users=all_users,
                         freshdesk_group_names=freshdesk_group_names,
                         current_user=current_user)

@app.route("/api/freshdesk-groups")
@login_required
@admin_required
def freshdesk_groups_api():
    return jsonify(list_freshdesk_groups())


@app.route("/projects/create", methods=['POST'])
@admin_required
def create_project_route():
    name = request.form.get('name')
    description = request.form.get('description')
    manager_ids = request.form.getlist('managers')  # Get list of manager IDs
    rate_raw = request.form.get('default_hourly_rate')
    default_hourly_rate = None
    if rate_raw:
        try:
            default_hourly_rate = float(rate_raw)
        except ValueError:
            default_hourly_rate = None

    group_raw = request.form.get('freshdesk_group_id')
    freshdesk_group_id = int(group_raw) if group_raw else None

    if create_project(name=name, description=description, manager_ids=manager_ids,
                      default_hourly_rate=default_hourly_rate, freshdesk_group_id=freshdesk_group_id):
        flash('Project created successfully', 'success')
        logger.info(f"Project {name} created successfully with managers: {manager_ids}")
    else:
        flash('Failed to create project', 'error')
        logger.error(f"Failed to create project {name}")
    
    return redirect(url_for('projects_route'))

@app.route("/projects/update-status", methods=['POST'])
@admin_required
def update_project_status_route():
    project_id = request.form.get('project_id')
    status = request.form.get('status')
    
    if update_project(project_id=project_id, status=status):
        logger.info(f"Status updated successfully for project {project_id}")
    else:
        logger.error(f"Failed to update status for project {project_id}")
    
    return redirect(url_for('projects_route'))

@app.route("/projects/assign-manager", methods=['POST'])
@admin_required
def assign_project_manager_route():
    project_id = request.form.get('project_id')
    user_id = request.form.get('user_id')
    
    if assign_manager(project_id=project_id, user_id=user_id):
        logger.info(f"Manager {user_id} assigned to project {project_id}")
    else:
        logger.error(f"Failed to assign manager {user_id} to project {project_id}")
    
    return redirect(url_for('projects_route'))

@app.route("/projects/remove-manager", methods=['POST'])
@admin_required
def remove_project_manager_route():
    project_id = request.form.get('project_id')
    user_id = request.form.get('user_id')
    
    if remove_manager(project_id=project_id, user_id=user_id):
        logger.info(f"Manager {user_id} removed from project {project_id}")
    else:
        logger.error(f"Failed to remove manager {user_id} from project {project_id}")
    
    return redirect(url_for('projects_route'))

@app.route("/projects/<int:project_id>/managers")
@login_required
def get_project_managers_route(project_id):
    try:
        project = get_project(project_id)
        if not project:
            return jsonify({'success': False, 'error': 'Project not found'}), 404
        
        managers_data = []
        for manager in project.managers:
            managers_data.append({
                'id': manager.id,
                'email': manager.email
            })
        
        return jsonify({
            'success': True,
            'project': {
                'id': project.id,
                'name': project.name,
                'managers': managers_data
            }
        })
    except Exception as e:
        logger.error(f"Error fetching project managers: {str(e)}")
        return jsonify({'success': False, 'error': 'Failed to fetch project managers'}), 500

@app.route("/projects/update", methods=['POST'])
@admin_required
def update_project_route():
    project_id = request.form.get('project_id')
    name = (request.form.get('name') or '').strip() or None
    description = request.form.get('description')
    rate_raw = request.form.get('default_hourly_rate')
    default_hourly_rate = None
    if rate_raw not in (None, ''):
        try:
            default_hourly_rate = float(rate_raw)
        except ValueError:
            flash('Invalid hourly rate', 'error')
            return redirect(url_for('projects_route'))

    group_raw = request.form.get('freshdesk_group_id')
    freshdesk_group_id = int(group_raw) if group_raw else None

    if update_project(project_id=project_id, name=name, description=description,
                      default_hourly_rate=default_hourly_rate,
                      freshdesk_group_id=freshdesk_group_id,
                      clear_freshdesk_group=(group_raw == '')):
        if freshdesk_group_id:
            # Backfill project_id on any tickets already synced for this group
            # that haven't been manually mapped to a different project yet.
            from models.ticket import FreshdeskTicket
            updated = (
                FreshdeskTicket.query
                .filter(
                    FreshdeskTicket.freshdesk_group_id == freshdesk_group_id,
                    FreshdeskTicket.project_id.is_(None),
                )
                .update({"project_id": int(project_id)}, synchronize_session=False)
            )
            db.session.commit()
            if updated:
                logger.info("Backfilled project_id=%s on %s tickets for freshdesk_group_id=%s", project_id, updated, freshdesk_group_id)
        flash('Project updated successfully', 'success')
    else:
        flash('Failed to update project', 'error')
    return redirect(url_for('projects_route'))


@app.route("/projects/delete", methods=['POST'])
@admin_required
def delete_project_route():
    project_id = request.form.get('project_id')
    
    if delete_project(project_id=project_id):
        flash('Project deleted successfully', 'success')
        logger.info(f"Project {project_id} deleted successfully")
    else:
        flash('Failed to delete project', 'error')
        logger.error(f"Failed to delete project {project_id}")
    
    return redirect(url_for('projects_route'))

@app.route("/projects/<int:project_id>/members")
@login_required
def get_project_members_route(project_id):
    """Get project members for the manage members modal"""
    try:
        from database_operations.task_operations import get_project_member_list as get_project_members
        from models.project import Project
        
        # Get the project
        project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()
        if not project:
            return jsonify({'success': False, 'error': 'Project not found'}), 404

        # Check permissions - admin or project manager
        user = get_user_by_email(session['user']['user_email'])
        user_id = user['id'] if isinstance(user, dict) else user.id

        is_admin = session.get('user_role') == 'admin'
        is_project_manager = user_id in [manager.id for manager in project.managers]

        if not (is_admin or is_project_manager):
            return jsonify({'success': False, 'error': 'Permission denied'}), 403

        # Get current members
        members = [{'id': member.id, 'email': member.email} for member in project.members]
        
        return jsonify({
            'success': True,
            'project': {
                'id': project.id,
                'name': project.name,
                'members': members
            }
        })
        
    except Exception as e:
        logger.error(f"Error getting project members: {str(e)}")
        return jsonify({'success': False, 'error': 'Internal server error'}), 500

@app.route("/projects/update-members", methods=['POST'])
@login_required  
def update_project_members_route():
    """Add or remove project members"""
    try:
        from database_operations.task_operations import add_project_member, remove_project_member
        from models.project import Project
        
        project_id = request.form.get('project_id')
        add_member_id = request.form.get('add_member')
        remove_member_id = request.form.get('remove_member')
        
        if not project_id:
            return jsonify({'success': False, 'error': 'Project ID required'}), 400
            
        # Get the project
        project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()
        if not project:
            return jsonify({'success': False, 'error': 'Project not found'}), 404

        # Check permissions - admin or project manager
        user = get_user_by_email(session['user']['user_email'])
        user_id = user['id'] if isinstance(user, dict) else user.id

        is_admin = session.get('user_role') == 'admin'
        is_project_manager = user_id in [manager.id for manager in project.managers]

        if not (is_admin or is_project_manager):
            return jsonify({'success': False, 'error': 'Permission denied'}), 403

        success = False
        
        if add_member_id:
            # Add member
            success = add_project_member(user_id, project_id, add_member_id)
            if success:
                flash('Member added successfully', 'success')
            else:
                flash('Failed to add member', 'error')
                
        elif remove_member_id:
            # Remove member
            success = remove_project_member(user_id, project_id, remove_member_id)
            if success:
                flash('Member removed successfully', 'success')
            else:
                flash('Failed to remove member', 'error')
        
        if success:
            # Return updated member list
            project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()  # Refresh project data
            member_list_html = ''
            for member in project.members:
                member_list_html += f'''
                <li class="list-group-item d-flex justify-content-between align-items-center">
                    {member.email}
                    <button type="button" onclick="removeProjectMember('{project_id}', '{member.id}')"
                            class="btn btn-sm btn-danger">
                        <i class="fas fa-times"></i>
                    </button>
                </li>
                '''
            
            return jsonify({
                'success': True,
                'member_list': member_list_html
            })
        else:
            return jsonify({'success': False, 'error': 'Operation failed'}), 400
            
    except Exception as e:
        logger.error(f"Error updating project members: {str(e)}")
        return jsonify({'success': False, 'error': 'Internal server error'}), 500

@app.route("/tasks")
@login_required
def tasks_route():
    if 'user' in session:
        user = get_user_by_email(session['user']['user_email'])
        if user:
            # Get pagination parameters
            pending_page = request.args.get('pending_page', 1, type=int)
            completed_page = request.args.get('completed_page', 1, type=int)
            per_page = request.args.get('per_page', 10, type=int)
            project_filter = request.args.get('project_filter', '')
            search_query = request.args.get('search', '')
            
            # Check if it's an AJAX request
            is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
            
            from models.project import Project
            from models.models import User, UserRole
            from database_operations.task_operations import get_user_tasks_paginated_by_status

            # Adjust projects and users based on user role
            if session.get('user_role') == UserRole.ADMIN:
                projects = Project.query.filter(Project.is_active == True).all()
                users = User.query.all()
            elif session.get('user_role') == UserRole.MANAGER:
                # Only show projects this manager manages — not projects they're merely assigned tasks in
                projects = Project.query.filter(
                    Project.is_active == True,
                    Project.managers.any(id=user['id'])
                ).all()
                
                # Get users managed by the current manager and their indirect reports
                direct_reportees = User.query.filter(
                    User.managers.any(id=user['id'])
                ).all()
                indirect_reportees = []
                for reportee in direct_reportees:
                    indirect = User.query.filter(
                        User.managers.any(id=reportee.id)
                    ).all()
                    indirect_reportees.extend(indirect)
                all_reportees = direct_reportees + indirect_reportees 
                current_manager = User.query.get(user['id'])
                if current_manager:
                    all_reportees.append(current_manager)
                users = list({user for user in all_reportees})
            else:
                # For employees, get only their projects and users
                tasks = get_user_tasks(user['id'])
                projects = Project.query.filter(
                    Project.is_active == True,
                    Project.tasks.any(Task.assignees.any(id=user['id']))
                ).all()
                users = User.query.filter(
                    User.assigned_tasks.any(Task.id.in_([task.id for task in tasks]))
                ).all()

            # Get paginated tasks
            pending_result = get_user_tasks_paginated_by_status(
                user['id'], 
                status_filter='pending', 
                page=pending_page, 
                per_page=per_page,
                project_filter=project_filter,
                search_query=search_query
            )
            
            completed_result = get_user_tasks_paginated_by_status(
                user['id'], 
                status_filter='completed', 
                page=completed_page, 
                per_page=per_page,
                project_filter=project_filter,
                search_query=search_query
            )

            if is_ajax:
                # Return JSON for AJAX requests
                tab = request.args.get('tab', 'pending')
                if tab == 'completed':
                    return jsonify({
                        'success': True,
                        'tasks_html': render_template('_tasks_table.html', 
                                                    tasks=completed_result['tasks'],
                                                    tab='completed',
                                                    current_user=user),
                        'pagination': completed_result['pagination']
                    })
                else:
                    return jsonify({
                        'success': True,
                        'tasks_html': render_template('_tasks_table.html', 
                                                    tasks=pending_result['tasks'],
                                                    tab='pending',
                                                    current_user=user),
                        'pagination': pending_result['pagination']
                    })

            return render_template(
                "tasks.html",
                with_sidebar=True,
                pending_tasks=pending_result['tasks'],
                completed_tasks=completed_result['tasks'],
                pending_pagination=pending_result['pagination'],
                completed_pagination=completed_result['pagination'],
                projects=projects,
                users=users,
                current_search=search_query,
                current_project_filter=project_filter,
                current_user=user
            )
    return redirect(url_for('login_route'))

@app.route("/manager/time-reporting")
@login_required
def time_reporting_route():
    if session.get('user_role') not in [UserRole.ADMIN, UserRole.MANAGER]:
        return redirect(url_for('dashboard_route'))
        
    # Get current month/year or from query params
    today = datetime.now()
    year = request.args.get('year', type=int, default=today.year)
    month = request.args.get('month', type=int, default=today.month)
    
    # Check if it's an AJAX request
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    
    user = get_user_by_email(session['user']['user_email'])
    
    # Get reportees based on role (active users only)
    if session.get('user_role') == UserRole.ADMIN:
        reportees = User.query.filter(User.is_active == True).all()
    else:
        # Get direct reportees
        direct_reportees = User.query.filter(
            User.managers.any(id=user['id']),
            User.is_active == True
        ).all()

        # Get indirect reportees
        indirect_reportees = []
        for reportee in direct_reportees:
            indirect = User.query.filter(
                User.managers.any(id=reportee.id),
                User.is_active == True
            ).all()
            indirect_reportees.extend(indirect)

        reportees = list({u for u in direct_reportees + indirect_reportees})
    
    # Get time entries for each reportee
    from database_operations.time_entry_operations import get_user_time_entries_for_month
    reportee_stats = []
    
    for reportee in reportees:
        entries = get_user_time_entries_for_month(reportee.id, year, month)
        days_logged = len(set(entry.date for entry in entries))
        total_hours = sum(entry.hours for entry in entries)
        
        reportee_stats.append({
            'name': reportee.user_name or reportee.email,
            'days_logged': days_logged,
            'total_hours': total_hours
        })
    
    # Format current month display
    current_month_display = datetime(year, month, 1).strftime('%B %Y')
    
    if is_ajax:
        return jsonify({
            'reportee_stats': reportee_stats,
            'current_month': current_month_display
        })
    
    return render_template(
        "time_reporting.html",
        with_sidebar=True,
        current_month=current_month_display,
        current_year=year,
        current_month_num=month,
        reportee_stats=reportee_stats
    )

@app.route("/manager/sync-review")
@login_required
def sync_review_route():
    if session.get('user_role') not in [UserRole.ADMIN, UserRole.MANAGER]:
        return redirect(url_for('dashboard_route'))
    
    # Get current month/year or from query params
    today = datetime.now()
    year = request.args.get('year', type=int, default=today.year)
    month = request.args.get('month', type=int, default=today.month)
    reportee_id = request.args.get('reportee_id', type=int)
    
    # Check if it's an AJAX request
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    
    user = get_user_by_email(session['user']['user_email'])
    logger.info(f"Sync review accessed by {user['email']} for year={year}, month={month}, reportee_id={reportee_id}")
    
    # Get reportees based on role - ONLY ACTIVE USERS
    if session.get('user_role') == UserRole.ADMIN:
        reportees = User.query.filter(User.is_active == True).order_by(User.user_name.asc(), User.email.asc()).all()
        logger.info(f"Admin user, fetched all {len(reportees)} active users")
    else:
        # Get direct reportees - ONLY ACTIVE USERS
        direct_reportees = User.query.filter(
            User.managers.any(id=user['id']),
            User.is_active == True
        ).all()
        logger.info(f"Manager {user['email']} has {len(direct_reportees)} active direct reportees")
        
        # Get indirect reportees - ONLY ACTIVE USERS
        indirect_reportees = []
        for reportee in direct_reportees:
            indirect = User.query.filter(
                User.managers.any(id=reportee.id),
                User.is_active == True
            ).all()
            indirect_reportees.extend(indirect)
        logger.info(f"Manager {user['email']} has {len(indirect_reportees)} active indirect reportees")
        
        reportees = list({user for user in direct_reportees + indirect_reportees})
        # Sort alphabetically by user_name (fallback to email if user_name is None)
        reportees.sort(key=lambda u: (u.user_name or u.email).lower())
        logger.info(f"Total unique active reportees: {len(reportees)}")
    
    # Format current month display
    current_month_display = datetime(year, month, 1).strftime('%B %Y')
    
    # Initialize calendar data
    calendar_data = []
    
    # Get the calendar weeks for current month
    cal = monthcalendar(year, month)
    
    # Get time entries if reportee is selected
    time_entries = []
    if reportee_id:
        from database_operations.time_entry_operations import get_user_time_entries_for_month
        time_entries = get_user_time_entries_for_month(reportee_id, year, month)
        logger.info(f"Fetched {len(time_entries)} time entries for reportee {reportee_id}")
    
    # Create calendar data structure
    for week in cal:
        week_data = []
        for day in week:
            if day == 0:
                # Day belongs to previous/next month
                week_data.append({
                    'date': '',
                    'full_date': '',
                    'hours': 0,
                    'is_weekend': False,
                    'is_current_month': False
                })
            else:
                current = date(year, month, day)
                hours = sum(entry.hours for entry in time_entries if entry.date == current)
                week_data.append({
                    'date': day,
                    'full_date': current.strftime('%Y-%m-%d'),
                    'hours': hours,
                    'is_weekend': current.weekday() >= 5,
                    'is_current_month': True
                })
        calendar_data.append(week_data)
    
    logger.info(f"Calendar data generated for {year}-{month}")
    
    if is_ajax:
        return jsonify({
            'current_month': current_month_display,
            'calendar_data': calendar_data
        })
    
    return render_template(
        "sync_review.html",
        with_sidebar=True,
        current_month=current_month_display,
        reportees=reportees,
        calendar_data=calendar_data
    )

@app.route("/manager/sync-review/day-details")
@login_required
def sync_review_day_details_route():
    if session.get('user_role') not in [UserRole.ADMIN, UserRole.MANAGER]:
        return jsonify({'error': 'Unauthorized'}), 403
    
    reportee_id = request.args.get('reportee_id', type=int)
    date_str = request.args.get('date')
    
    if not reportee_id or not date_str:
        return jsonify({'error': 'Missing parameters'}), 400
    
    try:
        entry_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        
        # Get time entries for the specified date
        entries = TimeEntry.query.filter(
            and_(
                TimeEntry.user_id == reportee_id,
                TimeEntry.date == entry_date,
                TimeEntry.is_active == True
            )
        ).all()
        
        entries_data = []
        for entry in entries:
            # Handle tasks that might not have a project (GENERAL tasks)
            project_name = entry.task.project.name if entry.task.project else 'General'
            
            entries_data.append({
                'id': entry.id,
                'task_name': entry.task.name,
                'project_name': project_name,  # Use the safe version
                'hours': entry.hours,
                'comments': entry.comments,
                'status': entry.status
            })
        
        return jsonify({'entries': entries_data})
        
    except Exception as e:
        logger.error(f"Error getting day details: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500

@app.route("/tasks/create", methods=['POST'])
@login_required
def create_task_route():

    try:
        if session.get('user_role') not in ['admin', 'manager']:
            logger.info("Permission denied!")
            return jsonify({'success': False, 'error': 'Permission denied'}), 403
        
        # Get form data
        task_id = request.form.get('task_id')
        name = request.form.get('name')
        task_type = request.form.get('task_type')
        project_id = request.form.get('project_id')
        description = request.form.get('description')
        status = request.form.get('status', 'not_started')
        priority = request.form.get('priority', 'medium')
        start_date = request.form.get('start_date')
        end_date = request.form.get('end_date')
        is_billable = request.form.get('is_billable', 'false') == 'true'
        po_id_raw = request.form.get('po_id')
        po_id = int(po_id_raw) if po_id_raw and po_id_raw.strip() else None

        # Get assignee IDs from the form
        assignee_ids = request.form.getlist('assignees')
        
        current_user = get_user_by_email(session['user']['user_email'])
        
        if isinstance(current_user, dict):
            user_id = current_user.get('id')
        elif current_user:
            user_id = current_user.id
        else:
            user_id = None
            
        if not user_id:
            return jsonify({'success': False, 'error': 'User not found'}), 400
        
        if task_id:
            if update_task(task_id=task_id, name=name, description=description,
                          start_date=start_date, end_date=end_date,
                          status=status, priority=priority, is_billable=is_billable,
                          po_id=po_id, clear_po=(not is_billable or po_id is None)):
                return jsonify({'success': True, 'message': 'Task updated successfully'})
            else:
                return jsonify({'success': False, 'error': 'Failed to update task'}), 400
        else:
            # Create new task based on task type
            created_task = None

            if task_type == 'GENERAL':
                # GENERAL tasks: Admin only, no project, no assignees
                created_task = create_general_task(
                    creator_id=user_id,
                    name=name,
                    description=description,
                    start_date=start_date,
                    end_date=end_date,
                    status=status,
                    priority=priority,
                    is_billable=is_billable,
                    po_id=po_id,
                )

            elif task_type == 'REGULAR':
                # REGULAR tasks: Admin or manager, requires project, no assignees
                if not project_id:
                    return jsonify({'success': False, 'error': 'Project is required for REGULAR tasks'}), 400

                created_task = create_project_task(
                    creator_id=user_id,
                    project_id=project_id,
                    name=name,
                    description=description,
                    start_date=start_date,
                    end_date=end_date,
                    status=status,
                    priority=priority,
                    is_billable=is_billable,
                    po_id=po_id,
                )

            elif task_type == 'SPECIFIC':
                # SPECIFIC tasks: Admin or manager, requires project and assignees
                if not project_id:
                    return jsonify({'success': False, 'error': 'Project is required for SPECIFIC tasks'}), 400

                if not assignee_ids:
                    return jsonify({'success': False, 'error': 'At least one assignee is required for SPECIFIC tasks'}), 400

                created_task = create_regular_task(
                    creator_id=user_id,
                    project_id=project_id,
                    name=name,
                    assignee_ids=assignee_ids,
                    description=description,
                    start_date=start_date,
                    end_date=end_date,
                    status=status,
                    priority=priority,
                    is_billable=is_billable,
                    po_id=po_id,
                )

            else:
                return jsonify({'success': False, 'error': f'Invalid task type: {task_type}'}), 400

            if created_task:
                return jsonify({'success': True, 'message': f'{task_type.title()} task created successfully'})
            else:
                return jsonify({'success': False, 'error': 'Failed to create task. Check that you have permission to manage this project.'}), 400

    except PermissionError as e:
        logger.warning(f"Permission denied in create_task_route: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 403
    except ValueError as e:
        logger.warning(f"Validation error in create_task_route: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception as e:
        logger.error(f"Error in create_task_route: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': 'Something went wrong. Please try again or contact support.'}), 500

@app.route("/tasks/update-status", methods=['POST'])
@login_required
def update_task_status_route():
    if session.get('user_role') not in ['admin', 'manager']:
        flash('Permission denied', 'error')
        return redirect(url_for('tasks_route'))
    
    task_id = request.form.get('task_id')
    status = request.form.get('status')
    
    if update_task_status(task_id=task_id, status=status):
        flash('Task status updated successfully', 'success')
    else:
        flash('Failed to update task status', 'error')
    
    return redirect(url_for('tasks_route'))

@app.route("/tasks/delete", methods=['POST'])
@login_required
def delete_task_route():
    task_id = request.form.get('task_id')
    if delete_task(task_id=task_id):
        flash('Task deleted successfully', 'success')
    else:
        flash('Failed to delete task', 'error')
    
    return redirect(url_for('tasks_route'))

@app.route("/mis-export", methods=['GET', 'POST'])
@login_required
def mis_export_route():
    logger.info("Starting MIS Export route")
    try:
        # Check user role
        user_role = session.get('user_role')
        logger.info(f"User role: {user_role}")
        
        if user_role not in [UserRole.ADMIN, UserRole.MANAGER]:
            logger.warning("Permission denied - unauthorized role")
            if request.method == 'POST':
                return jsonify({'success': False, 'message': 'Permission denied'}), 403
            flash('Permission denied', 'error')
            return redirect(url_for('dashboard_route'))
        
        # Get current user
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        logger.info(f"Processing MIS Export for user: {user_email}")
        
        if request.method == 'POST':
            logger.info("Processing POST request for MIS Export")
            from datetime import datetime, timedelta
            import pandas as pd
            import io
            
            # Get date range and project from form
            from_date = request.form.get('from_date')
            to_date = request.form.get('to_date')
            project_ids = request.form.get('project_ids')
            # Convert project_ids to a list and remove any empty strings
            project_ids_list = [pid for pid in project_ids.split(',') if pid.strip()] if project_ids else []
            logger.info(f"Date range requested: {from_date} to {to_date}, Project IDs: {project_ids_list}")
            
            # Validate dates
            try:
                from_date = datetime.strptime(from_date, '%Y-%m-%d').date()
                to_date = datetime.strptime(to_date, '%Y-%m-%d').date()
            except ValueError as e:
                logger.error(f"Invalid date format: {str(e)}")
                # POST is an AJAX/fetch call expecting a file; return JSON so the
                # front end can show the message instead of saving HTML as .xlsx
                return jsonify({'success': False, 'message': 'Invalid date format'}), 400

            # Validate date range
            if from_date > to_date:
                logger.error("Invalid date range: from_date is after to_date")
                return jsonify({'success': False,
                                'message': 'From date must be before or equal to To date'}), 400
            
            # Get reportees based on user role - ONLY ACTIVE USERS
            logger.info("Fetching reportees")
            if user_role == UserRole.ADMIN:
                reportees = User.query.filter(User.is_active == True).all()
                logger.info(f"Admin user - fetched all {len(reportees)} active users")
            else:
                # Get direct reportees - ONLY ACTIVE USERS
                direct_reportees = User.query.filter(
                    User.managers.any(id=user['id']),
                    User.is_active == True
                ).all()
                logger.info(f"Found {len(direct_reportees)} active direct reportees")
                
                # Get indirect reportees - ONLY ACTIVE USERS
                indirect_reportees = []
                for reportee in direct_reportees:
                    indirect = User.query.filter(
                        User.managers.any(id=reportee.id),
                        User.is_active == True
                    ).all()
                    indirect_reportees.extend(indirect)
                logger.info(f"Found {len(indirect_reportees)} active indirect reportees")
                
                # Combine and remove duplicates
                reportees = list(set(direct_reportees + indirect_reportees))
                logger.info(f"Total unique active reportees: {len(reportees)}")
            
            # Fetch time entries for reportees with project filter
            logger.info("Fetching time entries")
            query = TimeEntry.query.filter(
                TimeEntry.user_id.in_([r.id for r in reportees]),
                TimeEntry.date >= from_date,
                TimeEntry.date <= to_date,
                TimeEntry.is_active == True
            )
            
            # Add project filter if project_id is provided
            if project_ids_list:
                query = query.join(TimeEntry.task).filter(Task.project_id.in_(project_ids_list))
            
            time_entries = query.all()
            logger.info(f"Found {len(time_entries)} time entries")
            
            # Check if there are any entries before proceeding
            if not time_entries:
                # No data to put in a spreadsheet. Return JSON (not HTML) so the
                # fetch front end shows the message instead of downloading a
                # corrupt "export.xlsx" that is really an HTML page.
                return jsonify({
                    'success': False,
                    'message': 'No time entries found for the selected date range and project(s)'
                }), 404
            
            # Prepare data for export
            export_data = []
            for entry in time_entries:
                # task is normally always present (NOT NULL FK), but some tasks
                # are not linked to a project (task.project_id IS NULL), so
                # entry.task.project can be None. Guard both so one orphan row
                # cannot crash the whole export.
                task = entry.task
                project = task.project if task else None
                export_data.append({
                    'User ID': entry.user.id,
                    'User Name': entry.user.user_name or entry.user.email,
                    'User Email': entry.user.email,
                    'Task Name': task.name if task else 'N/A',
                    'Project Name': project.name if project else 'No project',
                    'Date': entry.date,
                    'Hours': entry.hours,
                    'Comments': entry.comments or '',
                    'Status': entry.status,
                    'Billable': 'Yes' if (task and task.is_billable) else 'No'
                })
            
            # Create DataFrame
            logger.info("Creating Excel file")
            df = pd.DataFrame(export_data)
            
            # Generate filename with manager name and export timestamp
            export_timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
            manager_name = (user.get('user_name') or '').replace(' ', '_') if user.get('user_name') else user.get('email', '').split('@')[0]
            
            # Format project information based on selection
            if not project_ids_list:  # All projects
                project_suffix = "_all_projects"
            elif len(project_ids_list) == 1:  # Single project
                project = Project.query.filter(
                    Project.id == project_ids_list[0],
                    Project.is_active == True
                ).first()
                project_name = project.name.replace(' ', '_') if project else 'unknown_project'
                project_suffix = f"_project_{project_name}"
            else:  # Multiple projects
                project_count = len(project_ids_list)
                project_suffix = f"_multiple_projects_{project_count}"
            
            filename = f"MIS_{from_date.strftime('%Y-%m-%d')}_to_{to_date.strftime('%Y-%m-%d')}_{manager_name}{project_suffix}_{export_timestamp}.xlsx"
            
            # Create in-memory file
            buffer = io.BytesIO()
            df.to_excel(buffer, index=False, engine='openpyxl')
            buffer.seek(0)
            
            logger.info(f"Excel file created: {filename} with {len(time_entries)} entries")
            
            # Create response with proper headers
            response = make_response(send_file(
                buffer, 
                download_name=filename, 
                as_attachment=True,
                mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            ))
            
            # Set custom headers
            response.headers['X-Entry-Count'] = str(len(time_entries))
            # response.headers['Content-Disposition'] = f'attachment; filename="{filename}"'
            
            return response
            
        logger.info("Processing GET request for MIS Export")
        # Default to last month's dates for GET request
        from datetime import datetime, timedelta
        default_from_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
        default_to_date = datetime.now().strftime('%Y-%m-%d')
        
        # Get all active projects for the dropdown
        projects = Project.query.filter(Project.is_active == True).all()

        return render_template("mis_export.html",
                              with_sidebar=True,
                              default_from_date=default_from_date,
                              default_to_date=default_to_date,
                              projects=projects)
                              
    except Exception as e:
        logger.error(f"Error in MIS Export route: {str(e)}")
        logger.exception("Full traceback:")
        # POST is the fetch download call: return JSON so the client detects the
        # failure. GET is a normal page load, so keep the HTML redirect.
        if request.method == 'POST':
            return jsonify({'success': False,
                            'message': 'An error occurred while processing the request'}), 500
        flash('An error occurred while processing the request', 'error')
        return redirect(url_for('dashboard_route'))

@app.route("/tasks/<task_id>/assignees", methods=['GET'])
@login_required
def get_task_assignees_route(task_id):
    task = Task.query.get(task_id)
    if not task:
        return jsonify({'success': False, 'error': 'Task not found'})
    
    assignees_data = [{'id': a.id, 'email': a.email} for a in task.assignees]
    return jsonify({
        'success': True,
        'task': {
            'id': task.id,
            'name': task.name,
            'assignees': assignees_data
        }
    })

@app.route("/tasks/update-assignees", methods=['POST'])
@login_required
def update_task_assignees_route():
    if session.get('user_role') not in ['admin', 'manager']:
        return jsonify({'success': False, 'error': 'Permission denied'})
    
    task_id = request.form.get('task_id')
    add_assignee = request.form.get('add_assignee')
    remove_assignee = request.form.get('remove_assignee')
    
    try:
        task = Task.query.get(task_id)
        if not task:
            return jsonify({'success': False, 'error': 'Task not found'})
        
        if add_assignee:
            update_task(task_id=task_id, assignee_ids=[add_assignee], add_assignees=True)
        elif remove_assignee:
            update_task(task_id=task_id, assignee_ids=[remove_assignee], remove_assignees=True)
        
        # Generate HTML for assignee list
        assignee_list_html = ''
        for assignee in task.assignees:
            assignee_list_html += f'''
                <li class="list-group-item d-flex justify-content-between align-items-center">
                    {assignee.email}
                    <button type="button" onclick="removeAssignee('{task_id}', '{assignee.id}')" class="btn btn-sm btn-danger">
                        <i class="fas fa-times"></i>
                    </button>
                </li>
            '''
        
        # Generate HTML for available users dropdown
        available_users = User.query.filter(~User.id.in_([a.id for a in task.assignees])).all()
        available_users_html = '<option value="">Select User</option>'
        for user in available_users:
            available_users_html += f'<option value="{user.id}">{user.email}</option>'
        
        return jsonify({
            'success': True,
            'assignee_count': len(task.assignees),
            'assignee_list': assignee_list_html,
            'available_users': available_users_html
        })
        
    except Exception as e:
        logger.error(f"Error updating task assignees: {str(e)}")
        return jsonify({'success': False, 'error': 'Internal server error'})

@app.route("/users/update-manager", methods=['POST'])
@admin_required
def update_user_manager_route():
    logger.info(f"Received update manager request: {request.form}")  # Log the incoming form data
    
    user_id = request.form.get('user_id')
    manager_id = request.form.get('manager_id')
    action = request.form.get('action', 'update')  # 'add' or 'remove' or 'update'
    
    logger.info(f"Updating manager for user {user_id} with action {action}")
    
    try:
        manager_update_result = update_user_manager(user_id, manager_id, action)
        
        if manager_update_result:
            logger.info(f"Manager updated successfully for user {user_id}")
            return jsonify({'success': True})
        else:
            logger.error(f"Failed to update manager for user {user_id}")
            return jsonify({'success': False, 'error': 'Failed to update manager'})
    
    except Exception as e:
        logger.error(f"Error in update manager route: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})

@app.route("/time-entries/delete", methods=['POST'])
@login_required
def delete_time_entry_route():
    try:
        entry_id = request.form.get('entry_id')
        if not entry_id:
            logger.error('No entry ID provided for deletion')
            return jsonify({'success': False, 'error': 'Entry ID is required'})
        
        # Get user from session
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        if not user:
            logger.error('User not found when attempting to delete time entry')
            return jsonify({'success': False, 'error': 'User not found'})
        
        # Delete the time entry
        result = delete_time_entry(entry_id, user['id'])
        logger.info(f'Delete time entry result: {result}')
        
        if result:
            return jsonify({'success': True})
        return jsonify({'success': False, 'error': 'Failed to delete time entry'})
    except Exception as e:
        logger.error(f"Error deleting time entry: {str(e)}")
        return jsonify({'success': False, 'error': 'An error occurred while deleting the time entry'})

@app.route("/time-entries/submit", methods=['POST'])
@login_required
def submit_time_entry_route():
    try:
        entry_id = request.form.get('entry_id')
        if not entry_id:
            return jsonify({'success': False, 'error': 'Entry ID is required'})
        
        # Get user from session
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        if not user:
            return jsonify({'success': False, 'error': 'User not found'})
        
        # Update the time entry status to submitted
        if update_time_entry_status(entry_id, TimeEntryStatus.SUBMITTED):
            return jsonify({'success': True})
        return jsonify({'success': False, 'error': 'Failed to submit time entry'})
    except Exception as e:
        logger.error(f"Error submitting time entry: {str(e)}")
        return jsonify({'success': False, 'error': 'An error occurred while submitting the time entry'})

@app.route("/time-entries")
@login_required
def time_entries_route():
    # Check if a specific date is provided in the query parameters
    date_param = request.args.get('date')
    logger.info(f"Time entries route accessed with date parameter: {date_param}")
    
    try:
        if date_param:
            current_date = datetime.strptime(date_param, '%Y-%m-%d').date()
            logger.info(f"Using provided date: {current_date}")
        else:
            current_date = datetime.now().date()
            logger.info(f"No date provided, using current date: {current_date}")
    except ValueError as e:
        logger.error(f"Invalid date format: {date_param}. Error: {str(e)}")
        current_date = datetime.now().date()
    
    # Get user from session using email
    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)
    
    if not user:
        logger.error(f"User not found for email: {user_email}")
        flash('User not found', 'error')
        return redirect(url_for('login_route'))
    
    user_id = user['id']
    logger.info(f"Processing time entries for user ID: {user_id}")
    
    entries = get_user_time_entries(user_id, current_date.strftime('%Y-%m-%d'))
    total_hours = get_total_hours(user_id, current_date.strftime('%Y-%m-%d'))
    tasks = get_available_tasks_for_date(user_id, current_date.strftime('%Y-%m-%d'))
    logger.info(f"Retrieved {len(tasks) if tasks else 0} available tasks for user {user_id}")
    
    return render_template("time_entries.html", 
                         with_sidebar=True,
                         current_date=current_date,
                         entries=entries,
                         total_hours=total_hours,
                         tasks=tasks,
                         week_hours=get_week_hours(user_id, current_date),
                         selected_date=current_date.strftime('%Y-%m-%d'))  # Add this line

def _excel_safe(value):
    """Neutralise spreadsheet formula injection (CWE-1236).

    A cell whose text starts with = + - @ (or a leading tab / carriage return)
    is run as a formula when the file is opened in Excel or Sheets, so a comment
    like =HYPERLINK(...) or a DDE payload typed by one user would execute for
    whoever opens the export. Prefixing such a value with a single quote makes
    the spreadsheet keep it as literal text; the quote itself is not shown.
    """
    if isinstance(value, str) and value and value[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + value
    return value


@app.route("/time-entries/export")
@login_required
def time_entries_export_route():
    """Download the signed-in user's own time entries for a date range as Excel.

    Employees needed their entries for a review period and the team was running
    a SQL query per person by hand. This is the self-service version: it only
    ever exports the logged-in user's rows -- the user id comes from the
    session, never from the request -- so nobody can pull anyone else's data.
    """
    import pandas as pd
    import io

    from_raw = request.args.get('from', '')
    to_raw = request.args.get('to', '')
    try:
        from_date = datetime.strptime(from_raw, '%Y-%m-%d').date()
        to_date = datetime.strptime(to_raw, '%Y-%m-%d').date()
    except ValueError:
        flash('Please choose a valid from and to date.', 'error')
        return redirect(url_for('time_entries_route'))

    if from_date > to_date:
        flash('The "from" date must be on or before the "to" date.', 'error')
        return redirect(url_for('time_entries_route'))

    user = get_user_by_email(session['user']['user_email'])
    if not user:
        flash('User not found', 'error')
        return redirect(url_for('login_route'))
    user_id = user['id']

    entries = (
        TimeEntry.query
        # Eager-load the task and its project in one query. Touching
        # entry.task and task.project per row otherwise fires two extra
        # queries for every entry (the N+1 pattern) -- ~95 for a quarter.
        .options(joinedload(TimeEntry.task).joinedload(Task.project))
        .filter(
            TimeEntry.user_id == user_id,
            TimeEntry.is_active == True,
            TimeEntry.date >= from_date,
            TimeEntry.date <= to_date,
        )
        .order_by(TimeEntry.date.asc(), TimeEntry.created_at.asc())
        .all()
    )

    # An empty export is almost always a wrong range rather than a real result,
    # so say so instead of handing back a file with only headers.
    if not entries:
        flash('No time entries found between %s and %s.'
              % (from_date.strftime('%Y-%m-%d'), to_date.strftime('%Y-%m-%d')),
              'info')
        return redirect(url_for('time_entries_route',
                                date=to_date.strftime('%Y-%m-%d')))

    try:
        rows = []
        for entry in entries:
            task = entry.task
            project = task.project if (task and getattr(task, 'project_id', None)) else None
            rows.append({
                'Date': entry.date.strftime('%Y-%m-%d') if entry.date else '',
                # Project, Task and Comments can all hold user-entered text, so
                # every one is passed through the formula-injection guard.
                'Project': _excel_safe(project.name if project else ''),
                'Task': _excel_safe(task.name if task else ''),
                'Comments': _excel_safe(entry.comments or ''),
                'Hours': entry.hours,
                'Status': (entry.status or '').capitalize(),
            })

        df = pd.DataFrame(rows, columns=['Date', 'Project', 'Task', 'Comments', 'Hours', 'Status'])
        buffer = io.BytesIO()
        df.to_excel(buffer, index=False, engine='openpyxl', sheet_name='Time Entries')
        buffer.seek(0)
    except Exception:
        logger.exception("Failed to build time-entries export for user %s", user_id)
        flash('Could not generate the export. Please try again.', 'error')
        return redirect(url_for('time_entries_route'))

    who = (user.get('user_name') or user.get('email', 'me').split('@')[0]).replace(' ', '_')
    filename = 'time_entries_%s_%s_to_%s.xlsx' % (
        who, from_date.strftime('%Y-%m-%d'), to_date.strftime('%Y-%m-%d'))

    response = make_response(send_file(
        buffer,
        download_name=filename,
        as_attachment=True,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    ))
    response.headers['X-Entry-Count'] = str(len(rows))
    return response


@app.route("/time-entries/list/<date>")
@login_required
def list_time_entries_route(date):
    # Get user from session using email
    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)
    
    if not user:
        logger.error(f"User not found for email: {user_email}")
        flash('User not found', 'error')
        return redirect(url_for('login_route'))
    
    user_id = user['id']
    fetch_for_date = datetime.strptime(date, '%Y-%m-%d').date()
    entries = get_user_time_entries(user_id, fetch_for_date.strftime('%Y-%m-%d'))
    total_hours = get_total_hours(user_id, fetch_for_date.strftime('%Y-%m-%d'))
    tasks = get_available_tasks_for_date(user_id, fetch_for_date.strftime('%Y-%m-%d'))
    
    entries_html = render_template("_time_entries_list.html", entries=entries)
    
    # Fix the tasks data to handle general tasks
    tasks_data = []
    for task in tasks:
        task_data = {
            'id': task.id, 
            'name': task.name, 
            'project_name': task.project.name if task.project else 'General Task'
        }
        tasks_data.append(task_data)
    
    return jsonify({
        'success': True,
        'entries_html': entries_html,
        'total_hours': total_hours,
        'week_hours': get_week_hours(user_id, fetch_for_date),
        'tasks': [{'id': task.id, 'name': task.name, 'project_name': task.project.name if task.project else 'General', 'task_type': task.task_type} for task in tasks]
    })

@app.route("/tasks/without-entries")
def without_entries_tasks_route():
    if 'user' in session:
        user = get_user_by_email(session['user']['user_email'])
        if user:
            date_param = request.args.get('date')
            task_type_filter = request.args.get('task_type')
            project_filter = request.args.get('project_id')
            
            if date_param:
                # Get tasks without time entries for the specific date
                tasks = get_available_tasks_for_date(user['id'], date_param, task_type_filter, project_filter)
            else:
                # Fallback to all assigned tasks if no date provided
                tasks = get_user_tasks(user['id'])
                
                # Apply filters to fallback tasks
                if task_type_filter:
                    tasks = [task for task in tasks if task.task_type == task_type_filter]
                if project_filter:
                    if project_filter == 'none':
                        tasks = [task for task in tasks if task.project_id is None]
                    else:
                        tasks = [task for task in tasks if task.project_id == int(project_filter)]
            
            tasks_data = [{'id': task.id, 'name': task.name, 'project_name': task.project.name if task.project else 'General', 'task_type': task.task_type, 'project_id': task.project_id} for task in tasks]
            return jsonify({'tasks': tasks_data})
    return jsonify({'tasks': []})  

@app.route("/user/accessible-projects")
@login_required
def get_user_accessible_projects():
    """Get projects that user has access to for filtering purposes"""
    if 'user' in session:
        user = get_user_by_email(session['user']['user_email'])
        if user:
            from models.models import User
            user_obj = User.query.get(user['id'])
            if user_obj:
                projects = []

                # Only active (non-soft-deleted) projects are eligible for time entry
                member_projects = user_obj.member_projects.filter_by(is_active=True)
                manager_projects = user_obj.projects.filter_by(is_active=True)

                # Add projects where user is a member
                for project in member_projects:
                    projects.append({'id': project.id, 'name': project.name})

                # Add projects where user is a manager
                for project in manager_projects:
                    projects.append({'id': project.id, 'name': project.name})
                
                # Remove duplicates
                unique_projects = []
                seen_ids = set()
                for project in projects:
                    if project['id'] not in seen_ids:
                        unique_projects.append(project)
                        seen_ids.add(project['id'])
                
                return jsonify({'projects': unique_projects})
    return jsonify({'projects': []})

@app.route("/tasks/assigned")
def assigned_tasks_route():
    if 'user' in session:
        user = get_user_by_email(session['user']['user_email'])
        if user:
            date_param = request.args.get('date')
            if date_param:
                # Get tasks without time entries for the specific date
                tasks = get_available_tasks_for_date(user['id'], date_param)
            else:
                # Fallback to all assigned tasks if no date provided
                tasks = get_user_tasks(user['id'])
            
            tasks_data = [{'id': task.id, 'name': task.name, 'project_name': task.project.name if task.project else 'General', 'task_type': task.task_type} for task in tasks]
            return jsonify({'tasks': tasks_data})
    return jsonify({'tasks': []})

@app.route("/time-entries/create", methods=['POST'])
@login_required
def create_time_entry_route():
    try:
        # Get user from session using email
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        
        if not user:
            logger.error(f"User not found for email: {user_email}")
            return jsonify({'success': False, 'error': 'User not found'})
        
        user_id = user['id']
        task_id = request.form.get('task_id')
        date = request.form.get('date')
        hours = request.form.get('hours')
        comments = request.form.get('comments')
        entry_id = request.form.get('entry_id')
        
        # Validate inputs
        if not all([task_id, date, hours]):
            return jsonify({'success': False, 'error': 'Missing required fields'})
        
        # Check if date is not in future
        entry_date = datetime.strptime(date, '%Y-%m-%d').date()
        if entry_date > datetime.now().date():
            return jsonify({'success': False, 'error': 'Cannot log time for future dates'})
        
        # Create or update time entry
        entry = create_or_update_time_entry(
            entry_id=entry_id,
            user_id=user_id,
            task_id=task_id,
            date=date,
            hours=hours,
            comments=comments
        )
        
        if entry:
            logger.info(f"Successfully created/updated time entry for user {user_id}")
            return jsonify({'success': True})
        
        logger.error(f"Failed to create/update time entry for user {user_id}")
        return jsonify({'success': False, 'error': 'Failed to create/update time entry'})
    except Exception as e:
        logger.error(f"Error creating/updating time entry: {str(e)}")
        return jsonify({'success': False, 'error': 'An error occurred'})

@app.route("/manager/sync-review/update-status", methods=['POST'])
@login_required
def update_time_entry_status_route():
    if session.get('user_role') not in [UserRole.ADMIN, UserRole.MANAGER]:
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        data = request.get_json()
        entry_id = data.get('entry_id')
        new_status = data.get('new_status')
        print("updating status", entry_id, new_status)
        
        if not entry_id or not new_status:
            return jsonify({'success': False, 'error': 'Missing required fields'})
        
        # Get user from session
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        
        if not user:
            return jsonify({'success': False, 'error': 'User not found'})
        
        # Update the time entry status
        from database_operations.time_entry_operations import update_time_entry_status
        
        success = update_time_entry_status(entry_id, new_status)
        
        if success:
            logger.info(f"Time entry {entry_id} status updated to {new_status} by {user_email}")
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Failed to update time entry status'})
            
    except Exception as e:
        logger.error(f"Error updating time entry status: {str(e)}")
        return jsonify({'success': False, 'error': 'Internal server error'}), 500
# --- Responsibility Module Routes ---

@app.route("/responsibility")
@login_required
def responsibility_route():
    try:
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        role = session.get('user_role')
        
        # We'll pass the users list for the create modal
        users_raw = User.query.filter_by(is_active=True).all()
        users = [{'id': u.id, 'user_name': u.user_name, 'email': u.email} for u in users_raw]
        
        return render_template("responsibility.html", 
                               with_sidebar=True,
                               users=users,
                               current_user_id=user['id'],
                               ResponsibilityStatus=ResponsibilityStatus,
                               ResponsibilityPriority=ResponsibilityPriority,
                               ResponsibilityType=ResponsibilityType,
                               ResponsibilityVisibility=ResponsibilityVisibility)
    except Exception as e:
        logger.error(f"Error rendering responsibility page: {str(e)}")
        flash("An error occurred while loading responsibilities.", "error")
        return redirect(url_for('dashboard_route'))

@app.route("/responsibility/all")
@login_required
def get_all_responsibilities_json():
    try:
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        role = session.get('user_role')

        search_query = request.args.get('search', '').lower()

        all_responsibilities = get_responsibilities(user['id'], role)
        # Get combinatorial filters
        assignment_filter = request.args.get('assignment', 'both')
        status_filter = request.args.get('status', 'all')
        priority_filter = request.args.get('priority', 'all')
        type_filter = request.args.get('type', 'all')
        
        pinned_data = get_pinned_data(user['id']) # {resp_id: pinned_at}
        
        # Apply Logic for filtering
        filtered = []
        for r in all_responsibilities:
            # 1. Assignment Filter
            match_assign = False
            if assignment_filter == 'both':
                match_assign = True
            elif assignment_filter == 'by_me':
                match_assign = (r.created_by == user['id'])
            elif assignment_filter == 'to_me':
                is_assignee = any(a.user_id == user['id'] for a in r.assignees)
                # Edge case: If creator is also assignee, show only in "Assigned by Me"
                match_assign = (is_assignee and r.created_by != user['id'])
            
            if not match_assign: continue

            # 2. Status Filter
            overdue = is_overdue(r)
            match_status = False
            if status_filter == 'all':
                match_status = True
            elif status_filter == 'overdue':
                match_status = overdue
            elif status_filter == 'completed':
                match_status = (r.status == ResponsibilityStatus.COMPLETED)
            elif status_filter == 'pending':
                match_status = (r.status == ResponsibilityStatus.PENDING and not overdue)
            elif status_filter == 'active':
                match_status = (r.status == ResponsibilityStatus.ACTIVE and not overdue)
            elif status_filter == 'recurring':
                match_status = (r.task_type == ResponsibilityType.RECURRING)
            
            if not match_status: continue

            # 3. Priority Filter
            match_priority = False
            if priority_filter == 'all':
                match_priority = True
            else:
                match_priority = (r.priority.lower() == priority_filter.lower())
            
            if not match_priority: continue

            # 4. Type Filter
            match_type = False
            if type_filter == 'all':
                match_type = True
            elif type_filter == 'one-time':
                match_type = (r.task_type == ResponsibilityType.ONE_TIME)
            elif type_filter == 'recurring':
                match_type = (r.task_type == ResponsibilityType.RECURRING)
            
            if not match_type: continue
                
            # 5. Search Filter (Applied on top)
            if search_query and not (search_query in r.title.lower() or (r.description and search_query in r.description.lower())):
                continue
                
            filtered.append(r)

        # Sorting logic: Pinned first (sorted by pinned_at DESC), then regular (sorted by created_at DESC)
        def sort_key(resp):
            pinned_at = pinned_data.get(resp.id)
            if pinned_at:
                # Pinned items come first. Use a high priority (0) and then pinned_at.
                # Since we want DESC, and Python sorts ASC, we use -timestamp or similar trick.
                # Or just use multiple keys.
                return (0, -pinned_at.timestamp())
            else:
                # Regular items come later. Priority (1) and then created_at.
                return (1, -resp.created_at.timestamp() if resp.created_at else 0)

        filtered.sort(key=sort_key)

        pinned_ids = list(pinned_data.keys())

        return jsonify({
            'success': True,
            'responsibilities': [{
                'id': r.id,
                'title': r.title,
                'description': r.description,
                'status': r.status,
                'priority': r.priority,
                'task_type': r.task_type,
                'recurrence_type': r.recurrence_type,
                'recurrence_day': r.recurrence_day,
                'visibility': r.visibility,
                'due_date': r.due_date.strftime('%Y-%m-%d') if r.due_date else None,
                'due_time': r.due_time.strftime('%H:%M') if r.due_time else None,
                'is_overdue': is_overdue(r),
                'completed_late': r.completed_late,
                'is_pinned': r.id in pinned_ids,
                'created_by_id': r.created_by,
                'created_by_name': r.creator.user_name or r.creator.email,
                'assignees': [{
                    'user_id': a.user_id,
                    'user_name': a.user.user_name or a.user.email,
                    'status': a.status
                } for a in r.assignees]
            } for r in filtered]
        })
    except Exception as e:
        logger.error(f"Error in get_all_responsibilities_json: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route("/responsibility/<int:resp_id>")
@login_required
def get_responsibility_json(resp_id):
    try:
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        
        resp = get_responsibility_by_id(resp_id)
        if not resp or not resp.is_active:
            return jsonify({'success': False, 'error': 'Responsibility not found'}), 404
            
        pinned_ids = get_pinned_ids(user['id'])

        return jsonify({
            'success': True,
            'responsibility': {
                'id': resp.id,
                'title': resp.title,
                'description': resp.description,
                'status': resp.status,
                'priority': resp.priority,
                'task_type': resp.task_type,
                'recurrence_type': resp.recurrence_type,
                'recurrence_day': resp.recurrence_day,
                'visibility': resp.visibility,
                'due_date': resp.due_date.strftime('%Y-%m-%d') if resp.due_date else None,
                'due_time': resp.due_time.strftime('%H:%M') if resp.due_time else None,
                'is_overdue': is_overdue(resp),
                'completed_late': resp.completed_late,
                'is_pinned': resp.id in pinned_ids,
                'created_by_id': resp.created_by,
                'created_by_name': resp.creator.user_name or resp.creator.email,
                'assignees': [{
                    'user_id': a.user_id,
                    'user_name': a.user.user_name or a.user.email,
                    'status': a.status
                } for a in resp.assignees],
                'activities': [{
                    'user_name': act.user.user_name or act.user.email,
                    'action': act.action,
                    'from_status': act.from_status,
                    'to_status': act.to_status,
                    'timestamp': act.created_at.strftime('%Y-%m-%d %H:%M')
                } for act in resp.activities]
            }
        })
    except Exception as e:
        logger.error(f"Error in get_responsibility_json: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route("/responsibility/pin", methods=['POST'])
@login_required
def pin_responsibility_route():
    try:
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        data = request.get_json()
        resp_id = data.get('responsibility_id')
        
        result = toggle_pin_responsibility(user['id'], resp_id)
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route("/responsibility/create", methods=['POST'])
@login_required
def create_responsibility_route():
    try:
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        
        title = request.form.get('title')
        description = request.form.get('description')
        priority = request.form.get('priority')
        task_type = request.form.get('task_type')
        visibility = 'Private'  # Force Private
        due_date = request.form.get('due_date')
        assignee_ids = request.form.getlist('assignees')
        
        recurrence_type = request.form.get('recurrence_type') if task_type == 'Recurring' else None
        recurrence_day = request.form.get('recurrence_day') if recurrence_type in ['Monthly', 'Quarterly'] else None
        
        if recurrence_day:
            recurrence_day = int(recurrence_day)
        
        assignee_ids = [int(uid) for uid in assignee_ids]
        
        resp = create_responsibility(
            title=title,
            created_by=user['id'],
            description=description,
            priority=priority,
            task_type=task_type,
            visibility=visibility,
            due_date=due_date,
            assignee_ids=assignee_ids,
            recurrence_type=recurrence_type,
            recurrence_day=recurrence_day
        )
        
        if resp:
            flash("Responsibility created successfully!", "success")
        else:
            flash("Failed to create responsibility.", "error")
            
        return redirect(url_for('responsibility_route'))
    except Exception as e:
        logger.error(f"Error in create_responsibility_route: {str(e)}")
        flash("Internal server error.", "error")
        return redirect(url_for('responsibility_route'))

@app.route("/responsibility/<int:resp_id>/edit", methods=['PUT'])
@login_required
def update_responsibility_route(resp_id):
    try:
        data = request.get_json()
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        user_role = session.get('user_role')

        title = data.get('title', '').strip()
        if not title:
            return jsonify({'success': False, 'error': 'Title is required'}), 400

        description = data.get('description', '').strip()
        priority = data.get('priority')
        task_type = data.get('task_type')
        assignee_ids = [int(uid) for uid in data.get('assignee_ids', [])]
        recurrence_type = data.get('recurrence_type') if task_type == 'Recurring' else None
        recurrence_day = data.get('recurrence_day') if recurrence_type in ['Monthly', 'Quarterly'] else None

        success, error = update_responsibility(
            responsibility_id=resp_id,
            user_id=user['id'],
            user_role=user_role,
            title=title,
            description=description,
            priority=priority,
            assignee_ids=assignee_ids,
            task_type=task_type,
            recurrence_type=recurrence_type,
            recurrence_day=recurrence_day
        )

        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': error or 'Update failed'}), 400
    except Exception as e:
        logger.error(f"Error in update_responsibility_route: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route("/responsibility/update-status", methods=['PUT'])
@login_required
def update_responsibility_status_route():
    try:
        data = request.get_json()
        resp_id = data.get('id')
        new_status = data.get('status')
        
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        user_role = session.get('user_role')
        
        success = update_responsibility_status(resp_id, user['id'], new_status, user_role=user_role)
        
        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Failed to update status. Check permissions.'})
    except Exception as e:
        logger.error(f"Error in update_responsibility_status_route: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route("/responsibility/update-due-date", methods=['PUT'])
@login_required
def update_responsibility_due_date_route():
    try:
        data = request.get_json()
        resp_id = data.get('id')
        new_due_date = data.get('due_date')
        
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        user_role = session.get('user_role')
        
        success = update_responsibility_due_date(resp_id, user['id'], new_due_date, user_role=user_role)
        
        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Failed to update due date. Check permissions.'})
    except Exception as e:
        logger.error(f"Error in update_responsibility_due_date_route: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route("/responsibility/stop-recurrence", methods=['POST'])
@login_required
def stop_responsibility_recurrence_route():
    try:
        data = request.get_json()
        resp_id = data.get('id')
        
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        user_role = session.get('user_role')
        
        success = stop_responsibility_recurrence(resp_id, user['id'], user_role=user_role)
        
        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Failed to stop recurrence. Check permissions.'})
    except Exception as e:
        logger.error(f"Error in stop_responsibility_recurrence_route: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route("/responsibility/update-recurrence", methods=['PUT'])
@login_required
def update_responsibility_recurrence_route():
    try:
        data = request.get_json()
        resp_id = data.get('id')
        recurrence_type = data.get('recurrence_type')
        recurrence_day = data.get('recurrence_day')
        
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        user_role = session.get('user_role')
        
        success = update_responsibility_recurrence(resp_id, user['id'], recurrence_type, recurrence_day, user_role=user_role)
        
        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Failed to update recurrence. Check permissions.'})
    except Exception as e:
        logger.error(f"Error in update_responsibility_recurrence_route: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route("/responsibility/<int:resp_id>", methods=['DELETE'])
@login_required
def delete_responsibility_route(resp_id):
    try:
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        user_role = session.get('user_role')

        success = delete_responsibility(resp_id, user['id'], user_role=user_role)
        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Failed to block responsibility. Only the creator or admin can block.'})
    except Exception as e:
        logger.error(f"Error in delete_responsibility_route: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route("/responsibility/comment", methods=['POST'])
@login_required
def add_responsibility_comment_route():
    try:
        data = request.get_json()
        resp_id = data.get('responsibility_id')
        comment_text = data.get('comment')
        
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        
        comment = add_responsibility_comment(resp_id, user['id'], comment_text)
        
        if comment:
            return jsonify({
                'success': True,
                'message': 'Comment added successfully',
                'comment': {
                    'user_name': user.get('user_name') or user['email'],
                    'comment': comment.comment,
                    'created_at': comment.created_at.strftime('%Y-%m-%d %H:%M')
                }
            }), 200
        else:
            return jsonify({'success': False, 'error': 'Failed to add comment'}), 400
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception as e:
        logger.error(f"Error in add_responsibility_comment_route: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route("/responsibility/<int:resp_id>/comments", methods=['GET'])
@login_required
def get_responsibility_comments_route(resp_id):
    try:
        comments = get_responsibility_comments(resp_id)
        return jsonify({
            'success': True,
            'comments': [{
                'user_name': c.user.user_name or c.user.email,
                'comment': c.comment,
                'created_at': c.created_at.strftime('%Y-%m-%d %H:%M')
            } for c in comments]
        })
    except Exception as e:
        logger.error(f"Error fetching comments: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

# Notification Routes
@app.route("/notifications", methods=['GET'])
@login_required
def get_notifications_route():
    try:
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        notifications = get_user_notifications(user['id'])
        return jsonify({
            'success': True,
            'notifications': [{
                'id': n.id,
                'message': n.message,
                'reference_id': n.reference_id,
                'type': n.type,
                'is_read': n.is_read,
                'created_at': n.created_at.strftime('%Y-%m-%d %H:%M')
            } for n in notifications]
        })
    except Exception as e:
        logger.error(f"Error fetching notifications: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route("/notifications/unread-count", methods=['GET'])
@login_required
def get_unread_notifications_count_route():
    try:
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        count = get_unread_count(user['id'])
        return jsonify({'success': True, 'count': count})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route("/notifications/mark-as-read", methods=['POST'])
@login_required
def mark_notification_as_read_route():
    try:
        data = request.get_json()
        notification_id = data.get('id')
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        success = mark_as_read(notification_id, user['id'])
        return jsonify({'success': success})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route("/notifications/mark-all-as-read", methods=['POST'])
@login_required
def mark_all_notifications_as_read_route():
    try:
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        success = mark_all_as_read(user['id'])
        return jsonify({'success': success})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route("/notifications/<int:notification_id>", methods=['DELETE'])
@login_required
def delete_notification_route(notification_id):
    try:
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        success = delete_notification(notification_id, user['id'])
        return jsonify({'success': success})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ============================================================================
# Purchase Order routes (Phase 1)
# Admins manage POs globally; project managers can override/allocate only for
# projects they manage. Time-entry-level debit is enforced in time_entry_operations.
# ============================================================================

from datetime import datetime as _dt
from decimal import Decimal, InvalidOperation
from database_operations.po_operations import (
    create_purchase_order, get_purchase_order, list_purchase_orders,
    cancel_purchase_order, get_po_summary, assign_po_to_task,
)
from models.purchase_order import PurchaseOrder, PurchaseOrderStatus


def _manager_project_ids(user):
    """IDs of projects a manager owns. Admins return None (means 'all').

    Accepts the dict returned by get_user_by_email. Fetches the ORM User only
    when relationship access is needed.
    """
    role = user.get('role') if isinstance(user, dict) else getattr(user, 'role', None)
    if role == UserRole.ADMIN:
        return None
    if role == UserRole.MANAGER:
        uid = user['id'] if isinstance(user, dict) else user.id
        u = User.query.get(uid)
        if not u:
            return []
        return [p.id for p in u.projects.filter(Project.is_active == True).all()]
    return []


def admin_or_manager_required(f):
    """For HTML page routes -- redirects to /profile on failure."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get('user_role') not in ('admin', 'manager'):
            return redirect(url_for('profile_route'))
        return f(*args, **kwargs)
    return wrapper


def admin_or_manager_required_json(f):
    """For fetch()/AJAX JSON endpoints -- returns 403 JSON on failure instead
    of redirecting. A redirect response here gets silently followed by
    fetch() and returns the /profile page's HTML, which then fails to
    JSON-parse and rejects the promise -- since none of these callers attach
    a .catch(), the failure is swallowed and the UI is left in whatever state
    it was in before the fetch (e.g. a picker left visible with no options).
    """
    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get('user_role') not in ('admin', 'manager'):
            return jsonify({'success': False, 'error': 'Not authorized'}), 403
        return f(*args, **kwargs)
    return wrapper


@app.route("/purchase-orders")
@login_required
@admin_or_manager_required
def purchase_orders_route():
    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)
    visible_project_ids = _manager_project_ids(user)

    filter_project_id = request.args.get('project_id', type=int)
    filter_status = request.args.get('status', '').strip() or None

    if visible_project_ids is None:
        pos = list_purchase_orders(project_id=filter_project_id)
    else:
        seen = set()
        pos = []
        search_ids = [filter_project_id] if filter_project_id else visible_project_ids
        for pid in search_ids:
            for po in list_purchase_orders(project_id=pid):
                if po.id not in seen:
                    seen.add(po.id)
                    pos.append(po)

    if filter_status:
        pos = [po for po in pos if po.status == filter_status]

    summaries = [get_po_summary(po) for po in pos]
    summary_map = {s['id']: s for s in summaries}

    if user['role'] == UserRole.ADMIN:
        available_projects = Project.query.filter(Project.is_active == True).all()
    else:
        u = User.query.get(user['id'])
        available_projects = u.projects.filter(Project.is_active == True).all() if u else []

    # Build project list for filter dropdown — scoped the same way as the main list
    if visible_project_ids is None:
        all_visible_pos = list_purchase_orders()
    else:
        seen2: set[int] = set()
        all_visible_pos = []
        for pid in visible_project_ids:
            for po in list_purchase_orders(project_id=pid):
                if po.id not in seen2:
                    seen2.add(po.id)
                    all_visible_pos.append(po)
    filter_projects = {po.project for po in all_visible_pos if po.project_id and po.project}

    return render_template(
        "purchase_orders.html",
        with_sidebar=True,
        purchase_orders=pos,
        summary_map=summary_map,
        available_projects=available_projects,
        filter_projects=sorted(filter_projects, key=lambda p: p.name),
        filter_project_id=filter_project_id,
        filter_status=filter_status,
        current_user=user,
    )


@app.route("/purchase-orders/create", methods=['POST'])
@admin_or_manager_required
def create_purchase_order_route():
    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)
    actor_id = user['id'] if user else None
    try:
        po_number = request.form.get('po_number', '').strip()
        amount = Decimal(request.form.get('amount_total', '0'))
        valid_from = _dt.strptime(request.form.get('valid_from'), '%Y-%m-%d').date()
        valid_until_raw = request.form.get('valid_until', '').strip()
        valid_until = _dt.strptime(valid_until_raw, '%Y-%m-%d').date() if valid_until_raw else None
        description = request.form.get('description') or None
        currency = request.form.get('currency') or 'INR'
        project_id = request.form.get('project_id')
        project_id = int(project_id) if project_id else None
    except (ValueError, InvalidOperation, TypeError) as exc:
        flash(f'Invalid PO data: {exc}', 'error')
        return redirect(url_for('purchase_orders_route'))

    if not po_number or not project_id:
        flash('PO number and project are required', 'error')
        return redirect(url_for('purchase_orders_route'))

    po = create_purchase_order(
        po_number=po_number,
        amount_total=amount,
        valid_from=valid_from,
        valid_until=valid_until,
        created_by=actor_id,
        project_id=project_id,
        description=description,
        currency=currency,
    )
    if po:
        flash(f'PO {po_number} created', 'success')
    else:
        flash('Failed to create PO (duplicate number or invalid dates?)', 'error')
    return redirect(url_for('purchase_orders_route'))


@app.route("/purchase-orders/<int:po_id>")
@login_required
@admin_or_manager_required
def purchase_order_detail_route(po_id):
    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)
    po = get_purchase_order(po_id)
    if not po:
        flash('PO not found', 'error')
        return redirect(url_for('purchase_orders_route'))

    # Manager visibility: PO must belong to one of their projects.
    visible_project_ids = _manager_project_ids(user)
    if visible_project_ids is not None:
        if po.project_id not in visible_project_ids:
            flash('Not authorized to view this PO', 'error')
            return redirect(url_for('purchase_orders_route'))

    summary = get_po_summary(po)
    entries = (
        TimeEntry.query
        .filter(
            TimeEntry.po_id == po_id,
            TimeEntry.is_active == True,
            TimeEntry.date >= po.valid_from,
        )
        .order_by(TimeEntry.date.desc())
        .limit(200)
        .all()
    )
    tasks = po.tasks.filter_by(is_active=True).all() if po.tasks else []

    return render_template(
        "purchase_order_detail.html",
        with_sidebar=True,
        po=po,
        summary=summary,
        entries=entries,
        tasks=tasks,
        current_user=user,
    )


@app.route("/purchase-orders/<int:po_id>/cancel", methods=['POST'])
@admin_or_manager_required
def cancel_purchase_order_route(po_id):
    if cancel_purchase_order(po_id):
        flash('PO cancelled', 'success')
    else:
        flash('Failed to cancel PO', 'error')
    return redirect(url_for('purchase_order_detail_route', po_id=po_id))


@app.route("/api/projects/<int:project_id>/purchase-orders")
@login_required
def project_purchase_orders_api(project_id):
    """Return active POs for a project (used by task create/edit modal)."""
    pos = [
        po for po in list_purchase_orders(project_id=project_id)
        if po.status == PurchaseOrderStatus.ACTIVE
    ]
    return jsonify([{'id': po.id, 'po_number': po.po_number, 'description': po.description} for po in pos])


# ============================================================================
# TICKETS MODULE (Phase 1)
# Freshdesk sync + per-project round robin assignment. Visibility mirrors the
# purchase order pattern: managers see only their managed projects' tickets,
# admins see everything, employees see tickets for projects they belong to.
# ============================================================================

def _admin_or_manager_owns_ticket_project(user, ticket) -> bool:
    """True if an admin (always) or manager (only for projects they manage)
    has authority over this ticket. False for employees -- see
    _employee_can_access_ticket for the employee rule.
    """
    ids = _manager_project_ids(user)
    return ids is None or ticket.project_id in ids


def _employee_can_access_ticket(user_id, ticket) -> bool:
    """An employee may only act on a ticket assigned directly to them, or one
    they were explicitly added to as a co-developer -- project membership no
    longer grants ticket access (a project 'member' and a project 'support
    developer' are different rosters; see get_support_developers).
    """
    if ticket.assigned_user_id == user_id:
        return True
    return ticket.co_developers.filter_by(user_id=user_id, is_active=True).first() is not None


def _can_view_ticket(user, ticket) -> bool:
    """Admin: any ticket. Manager: tickets in projects they manage, OR a
    ticket personally assigned to them / they're a co-developer on -- e.g.
    they're only a support developer (not manager) on that ticket's project.
    Employee: assigned to them, or a co-developer."""
    role = user.get('role') if isinstance(user, dict) else getattr(user, 'role', None)
    if role == UserRole.ADMIN:
        return True
    uid = user['id'] if isinstance(user, dict) else user.id
    if role == UserRole.MANAGER:
        return _admin_or_manager_owns_ticket_project(user, ticket) or _employee_can_access_ticket(uid, ticket)
    return _employee_can_access_ticket(uid, ticket)


def _can_manage_co_developers(user, ticket) -> bool:
    """Admin: any ticket. Manager: tickets in projects they manage; otherwise
    (e.g. only a support developer there, not the manager) falls back to the
    plain-assignee rule below, same as anyone else who's the assignee.
    Employee: only a ticket assigned directly to them (co-developers
    themselves may not add/remove other co-developers -- only the primary
    assignee can)."""
    role = user.get('role') if isinstance(user, dict) else getattr(user, 'role', None)
    if role == UserRole.ADMIN:
        return True
    uid = user['id'] if isinstance(user, dict) else user.id
    if role == UserRole.MANAGER and _admin_or_manager_owns_ticket_project(user, ticket):
        return True
    return ticket.assigned_user_id == uid


@app.route("/tickets")
@login_required
def tickets_dashboard_route():
    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)

    filter_project_id = request.args.get('project_id', type=int)
    filter_status = request.args.get('status', '').strip() or None
    filter_priority = request.args.get('priority', '').strip() or None
    filter_assigned_user_id = request.args.get('assigned_user_id', type=int)
    filter_search = request.args.get('q', '').strip() or None
    page = request.args.get('page', 1, type=int)
    if page < 1:
        page = 1

    # personal_user_id ORs in "assigned to me" / "I'm a co-developer on it" --
    # this is what lets a manager see a ticket round-robin gave them on a
    # project they don't manage (e.g. they're only a support developer
    # there), not just tickets in projects they manage. For employees it
    # fully replaces project-based access.
    if user['role'] == UserRole.ADMIN:
        visible_project_ids = None  # list_tickets skips the gate entirely
        personal_user_id = None
        filter_project_id_for_query = filter_project_id
    elif user['role'] == UserRole.MANAGER:
        visible_project_ids = _manager_project_ids(user)
        personal_user_id = user['id']
        filter_project_id_for_query = filter_project_id
    else:
        # Employees ignore any project_id filter from the URL -- they have no
        # project-based access at all, only assigned/co-developer tickets --
        # and the explicit assigned_user_id filter/dropdown isn't shown to
        # them, so ignore that too rather than trust a tampered query string.
        visible_project_ids = None
        personal_user_id = user['id']
        filter_project_id_for_query = None
        filter_assigned_user_id = None

    result = list_tickets(
        project_id=filter_project_id_for_query,
        status=filter_status,
        priority=filter_priority,
        assigned_user_id=filter_assigned_user_id,
        search=filter_search,
        visible_project_ids=visible_project_ids,
        personal_user_id=personal_user_id,
        page=page,
    )

    # Project filter dropdown options
    if user['role'] == UserRole.ADMIN:
        available_projects = Project.query.filter(Project.is_active == True).all()
    elif user['role'] == UserRole.MANAGER:
        # Managed projects, plus any project holding a ticket personally
        # assigned to this manager (mirrors the list's visibility gate above).
        personal_project_ids = [
            pid for (pid,) in db.session.query(FreshdeskTicket.project_id)
            .filter(
                FreshdeskTicket.assigned_user_id == user['id'],
                FreshdeskTicket.is_active == True,
                FreshdeskTicket.project_id.isnot(None),
            ).distinct()
        ]
        all_ids = set(visible_project_ids or []) | set(personal_project_ids)
        available_projects = Project.query.filter(
            Project.id.in_(all_ids or {-1}), Project.is_active == True
        ).all()
    else:
        # Projects with a ticket assigned to this employee, or one they're a
        # co-developer on -- there's nothing else useful for them to filter by.
        available_projects = (
            Project.query.join(FreshdeskTicket, FreshdeskTicket.project_id == Project.id)
            .filter(
                or_(
                    FreshdeskTicket.assigned_user_id == user['id'],
                    FreshdeskTicket.co_developers.any(and_(
                        TicketCoDeveloper.user_id == user['id'],
                        TicketCoDeveloper.is_active == True,
                    )),
                ),
                FreshdeskTicket.is_active == True,
                Project.is_active == True,
            )
            .distinct()
            .all()
        )

    # Developer filter dropdown (admin/manager only -- hidden in the template
    # for employees). Admins see all active users. Managers see the support
    # developer roster of the projects they manage -- the people who can
    # actually be assigned a ticket the manager can see -- not their org-chart
    # reportees, which is an unrelated hierarchy (see get_all_subordinates).
    if user['role'] == UserRole.ADMIN:
        developers = User.query.filter(User.is_active == True).order_by(User.email).all()
    elif user['role'] == UserRole.MANAGER:
        seen_ids = set()
        developers = []
        for project_id in (visible_project_ids or []):
            for dev in get_support_developers(project_id):
                if dev.is_active and dev.id not in seen_ids:
                    seen_ids.add(dev.id)
                    developers.append(dev)
        developers.sort(key=lambda d: d.email)
    else:
        developers = []

    return render_template(
        "tickets.html",
        with_sidebar=True,
        tickets=result["tickets"],
        pagination=result,
        available_projects=available_projects,
        developers=developers,
        available_statuses=list_distinct_statuses(),
        available_priorities=list(FD_PRIORITY_MAP.values()),
        filter_project_id=filter_project_id,
        filter_status=filter_status,
        filter_priority=filter_priority,
        filter_assigned_user_id=filter_assigned_user_id,
        filter_search=filter_search,
        current_user=user,
    )


@app.route("/tickets/sync", methods=['POST'])
@login_required
@admin_or_manager_required_json
def manual_ticket_sync_route():
    import threading
    def run_sync():
        with app.app_context():
            sync_tickets_from_freshdesk()
    threading.Thread(target=run_sync, daemon=True).start()
    return jsonify({"status": "Sync started"}), 202


@app.route("/tickets/<int:ticket_id>")
@login_required
def ticket_detail_api(ticket_id):
    ticket = get_ticket(ticket_id)
    if not ticket:
        return jsonify({'error': 'Ticket not found'}), 404

    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)

    if not _can_view_ticket(user, ticket):
        return jsonify({'error': 'Not authorized'}), 403

    detail = get_ticket_full_detail(ticket_id)
    is_assigned_user = bool(ticket.assigned_user_id) and ticket.assigned_user_id == user['id']
    is_co_dev = ticket.co_developers.filter_by(user_id=user['id'], is_active=True).first() is not None
    # NOTE: _can_view_ticket now also passes a manager through via personal
    # assignment (e.g. they're a support developer, not the manager, on this
    # ticket's project) -- so reaching this point no longer proves project
    # ownership on its own. is_manager_or_admin must re-check it explicitly;
    # it gates unassign/reassign/co-dev-management/public-reply, all of which
    # should require actual managerial authority over this project, not just
    # personal assignment.
    is_manager_or_admin = (
        session.get('user_role') in ['admin', 'manager']
        and _admin_or_manager_owns_ticket_project(user, ticket)
    )
    can_manage_co_devs = _can_manage_co_developers(user, ticket)

    return jsonify({
        'freshdesk_ticket_id': ticket.freshdesk_ticket_id,
        'subject': ticket.subject,
        'status': ticket.status,
        'priority': ticket.priority,
        'project_id': ticket.project_id,
        'assigned_user_id': ticket.assigned_user_id,
        'assigned_user_email': ticket.assigned_user.email if ticket.assigned_user else None,
        'assigned_user_name': (ticket.assigned_user.user_name or ticket.assigned_user.email) if ticket.assigned_user else None,
        # Co-dev management: admin (any), manager (own-project tickets, both
        # guaranteed by is_manager_or_admin here), or the assigned developer.
        'can_manage_co_developers': can_manage_co_devs,
        'can_send_public_reply': is_assigned_user or is_manager_or_admin,
        # Private notes: admin/manager (own-project), the assigned developer,
        # or a co-developer explicitly added to help on this ticket.
        'can_view_private_notes': is_manager_or_admin or is_assigned_user or is_co_dev,
        # Unassign: admin/manager (own-project), ticket must be assigned. No
        # priority restriction -- applies the same to every priority level.
        'can_unassign': is_manager_or_admin and bool(ticket.assigned_user_id),
        # Reassign: admin/manager (own-project). No priority restriction --
        # works on any ticket, assigned or not (functions as "assign" too).
        'can_reassign': is_manager_or_admin,
        'co_developers': [{
            'user_id': cd.user_id,
            'email': cd.user.email,
            'name': cd.user.user_name or cd.user.email,
        } for cd in ticket.co_developers.filter_by(is_active=True)],
        'eligible_co_developers': [{
            'id': dev.id,
            'name': dev.user_name or dev.email,
        } for dev in get_eligible_co_developers(ticket_id)] if can_manage_co_devs else [],
        'freshdesk_unavailable': detail.get('freshdesk_unavailable', False) if detail else False,
        'description_html': detail['description_html'] if detail else None,
        'attachments': [{
            'name': a.get('name'),
            'url': a.get('attachment_url'),
            'content_type': a.get('content_type'),
            'size': a.get('size'),
        } for a in (detail['attachments'] if detail else [])],
        'conversations': [{
            'body_html': c.get('body'),
            'private': c.get('private'),
            'incoming': c.get('incoming'),
            'created_at': c.get('created_at'),
            'attachments': [{
                'name': a.get('name'),
                'url': a.get('attachment_url'),
            } for a in (c.get('attachments') or [])],
        } for c in (detail['conversations'] if detail else [])],
        'audit_log': [{
            'event_type': e.event_type,
            'old_value': e.old_value,
            'new_value': e.new_value,
            'changed_at': e.changed_at.strftime('%Y-%m-%d %H:%M'),
        } for e in ticket.audit_log.order_by(TicketAuditLog.changed_at.desc()).all()],
    })


@app.route("/tickets/<int:ticket_id>/unassign", methods=['POST'])
@login_required
@admin_or_manager_required_json
def unassign_ticket_route(ticket_id):
    ticket = get_ticket(ticket_id)
    if not ticket:
        return jsonify({'success': False, 'message': 'Ticket not found'}), 404

    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)
    # admin_or_manager_required only checked the session role, not project
    # ownership -- without this, any manager could unassign a ticket in a
    # project they don't manage.
    if not _admin_or_manager_owns_ticket_project(user, ticket):
        return jsonify({'success': False, 'message': 'Not authorized for this project'}), 403

    if not ticket.assigned_user_id:
        return jsonify({'success': False, 'message': 'Ticket is not assigned'}), 400

    old_assignee = ticket.assigned_user.email if ticket.assigned_user else None

    ticket.assigned_user_id = None
    db.session.add(TicketAuditLog(
        ticket=ticket, event_type='unassignment',
        old_value=old_assignee, new_value='unassigned',
        user_id=user['id'],
    ))
    try:
        db.session.commit()
        logger.info("Ticket %s unassigned by %s", ticket_id, user_email)
        return jsonify({'success': True})
    except Exception as exc:
        db.session.rollback()
        logger.error("Failed to unassign ticket %s: %s", ticket_id, exc)
        return jsonify({'success': False, 'message': 'Database error'}), 500


@app.route("/tickets/<int:ticket_id>/reassign", methods=['POST'])
@login_required
@admin_or_manager_required_json
def reassign_ticket_route(ticket_id):
    ticket = get_ticket(ticket_id)
    if not ticket:
        return jsonify({'success': False, 'message': 'Ticket not found'}), 404

    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)
    # Same project-ownership gap as unassign: role alone isn't enough.
    if not _admin_or_manager_owns_ticket_project(user, ticket):
        return jsonify({'success': False, 'message': 'Not authorized for this project'}), 403

    data = request.get_json(silent=True) or {}
    try:
        new_user_id = int(data.get('user_id'))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'message': 'Invalid user_id'}), 400

    new_dev = User.query.get(new_user_id)
    if not new_dev or not new_dev.is_active:
        return jsonify({'success': False, 'message': 'User not found'}), 404
    # Reassigning to someone who isn't a support developer on this ticket's
    # project would silently break round robin's assumptions -- add_co_developer
    # already enforces the equivalent check for co-devs.
    eligible_ids = {dev.id for dev in get_support_developers(ticket.project_id)}
    if new_dev.id not in eligible_ids:
        return jsonify({'success': False, 'message': 'User is not a support developer on this project'}), 400

    old_assignee = ticket.assigned_user.email if ticket.assigned_user else 'unassigned'

    ticket.assigned_user_id = new_dev.id
    db.session.add(TicketAuditLog(
        ticket=ticket, event_type='reassignment',
        old_value=old_assignee, new_value=new_dev.email,
        user_id=user['id'],
    ))
    try:
        db.session.commit()
        logger.info("Ticket %s reassigned from %s to %s by %s", ticket_id, old_assignee, new_dev.email, user_email)
        return jsonify({'success': True, 'new_assignee': new_dev.user_name or new_dev.email})
    except Exception as exc:
        db.session.rollback()
        logger.error("Failed to reassign ticket %s: %s", ticket_id, exc)
        return jsonify({'success': False, 'message': 'Database error'}), 500


@app.route("/tickets/<int:ticket_id>/comments", methods=['POST'])
@login_required
def add_ticket_comment_route(ticket_id):
    data = request.get_json(silent=True) or {}
    body = data.get('body', '')
    private = data.get('private', True)

    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)
    ticket = get_ticket(ticket_id)
    if not ticket:
        return jsonify({'success': False, 'message': 'Ticket not found'}), 404

    if private:
        # Private note: admin/manager (own-project), the assigned developer,
        # or a co-developer -- same rule as who can view the ticket at all.
        # Previously unchecked entirely, so any logged-in user could note on
        # any ticket by ID.
        if not _can_view_ticket(user, ticket):
            return jsonify({'success': False, 'message': 'Not authorized to add a private note on this ticket'}), 403
    else:
        is_assigned = ticket.assigned_user_id == user['id']
        is_manager_or_admin = (
            session.get('user_role') in ['admin', 'manager']
            and _admin_or_manager_owns_ticket_project(user, ticket)
        )
        if not is_assigned and not is_manager_or_admin:
            return jsonify({'success': False, 'message': 'Not authorized to send public replies'}), 403

    success, message = add_ticket_comment(ticket_id, body, private)
    return jsonify({'success': success, 'message': message}), (200 if success else 400)


@app.route("/tickets/<int:ticket_id>/co-developers", methods=['POST'])
@login_required
def add_ticket_co_developer_route(ticket_id):
    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)

    ticket = get_ticket(ticket_id)
    if not ticket:
        return jsonify({'success': False, 'message': 'Ticket not found'}), 404
    if not _can_manage_co_developers(user, ticket):
        return jsonify({'success': False, 'message': 'Not authorized to add a co-developer on this ticket'}), 403

    data = request.get_json(silent=True) or {}
    try:
        co_dev_user_id = int(data.get('user_id'))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'message': 'Invalid user_id'}), 400

    success, message = add_co_developer(ticket_id, co_dev_user_id, added_by_user_id=user['id'])
    return jsonify({'success': success, 'message': message}), (200 if success else 400)


@app.route("/tickets/<int:ticket_id>/co-developers/<int:co_dev_user_id>", methods=['DELETE'])
@login_required
def remove_ticket_co_developer_route(ticket_id, co_dev_user_id):
    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)

    ticket = get_ticket(ticket_id)
    if not ticket:
        return jsonify({'success': False, 'message': 'Ticket not found'}), 404
    if not _can_manage_co_developers(user, ticket):
        return jsonify({'success': False, 'message': 'Not authorized to remove a co-developer on this ticket'}), 403

    removed = remove_co_developer(ticket_id, co_dev_user_id)
    return jsonify({'success': removed, 'message': 'Co-developer removed' if removed else 'Co-developer not found'}), (200 if removed else 404)


@app.route("/projects/<int:project_id>/support-developers", methods=['GET'])
@login_required
@admin_or_manager_required_json
def get_project_support_developers_api(project_id):
    # Was login_required only -- any logged-in employee could enumerate any
    # project's developer roster (names/emails) by calling this directly,
    # bypassing the role scoping built into the tickets dashboard dropdown.
    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)
    managed_ids = _manager_project_ids(user)
    if managed_ids is not None and project_id not in managed_ids:
        return jsonify({'error': 'Not authorized'}), 403

    developers = get_support_developers(project_id)
    return jsonify([{'id': u.id, 'email': u.email, 'user_name': u.user_name} for u in developers])


@app.route("/projects/<int:project_id>/support-developers", methods=['POST'])
@login_required
@admin_or_manager_required_json
def update_project_support_developers_route(project_id):
    if session.get('user_role') == 'manager':
        user_email = session['user']['user_email']
        user = get_user_by_email(user_email)
        managed_ids = _manager_project_ids(user)
        if project_id not in (managed_ids or []):
            return jsonify({'success': False, 'error': 'Not authorized'}), 403

    data = request.get_json() or {}
    user_ids = data.get('user_ids', [])
    try:
        user_ids = [int(uid) for uid in user_ids]
    except (TypeError, ValueError):
        return jsonify({'success': False, 'error': 'Invalid user_ids'}), 400

    ok, message = set_support_developers(project_id, user_ids)
    if ok:
        return jsonify({'success': True, 'message': message})
    return jsonify({'success': False, 'error': message}), 500


@app.route("/manager/tickets-overview")
@login_required
@admin_or_manager_required
def tickets_manager_view_route():
    user_email = session['user']['user_email']
    user = get_user_by_email(user_email)
    managed_ids = _manager_project_ids(user)  # None for admin (all), list for manager
    # None for admin (stats gate skipped entirely), own id for manager -- ORs
    # in tickets personally assigned to them outside their managed projects,
    # same rule as the main /tickets dashboard.
    personal_user_id = None if user['role'] == UserRole.ADMIN else user['id']

    filter_project_id = request.args.get('project_id', type=int)
    filter_user_id = request.args.get('user_id', type=int)

    stats = get_dashboard_stats(
        managed_project_ids=managed_ids,
        filter_project_id=filter_project_id,
        filter_user_id=filter_user_id,
        personal_user_id=personal_user_id,
    )

    # Projects visible to this user for the filter dropdown
    if managed_ids is None:
        available_projects = Project.query.filter_by(is_active=True).order_by(Project.name).all()
    else:
        available_projects = Project.query.filter(
            Project.id.in_(managed_ids), Project.is_active == True
        ).order_by(Project.name).all()

    # Developer filter dropdown: admins see all active users, managers see
    # only the support-developer roster of the projects they manage -- was
    # previously unfiltered (every active user in the org), same bug already
    # fixed on the main /tickets dashboard's dropdown.
    if user['role'] == UserRole.ADMIN:
        developers = User.query.filter_by(is_active=True).order_by(User.email).all()
    else:
        seen_ids = set()
        developers = []
        for project_id in (managed_ids or []):
            for dev in get_support_developers(project_id):
                if dev.is_active and dev.id not in seen_ids:
                    seen_ids.add(dev.id)
                    developers.append(dev)
        developers.sort(key=lambda d: d.email)

    return render_template(
        "tickets_manager_view.html",
        with_sidebar=True,
        stats=stats,
        available_projects=available_projects,
        developers=developers,
        filter_project_id=filter_project_id,
        filter_user_id=filter_user_id,
    )
