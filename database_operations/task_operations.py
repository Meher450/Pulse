# database_operations/task_operations.py - Updated for new task types
from models.project import Project, ProjectStatus
from models.models import UserRole
from models.task import db, Task, TaskStatus, TaskPriority, TaskType
from models.models import User
from models.purchase_order import PurchaseOrder
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


def _assert_po_covers_start_date(start_date_val, po_id) -> None:
    """Raise ValueError if task start_date is before the PO's valid_from date."""
    if not po_id or not start_date_val:
        return
    po = PurchaseOrder.query.get(po_id)
    if po and start_date_val < po.valid_from:
        raise ValueError(
            f"Task start date ({start_date_val}) is before PO '{po.po_number}' "
            f"valid from ({po.valid_from}). Choose a PO that covers this task's start date."
        )


def create_task(name, project_id=None, task_type=TaskType.SPECIFIC, description=None, 
               start_date=None, end_date=None, status=TaskStatus.NOT_STARTED, 
               priority=TaskPriority.MEDIUM, assignee_ids=None, is_billable=False, 
               created_by_user_id=None):
    """
    Create task with different types:
    - SPECIFIC: Project task with explicit assignees
    - GENERAL: Assigned to all users (admin only) - no project required
    - REGULAR: Assigned to all project members (project manager only)
    """
    try:
        # Validate task type permissions
        if task_type == TaskType.GENERAL:
            if not is_admin(created_by_user_id):
                raise ValueError("Only admins can create general tasks")
            # General tasks don't need a project
            project_id = None
        elif task_type == TaskType.REGULAR:
            if not is_project_manager(created_by_user_id, project_id):
                raise ValueError("Only project managers can create project tasks")
            if not project_id:
                raise ValueError("Project is required for project tasks")
        elif task_type == TaskType.SPECIFIC:
            if not project_id:
                raise ValueError("Project is required for regular tasks")
        
        new_task = Task(
            name=name,
            description=description,
            project_id=project_id,  # Can be None for general tasks
            task_type=task_type,
            status=status,
            priority=priority,
            is_billable=is_billable
        )
        
        if start_date:
            new_task.start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        if end_date:
            new_task.end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
        
        # Handle assignees based on task type
        if task_type == TaskType.GENERAL:
            # Assign to all active users
            all_users = User.query.filter_by(is_active=True).all()
            new_task.assignees.extend(all_users)
            logger.info(f"Assigned general task to {len(all_users)} users")
        elif task_type == TaskType.REGULAR:
            # Assign to project members based on sophisticated logic
            project_members = get_project_members(project_id, created_by_user_id)
            new_task.assignees.extend(project_members)
            logger.info(f"Assigned project task to {len(project_members)} project members")
        elif assignee_ids:
            # Regular task with specific assignees
            assignees = User.query.filter(User.id.in_(assignee_ids)).all()
            new_task.assignees.extend(assignees)
            logger.info(f"Assigned regular task to {len(assignees)} specific users")
        
        db.session.add(new_task)
        db.session.commit()
        logger.info(f"Created {task_type} task: {name}")
        return new_task
    except Exception as e:
        logger.error(f"Error creating task: {str(e)}")
        db.session.rollback()
        return None

def get_project_members(project_id, created_by_user_id=None):
    """
    Get project members based on the sophisticated logic:
    - If created_by_user_id is provided (manager creating project task):
        - Get all users under the manager (direct + indirect reports)
        - Check which of those users have tasks in this project
        - Assign the project task to those users + the manager
    - Otherwise: return project managers + users with tasks in this project
    """
    project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()
    if not project:
        return []

    # If this is a manager creating a project task
    if created_by_user_id:
        user = User.query.get(created_by_user_id)
        if not user or user.role not in [UserRole.MANAGER, UserRole.ADMIN]:
            return []
        
        # Get all users under this manager (direct and indirect reports)
        all_subordinates = get_all_subordinates(created_by_user_id)
        
        # Find which subordinates have tasks in this project
        project_members = []
        for subordinate in all_subordinates:
            # Check if this subordinate has any tasks in this project
            has_project_tasks = Task.query.filter(
                Task.project_id == project_id,
                Task.assignees.any(id=subordinate.id),
                Task.is_active == True
            ).first() is not None
            
            if has_project_tasks:
                project_members.append(subordinate)
        
        # ADD THE MANAGER TO THE PROJECT MEMBERS
        project_members.append(user)
        
        logger.info(f"Found {len(project_members)} project members for project {project_id} based on subordinate tasks + manager")
        return project_members
    
    # Default logic (for other cases)
    managers = project.managers.all()
    assigned_users = User.query.join(Task.assignees).filter(
        Task.project_id == project_id
    ).distinct().all()
    
    all_members = list(set(managers + assigned_users))
    return all_members

