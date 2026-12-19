from enum import Enum
from models.models import db
from sqlalchemy import func

class ResponsibilityStatus(str, Enum):
    PENDING = 'Pending'
    ACTIVE = 'Active'
    COMPLETED = 'Completed'

class ResponsibilityPriority(str, Enum):
    CRITICAL = 'Critical'
    HIGH = 'High'
    MEDIUM = 'Medium'
    LOW = 'Low'

class ResponsibilityType(str, Enum):
    ONE_TIME = 'One-Time'
    RECURRING = 'Recurring'

class RecurrenceType(str, Enum):
    DAILY = 'Daily'
    WEEKLY = 'Weekly'
    BIWEEKLY = 'Bi-Weekly'
    MONTHLY = 'Monthly'
    QUARTERLY = 'Quarterly'

class ResponsibilityVisibility(str, Enum):
    PRIVATE = 'Private'

class AssigneeStatus(str, Enum):
    PENDING = 'Pending'
    WIP = 'WIP'
    COMPLETED = 'Completed'

class Responsibility(db.Model):
    __tablename__ = 'responsibility'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    priority = db.Column(db.String(20), default=ResponsibilityPriority.MEDIUM)
    task_type = db.Column(db.String(20), default=ResponsibilityType.ONE_TIME)
    visibility = db.Column(db.String(20), default=ResponsibilityVisibility.PRIVATE)
    due_date = db.Column(db.Date)
    due_time = db.Column(db.Time, nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    status = db.Column(db.String(20), default=ResponsibilityStatus.PENDING)
    completed_late = db.Column(db.Boolean, default=False)
    completion_date = db.Column(db.DateTime)
    reminder_sent = db.Column(db.Boolean, default=False)
    is_active = db.Column('is_active', db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, server_default=func.now())
    updated_at = db.Column(db.DateTime, server_default=func.now(), onupdate=func.now())
    
    # Recurring fields
    recurrence_type = db.Column(db.String(20), nullable=True)
    recurrence_day = db.Column(db.Integer, nullable=True)

    # Relationships
    creator = db.relationship('User', foreign_keys=[created_by], backref=db.backref('created_responsibilities', lazy=True))
    assignees = db.relationship('ResponsibilityAssignee', backref='responsibility', cascade='all, delete-orphan')
    comments = db.relationship('ResponsibilityComment', backref='responsibility', cascade='all, delete-orphan')
    activities = db.relationship('ResponsibilityActivity', backref='responsibility', cascade='all, delete-orphan', order_by='ResponsibilityActivity.created_at.desc()')

class ResponsibilityAssignee(db.Model):
    __tablename__ = 'responsibility_assignees'
    id = db.Column(db.Integer, primary_key=True)
    responsibility_id = db.Column(db.Integer, db.ForeignKey('responsibility.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    status = db.Column(db.String(20), default=AssigneeStatus.PENDING)

    user = db.relationship('User', backref=db.backref('responsibility_assignments', lazy=True))

class ResponsibilityComment(db.Model):
    __tablename__ = 'responsibility_comments'
    id = db.Column(db.Integer, primary_key=True)
    responsibility_id = db.Column(db.Integer, db.ForeignKey('responsibility.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    comment = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, server_default=func.now())

    user = db.relationship('User', backref=db.backref('responsibility_comments', lazy=True))

class ResponsibilityActivity(db.Model):
    __tablename__ = 'responsibility_activity_log'
    id = db.Column(db.Integer, primary_key=True)
    responsibility_id = db.Column(db.Integer, db.ForeignKey('responsibility.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    action = db.Column(db.String(50), nullable=False)
    from_status = db.Column(db.Text)
    to_status = db.Column(db.Text)
    created_at = db.Column(db.DateTime, server_default=func.now())

    user = db.relationship('User', backref=db.backref('responsibility_activities', lazy=True))

class PinnedResponsibility(db.Model):
    __tablename__ = 'pinned_responsibilities'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    responsibility_id = db.Column(db.Integer, db.ForeignKey('responsibility.id'), nullable=False)
    pinned_at = db.Column(db.DateTime, server_default=func.now())

class Notification(db.Model):
    __tablename__ = 'notifications'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    message = db.Column(db.Text, nullable=False)
    reference_id = db.Column(db.Integer) # responsibility id
    type = db.Column(db.String(50)) # 'assignment' or 'mention'
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, server_default=func.now())

    user = db.relationship('User', backref=db.backref('notifications_received', lazy='dynamic'))
