from enum import Enum
from models.models import db
from datetime import datetime

class TaskStatus(str, Enum):
    NOT_STARTED = 'not_started'
    IN_PROGRESS = 'in_progress'
    COMPLETED = 'completed'
    BLOCKED = 'blocked'

class TaskPriority(str, Enum):
    LOW = 'low'
    MEDIUM = 'medium'
    HIGH = 'high'

class TaskType(str, Enum):
    GENERAL  = 'GENERAL'    # Organizational level - visible to all users
    REGULAR  = 'REGULAR'    # Project level - visible to project members only
    SPECIFIC = 'SPECIFIC'   # Individual level - visible to assigned users only

# Association table for task assignees (many-to-many)
task_assignees = db.Table('task_assignees',
    db.Column('task_id', db.Integer, db.ForeignKey('task.id'), primary_key=True),
    db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True)
)

class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    status = db.Column(db.String(20), nullable=False, default=TaskStatus.NOT_STARTED)
    priority = db.Column(db.String(20), default=TaskPriority.MEDIUM)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_billable = db.Column(db.Boolean, default=False)
    task_type = db.Column(db.String(20), default=TaskType.REGULAR)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    # Foreign key for project (we'll handle nullable constraint in application logic)
    project_id = db.Column(db.Integer, db.ForeignKey('project.id'), nullable=True)
    project = db.relationship('Project', backref=db.backref('tasks', lazy=True))

    # PO assigned at task level; time entries inherit this
    po_id = db.Column(db.Integer, db.ForeignKey('purchase_order.id'), nullable=True)
    purchase_order = db.relationship('PurchaseOrder', backref=db.backref('tasks', lazy='dynamic'))
    
    # Many-to-many relationship with assignees
    assignees = db.relationship('User',
        secondary=task_assignees,
        backref=db.backref('assigned_tasks', lazy='dynamic')
    )
    
    def __repr__(self):
        return f'<Task {self.name} ({self.task_type})>'
    
    @property
    def is_general_task(self):
        """Check if this is a general task (no specific project)"""
        return self.task_type == TaskType.GENERAL
    
    @property
    def is_project_task(self):
        """Check if this is a project-wide task (visible to all project members)"""
        return self.task_type == TaskType.REGULAR