def get_all_subordinates(user_id):
    """
    Get all users under a manager (direct and indirect reports)
    """
    user = User.query.get(user_id)
    if not user:
        return []
    
    all_subordinates = []
    
    # Get direct reports
    direct_reports = User.query.filter(
        User.managers.any(id=user_id)
    ).all()
    all_subordinates.extend(direct_reports)
    
    # Get indirect reports (recursive)
    for direct_report in direct_reports:
        indirect_reports = get_all_subordinates(direct_report.id)
        all_subordinates.extend(indirect_reports)
    
    # Remove duplicates and return
    return list(set(all_subordinates))

def is_admin(user_id):
    """Check if user is admin"""
    user = User.query.get(user_id)
    return user and user.role == UserRole.ADMIN

def is_project_manager(user_id, project_id):
    """Check if user is project manager for the given project"""
    user = User.query.get(user_id)
    if not user or user.role not in [UserRole.MANAGER, UserRole.ADMIN]:
        return False

    project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()
    if not project:
        return False

    return user in project.managers

def assign_general_tasks_to_user(user_id):
    """Assign all general tasks to a newly created user"""
    try:
        user = User.query.get(user_id)
        if not user or not user.is_active:
            return False
        
        # Get all general tasks
        general_tasks = Task.query.filter_by(task_type=TaskType.GENERAL, is_active=True).all()
        
        # Assign user to all general tasks
        for task in general_tasks:
            if user not in task.assignees:
                task.assignees.append(user)
        
        db.session.commit()
        logger.info(f"Assigned {len(general_tasks)} general tasks to user {user.email}")
        return True
    except Exception as e:
        logger.error(f"Error assigning general tasks: {str(e)}")
        db.session.rollback()
        return False

# Keep existing functions but update them to handle task types
def get_task(task_id):
    return Task.query.get(task_id)

def get_project_tasks(project_id):
    return Task.query.filter_by(project_id=project_id, is_active=True).all()

def get_user_tasks(user_id):
    user = User.query.get(user_id)
    if user:
        # If user is an admin, return all non-completed tasks
        if user.role == UserRole.ADMIN:
            tasks = Task.query.filter(Task.status != TaskStatus.COMPLETED, Task.is_active == True).all()
            logger.info(f"Retrieved all non-completed tasks for admin user {user.email}")
            return tasks
        
        # Build task visibility conditions for three-type system
        task_conditions = []
        
        # 1. GENERAL tasks - visible to ALL users
        general_tasks = Task.query.filter(Task.task_type == TaskType.GENERAL, Task.is_active == True).all()
        all_tasks = general_tasks.copy()
        
        # If user is a manager, add manager-specific tasks
        if user.role == UserRole.MANAGER:
            # 2. Tasks assigned to the manager
            assigned_tasks = user.assigned_tasks.all()
            
            # 3. Tasks in active projects managed by the user (both REGULAR and SPECIFIC types)
            managed_project_tasks = Task.query.join(Task.project).filter(
                Project.managers.any(id=user.id),
                Project.is_active == True,
                Task.status != TaskStatus.COMPLETED,
                Task.is_active == True
            ).all()

            # 4. REGULAR tasks from active projects where user is a member
            member_project_ids = [p.id for p in user.member_projects.filter(Project.is_active == True)]
            member_project_tasks = Task.query.filter(
                Task.task_type == TaskType.REGULAR,
                Task.project_id.in_(member_project_ids),
                Task.is_active == True
            ).all() if member_project_ids else []

            # Combine all tasks and remove duplicates
            all_tasks.extend(assigned_tasks)
            all_tasks.extend(managed_project_tasks)
            all_tasks.extend(member_project_tasks)
            tasks = list(set(all_tasks))
            logger.info(f"Retrieved {len(tasks)} tasks for manager {user.email}")
            return tasks

        # For employees, get GENERAL + assigned + member project tasks
        # 2. Tasks assigned to the employee
        assigned_tasks = user.assigned_tasks.all()

        # 3. REGULAR tasks from active projects where user is a member
        member_project_ids = [p.id for p in user.member_projects.filter(Project.is_active == True)]
        member_project_tasks = Task.query.filter(
            Task.task_type == TaskType.REGULAR,
            Task.project_id.in_(member_project_ids),
            Task.is_active == True
        ).all() if member_project_ids else []
        
        # Combine all tasks and remove duplicates
        all_tasks.extend(assigned_tasks)
        all_tasks.extend(member_project_tasks)
        tasks = list(set(all_tasks))
        logger.info(f"Retrieved {len(tasks)} tasks for employee {user.email}")
        return tasks
    
    logger.warning(f"No tasks found for user ID {user_id}")
    return []

