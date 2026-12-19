from models.project import db, Project, ProjectStatus
from models.models import User, UserRole
import logging

logger = logging.getLogger(__name__)

def create_project(name, description=None, status=ProjectStatus.PLANNING, manager_ids=None,
                    default_hourly_rate=None, freshdesk_group_id=None):
    try:
        new_project = Project(
            name=name,
            description=description,
            status=status,
            default_hourly_rate=default_hourly_rate,
            freshdesk_group_id=freshdesk_group_id,
        )
        db.session.add(new_project)
        db.session.flush()  # Flush to get the ID without committing
        
        # Assign managers if provided
        if manager_ids:
            for manager_id in manager_ids:
                user = User.query.get(manager_id)
                if user and user.role in [UserRole.MANAGER, UserRole.ADMIN]:
                    new_project.managers.append(user)
        
        db.session.commit()
        logger.info(f"Created new project: {name} with {len(manager_ids) if manager_ids else 0} managers")
        return new_project
    except Exception as e:
        logger.error(f"Error creating project: {str(e)}")
        db.session.rollback()
        return None

def get_project(project_id):
    return Project.query.filter(Project.id == project_id, Project.is_active == True).first()

def get_all_projects():
    from sqlalchemy.orm import joinedload
    return (Project.query
            .filter(Project.is_active == True)
            .options(joinedload(Project.managers))
            .all())

def get_manager_projects(user_id):
    user = User.query.get(user_id)
    if user and user.role in [UserRole.MANAGER, UserRole.ADMIN]:
        return user.projects.filter(Project.is_active == True).all()
    return []

def update_project(project_id, name=None, description=None, status=None, default_hourly_rate=None,
                    freshdesk_group_id=None, clear_freshdesk_group=False):
    try:
        project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()
        if project:
            if name:
                project.name = name
            if description:
                project.description = description
            if status and status in [s.value for s in ProjectStatus]:
                project.status = status
            if default_hourly_rate is not None:
                project.default_hourly_rate = default_hourly_rate
            if clear_freshdesk_group:
                project.freshdesk_group_id = None
            elif freshdesk_group_id is not None:
                project.freshdesk_group_id = freshdesk_group_id
            db.session.commit()
            logger.info(f"Updated project: {project.name}")
            return True
        return False
    except Exception as e:
        logger.error(f"Error updating project: {str(e)}")
        db.session.rollback()
        return False

def assign_manager(project_id, user_id):
    try:
        project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()
        user = User.query.get(user_id)
        if project and user and user.role in [UserRole.MANAGER, UserRole.ADMIN]:
            if user not in project.managers:
                project.managers.append(user)
                db.session.commit()
                logger.info(f"Assigned manager {user.email} to project {project.name}")
                return True
        return False
    except Exception as e:
        logger.error(f"Error assigning manager: {str(e)}")
        db.session.rollback()
        return False

def remove_manager(project_id, user_id):
    try:
        project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()
        user = User.query.get(user_id)
        if project and user:
            if user in project.managers:
                project.managers.remove(user)
                db.session.commit()
                logger.info(f"Removed manager {user.email} from project {project.name}")
                return True
        return False
    except Exception as e:
        logger.error(f"Error removing manager: {str(e)}")
        db.session.rollback()
        return False

def delete_project(project_id):
    """Soft-delete a project. Cascades to its tasks (also soft-deleted) but
    NOT to time entries -- user-logged hours are preserved forever for audit
    and PO consumption integrity.
    """
    try:
        from models.task import Task  # local import to avoid circular dependency
        project = Project.query.filter(Project.id == project_id, Project.is_active == True).first()
        if not project:
            return False
        project.is_active = False
        # Cascade to tasks only. Time entries deliberately retain is_active = True.
        Task.query.filter(Task.project_id == project.id, Task.is_active == True)\
            .update({Task.is_active: False}, synchronize_session=False)
        db.session.commit()
        logger.info(f"Soft-deleted project {project.name} and cascaded to its tasks")
        return True
    except Exception as e:
        logger.error(f"Error deleting project: {str(e)}")
        db.session.rollback()
        return False