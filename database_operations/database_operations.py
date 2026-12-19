from models.models import db, User, UserRole
import logging
import secrets
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import and_, func

logger = logging.getLogger(__name__)

def normalize_email(email):
    """Trim + lowercase so the same address can't exist twice with different casing."""
    return email.strip().lower() if email else email

def find_user_by_email(email):
    """Case-insensitive email lookup; legacy rows may store mixed-case emails."""
    normalized = normalize_email(email)
    if not normalized:
        return None
    return User.query.filter(func.lower(User.email) == normalized).first()

def update_user_password(user_id, new_password):
    try:
        user = User.query.get(user_id)
        if user:
            user.password_hash = generate_password_hash(new_password)
            db.session.commit()
            logger.info(f"Updated password for user {user.email}")
            return True
        return False
    except Exception as e:
        logger.error(f"Error updating user password: {str(e)}")
        db.session.rollback()
        return False

def create_user(email, password=None, role=UserRole.EMPLOYEE, is_active=True, manager_ids=None, user_code=None, user_name=None):
    """Create a user. Returns (True, None) on success, (False, reason) on failure."""
    try:
        email = normalize_email(email)
        if not email:
            return False, 'Email is required'

        if find_user_by_email(email):
            logger.error(f"User with email {email} already exists")
            return False, f'A user with email {email} already exists'

        # Check if user_code is unique
        if user_code and User.query.filter_by(user_code=user_code).first():
            logger.error(f"User code {user_code} already exists")
            return False, f'User code {user_code} already exists'

        new_user = User(
            email=email,
            role=role,
            is_active=is_active,
            user_code=user_code,
            user_name=user_name
        )
        if password:
            new_user.password_hash = generate_password_hash(password)
        else:
            new_user.activation_token = secrets.token_urlsafe(32)
        
        db.session.add(new_user)
        
        # Assign managers if provided
        if manager_ids:
            managers = User.query.filter(User.id.in_(manager_ids)).all()
            for manager in managers:
                new_user.managers.append(manager)
        
        db.session.commit()
        
        # If user is active, assign them to all general tasks
        if is_active:
            from database_operations.task_operations import assign_general_tasks_to_user
            assign_general_tasks_to_user(new_user.id)
        
        logger.info(f"Created new user: {email} with role: {role}")
        return True, None
    except Exception as e:
        logger.error(f"Error creating user: {str(e)}")
        db.session.rollback()
        return False, 'An unexpected error occurred while creating the user'

def get_user_by_email(email):
    user = find_user_by_email(email)
    if user:
        return {
            'id': user.id,
            'email': user.email,
            'user_code': user.user_code,
            'user_name': user.user_name,
            'profile_picture': user.profile_picture,
            'role': user.role,
            'is_active': user.is_active
        }
    return None

def update_user_profile_picture(email, profile_picture):
    user = find_user_by_email(email)
    if user:
        user.profile_picture = profile_picture
        db.session.commit()
        return True
    return False

def get_all_users():
    return User.query.all()

def update_user_role(user_id, new_role):
    try:
        user = User.query.get(user_id)
        if user and new_role in [role.value for role in UserRole]:
            user.role = new_role
            db.session.commit()
            logger.info(f"Updated role for user {user.email} to {new_role}")
            return True
        return False
    except Exception as e:
        logger.error(f"Error updating user role: {str(e)}")
        return False

def toggle_user_status(user_id):
    try:
        user = User.query.get(user_id)
        if user:
            user.is_active = not user.is_active
            db.session.commit()
            logger.info(f"Toggled status for user {user.email} to {user.is_active}")
            return True
        return False
    except Exception as e:
        logger.error(f"Error toggling user status: {str(e)}")
        return False

def delete_user(user_id):
    try:
        user = User.query.get(user_id)
        if user:
            db.session.delete(user)
            db.session.commit()
            logger.info(f"Deleted user {user.email}")
            return True
        return False
    except Exception as e:
        logger.error(f"Error deleting user: {str(e)}")
        return False

def invite_user(email, role=UserRole.EMPLOYEE):
    try:
        email = normalize_email(email)
        if not email:
            logger.error("Cannot invite user without an email")
            return None
        if find_user_by_email(email):
            logger.error(f"User with email {email} already exists, not inviting")
            return None
        # Create user with activation token
        new_user = User(
            email=email,
            role=role,
            is_active=False,
            activation_token=secrets.token_urlsafe(32)
        )
        db.session.add(new_user)
        db.session.commit()
        logger.info(f"Created invitation for user: {email} with role: {role}")
        return new_user.activation_token
    except Exception as e:
        logger.error(f"Error creating user invitation: {str(e)}")
        db.session.rollback()
        return None

def update_user_manager(user_id, manager_id, action='update'):
    try:
        user = User.query.get(user_id)
        if not user:
            logger.error(f"User {user_id} not found")
            return False
        
        # Validate manager selection
        if manager_id:
            manager = User.query.get(manager_id)
            # Check if manager exists and has appropriate role
            if not manager:
                logger.error(f"Manager {manager_id} not found")
                return False
            
            if manager.role not in [UserRole.MANAGER, UserRole.ADMIN]:
                logger.error(f"Invalid manager role for user {manager_id}")
                return False
            
            # Check if manager is the same as user
            if manager.id == user.id:
                logger.error(f"User cannot be their own manager: {user.id}")
                return False
            
            # Check if manager is one of user's reportees
            if user in manager.managers:
                logger.error(f"Cannot assign reportee as manager: {manager.id} for user {user.id}")
                return False
        
        try:
            if action == 'update':
                # Clear existing managers and add new one
                user.managers = []
                if manager_id:
                    user.managers.append(manager)
            elif action == 'add':
                # Add new manager if not already assigned
                if manager not in user.managers:
                    user.managers.append(manager)
            elif action == 'remove':
                # Remove specific manager
                if manager in user.managers:
                    user.managers.remove(manager)
            
            db.session.commit()
            logger.info(f"Successfully {action}ed manager for user {user.email}")
            return True
            
        except Exception as e:
            logger.error(f"Database error while {action}ing manager: {str(e)}")
            db.session.rollback()
            return False
            
    except Exception as e:
        logger.error(f"Error in update_user_manager: {str(e)}")
        if 'db' in locals():
            db.session.rollback()
        return False