# Update the existing functions to handle task types properly
def get_user_tasks_paginated_by_status(user_id, status_filter='pending', page=1, per_page=10, project_filter=None, search_query=None):
    """
    Get user tasks with pagination support, separated by status
    
    Args:
        user_id: ID of the user
        status_filter: 'pending' for incomplete tasks, 'completed' for completed tasks
        page: Current page number (starts from 1)
        per_page: Number of tasks per page
        project_filter: Optional project name to filter by
        search_query: Optional search term for task names/descriptions
    
    Returns:
        Dictionary with tasks, pagination info, and totals
    """
    try:
        user = User.query.get(user_id)
        if not user:
            return None
        
        # Build base query based on user role and three-type task system
        task_conditions = []
        
        if user.role == UserRole.ADMIN:
            # Admins can see ALL tasks (GENERAL, REGULAR, SPECIFIC)
            base_query = Task.query.filter(Task.is_active == True)
        elif user.role == UserRole.MANAGER:
            # Managers can see:
            # 1. GENERAL tasks (visible to everyone)
            # 2. REGULAR tasks from projects they manage or are members of
            # 3. REGULAR tasks assigned to them or in projects they manage
            
            # 1. GENERAL tasks
            task_conditions.append(Task.task_type == TaskType.GENERAL)
            
            # 2. Get active projects managed by the user
            managed_projects = user.projects.filter(Project.is_active == True).all()
            managed_project_ids = [project.id for project in managed_projects]

            # 3. Get active projects where user is a member
            member_projects = user.member_projects.filter(Project.is_active == True).all()
            member_project_ids = [project.id for project in member_projects]
            
            # Combine managed and member project IDs
            accessible_project_ids = list(set(managed_project_ids + member_project_ids))
            
            # 4. REGULAR tasks from accessible projects
            if accessible_project_ids:
                task_conditions.append(
                    db.and_(Task.task_type == TaskType.REGULAR,
                           Task.project_id.in_(accessible_project_ids))
                )
            
            # 5. REGULAR tasks assigned to user OR in managed projects
            regular_conditions = []
            
            # Tasks assigned to the manager
            assigned_task_ids = [task.id for task in user.assigned_tasks if task.task_type == TaskType.SPECIFIC]
            if assigned_task_ids:
                regular_conditions.append(Task.id.in_(assigned_task_ids))
            
            # Tasks in managed projects
            if managed_project_ids:
                regular_conditions.append(
                    db.and_(Task.task_type == TaskType.SPECIFIC,
                           Task.project_id.in_(managed_project_ids))
                )
            
            if regular_conditions:
                task_conditions.append(db.or_(*regular_conditions))
            
            # Combine all conditions
            if task_conditions:
                base_query = Task.query.filter(db.or_(*task_conditions), Task.is_active == True)
            else:
                base_query = Task.query.filter(Task.id == -1)  # No results
        else:
            # Employees can see:
            # 1. GENERAL tasks (visible to everyone)
            # 2. REGULAR tasks from projects they're members of
            # 3. REGULAR tasks assigned to them
            
            # 1. GENERAL tasks
            task_conditions.append(Task.task_type == TaskType.GENERAL)
            
            # 2. REGULAR tasks from active member projects
            member_projects = user.member_projects.filter(Project.is_active == True).all()
            member_project_ids = [project.id for project in member_projects]
            if member_project_ids:
                task_conditions.append(
                    db.and_(Task.task_type == TaskType.REGULAR,
                           Task.project_id.in_(member_project_ids))
                )
            
            # 3. REGULAR tasks assigned to user
            assigned_task_ids = [task.id for task in user.assigned_tasks if task.task_type == TaskType.SPECIFIC]
            if assigned_task_ids:
                task_conditions.append(
                    db.and_(Task.task_type == TaskType.SPECIFIC,
                           Task.id.in_(assigned_task_ids))
                )
            
            # Combine conditions
            if task_conditions:
                base_query = Task.query.filter(db.or_(*task_conditions), Task.is_active == True)
            else:
                base_query = Task.query.filter(Task.id == -1)  # No results
        
        # Apply status filter
        if status_filter == 'completed':
            base_query = base_query.filter(Task.status == 'completed')
        else:  # pending
            base_query = base_query.filter(Task.status.in_(['not_started', 'in_progress', 'blocked']))
        
        # Apply other filters
        if project_filter:
            base_query = base_query.outerjoin(Project).filter(Project.name == project_filter)
            
        if search_query:
            search_term = f"%{search_query}%"
            base_query = base_query.filter(
                (Task.name.ilike(search_term)) |
                (Task.description.ilike(search_term))
            )
        
        # Get total count before pagination
        total_tasks = base_query.count()
        
        # Apply pagination
        tasks = base_query.offset((page - 1) * per_page).limit(per_page).all()
        
        # Calculate pagination info
        total_pages = (total_tasks + per_page - 1) // per_page  # Ceiling division
        has_prev = page > 1
        has_next = page < total_pages
        
        return {
            'tasks': tasks,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total_tasks,
                'total_pages': total_pages,
                'has_prev': has_prev,
                'has_next': has_next,
                'prev_num': page - 1 if has_prev else None,
                'next_num': page + 1 if has_next else None
            }
        }
        
    except Exception as e:
        logger.error(f"Error getting paginated tasks by status: {str(e)}")
        return None

def update_task(task_id, name=None, description=None, start_date=None, end_date=None,
               status=None, priority=None, assignee_ids=None, add_assignees=False,
               remove_assignees=False, is_billable=None, po_id=None, clear_po=False):
    try:
        task = Task.query.get(task_id)
        if not task:
            return None
        if name:
            task.name = name
        if description is not None:
            task.description = description
        if start_date:
            task.start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        if end_date:
            task.end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
        if status and status in [s.value for s in TaskStatus]:
            task.status = status
        if priority and priority in [p.value for p in TaskPriority]:
            task.priority = priority
        if is_billable is not None:
            task.is_billable = is_billable
        if po_id is not None:
            # Raises ValueError (propagated to route) if start_date < po.valid_from
            _assert_po_covers_start_date(task.start_date, po_id)
            task.po_id = po_id
        elif clear_po:
            task.po_id = None

        if assignee_ids is not None:
            if add_assignees:
                new_assignees = User.query.filter(User.id.in_(assignee_ids)).all()
                for assignee in new_assignees:
                    if assignee not in task.assignees:
                        task.assignees.append(assignee)
            elif remove_assignees:
                remove_assignees_list = User.query.filter(User.id.in_(assignee_ids)).all()
                for assignee in remove_assignees_list:
                    if assignee in task.assignees:
                        task.assignees.remove(assignee)
            else:
                task.assignees = []
                if assignee_ids:
                    assignees = User.query.filter(User.id.in_(assignee_ids)).all()
                    task.assignees.extend(assignees)

        db.session.commit()
        logger.info(f"Updated task: {task.name}")
        return task
    except ValueError:
        db.session.rollback()
        raise  # Let the route's except ValueError surface the message to the user
    except Exception as e:
        logger.error(f"Error updating task: {str(e)}")
        db.session.rollback()
        return None

def update_task_status(task_id, status):
    try:
        task = Task.query.get(task_id)
        if task and status in [s.value for s in TaskStatus]:
            task.status = status
            db.session.commit()
            logger.info(f"Updated status for task {task_id}")
            return True
        return False
    except Exception as e:
        logger.error(f"Error updating task status: {str(e)}")
        db.session.rollback()
        return False

def delete_task(task_id):
    try:
        task = Task.query.get(task_id)
        if task:
            db.session.delete(task)
            db.session.commit()
            logger.info(f"Deleted task: {task.name}")
            return True
        return False
    except Exception as e:
        logger.error(f"Error deleting task: {str(e)}")
        db.session.rollback()
        return False

# ===== THREE-TYPE TASK SYSTEM FUNCTIONS =====

def can_user_create_task_type(user_id, task_type):
    """
    Check if user has permission to create a specific task type
    
    Args:
        user_id: ID of the user
        task_type: TaskType enum value (GENERAL, REGULAR, SPECIFIC)
    
    Returns:
        Boolean indicating if user can create this task type
    """
    try:
        user = User.query.get(user_id)
        if not user:
            return False
        
        # GENERAL tasks: Only admins can create
        if task_type == TaskType.GENERAL:
            return user.role == UserRole.ADMIN
        
        # REGULAR and SPECIFIC tasks: Admins and managers can create
        if task_type in [TaskType.REGULAR, TaskType.SPECIFIC]:
            return user.role in [UserRole.ADMIN, UserRole.MANAGER]
        
        return False
    except Exception as e:
        logger.error(f"Error checking task creation permission: {str(e)}")
        return False

def create_general_task(creator_id, name, description=None, start_date=None, end_date=None,
                       status=TaskStatus.NOT_STARTED, priority=TaskPriority.MEDIUM, is_billable=False,
                       po_id=None):
    """
    Create a GENERAL task (organizational level, visible to all users)
    Only admins can create GENERAL tasks
    """
    if not can_user_create_task_type(creator_id, TaskType.GENERAL):
        raise PermissionError(f"User {creator_id} is not an admin and cannot create GENERAL tasks")

    try:
        new_task = Task(
            name=name,
            description=description,
            task_type=TaskType.GENERAL,
            project_id=None,
            status=status,
            priority=priority,
            is_billable=is_billable,
            po_id=po_id if is_billable else None,
        )

        if start_date:
            new_task.start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        if end_date:
            new_task.end_date = datetime.strptime(end_date, '%Y-%m-%d').date()

        _assert_po_covers_start_date(new_task.start_date, po_id if is_billable else None)
        db.session.add(new_task)
        db.session.commit()
        logger.info(f"Created GENERAL task: {name} by user {creator_id}")
        return new_task
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error creating GENERAL task: {str(e)}")
        raise

def create_project_task(creator_id, project_id, name, description=None, start_date=None, end_date=None,
                       status=TaskStatus.NOT_STARTED, priority=TaskPriority.MEDIUM, is_billable=False,
                       po_id=None):
    """
    Create a REGULAR task (visible to all project members and managers)
    Admins and managers can create REGULAR tasks for projects they manage
    """
    if not can_user_create_task_type(creator_id, TaskType.REGULAR):
        raise PermissionError(f"User {creator_id} is not an admin or manager and cannot create REGULAR tasks")

    project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()
    if not project:
        raise ValueError(f"Project {project_id} not found")

    user = User.query.get(creator_id)
    if user.role != UserRole.ADMIN and user not in project.managers:
        raise PermissionError(f"User {creator_id} is not a manager of project {project_id}")

    try:
        new_task = Task(
            name=name,
            description=description,
            task_type=TaskType.REGULAR,
            project_id=project_id,
            status=status,
            priority=priority,
            is_billable=is_billable,
            po_id=po_id if is_billable else None,
        )

        if start_date:
            new_task.start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        if end_date:
            new_task.end_date = datetime.strptime(end_date, '%Y-%m-%d').date()

        _assert_po_covers_start_date(new_task.start_date, po_id if is_billable else None)
        db.session.add(new_task)
        db.session.commit()
        logger.info(f"Created REGULAR task: {name} for project {project_id} by user {creator_id}")
        return new_task
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error creating REGULAR task: {str(e)}")
        raise

def create_regular_task(creator_id, project_id, name, assignee_ids=None, description=None,
                       start_date=None, end_date=None, status=TaskStatus.NOT_STARTED,
                       priority=TaskPriority.MEDIUM, is_billable=False, po_id=None):
    """
    Create a REGULAR task (individual level, visible to assigned users)
    Admins and managers can create REGULAR tasks for projects they manage
    """
    if not can_user_create_task_type(creator_id, TaskType.SPECIFIC):
        raise PermissionError(f"User {creator_id} is not an admin or manager and cannot create REGULAR tasks")

    project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()
    if not project:
        raise ValueError(f"Project {project_id} not found")

    user = User.query.get(creator_id)
    if user.role != UserRole.ADMIN and user not in project.managers:
        raise PermissionError(f"User {creator_id} is not a manager of project {project_id}")

    try:
        new_task = Task(
            name=name,
            description=description,
            task_type=TaskType.SPECIFIC,
            project_id=project_id,
            status=status,
            priority=priority,
            is_billable=is_billable,
            po_id=po_id if is_billable else None,
        )

        if start_date:
            new_task.start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
        if end_date:
            new_task.end_date = datetime.strptime(end_date, '%Y-%m-%d').date()

        if assignee_ids:
            assignees = User.query.filter(User.id.in_(assignee_ids)).all()
            new_task.assignees.extend(assignees)

        _assert_po_covers_start_date(new_task.start_date, po_id if is_billable else None)
        db.session.add(new_task)
        db.session.commit()
        logger.info(f"Created REGULAR task: {name} for project {project_id} by user {creator_id}")
        return new_task
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error creating REGULAR task: {str(e)}")
        raise

# ===== PROJECT MEMBERSHIP MANAGEMENT =====

def add_project_member(manager_id, project_id, user_id):
    """
    Add a user as project member (can see REGULAR tasks)
    Only admins and project managers can add members
    """
    try:
        project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()
        user_to_add = User.query.get(user_id)
        manager = User.query.get(manager_id)
        
        if not all([project, user_to_add, manager]):
            logger.error("Project, user, or manager not found")
            return False
        
        # Permission check
        if manager.role != UserRole.ADMIN and manager not in project.managers:
            logger.error(f"User {manager_id} not authorized to manage project {project_id} membership")
            return False
        
        # Add member if not already added
        if user_to_add not in project.members:
            project.members.append(user_to_add)
            db.session.commit()
            logger.info(f"Added user {user_id} as member to project {project_id}")
            return True
        else:
            logger.info(f"User {user_id} already a member of project {project_id}")
            return True
    except Exception as e:
        logger.error(f"Error adding project member: {str(e)}")
        db.session.rollback()
        return False

def remove_project_member(manager_id, project_id, user_id):
    """
    Remove a user from project membership
    Only admins and project managers can remove members
    """
    try:
        project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()
        user_to_remove = User.query.get(user_id)
        manager = User.query.get(manager_id)
        
        if not all([project, user_to_remove, manager]):
            logger.error("Project, user, or manager not found")
            return False
        
        # Permission check
        if manager.role != UserRole.ADMIN and manager not in project.managers:
            logger.error(f"User {manager_id} not authorized to manage project {project_id} membership")
            return False
        
        # Remove member if they are a member
        if user_to_remove in project.members:
            project.members.remove(user_to_remove)
            db.session.commit()
            logger.info(f"Removed user {user_id} from project {project_id} membership")
            return True
        else:
            logger.info(f"User {user_id} not a member of project {project_id}")
            return True
    except Exception as e:
        logger.error(f"Error removing project member: {str(e)}")
        db.session.rollback()
        return False

def get_project_member_list(project_id):
    """
    Get list of all project members (for management UI)
    """
    try:
        project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()
        if project:
            return project.members.all()
        return []
    except Exception as e:
        logger.error(f"Error getting project members: {str(e)}")
        return []
