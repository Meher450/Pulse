from enum import Enum
from models.models import db
from datetime import datetime

class ProjectStatus(str, Enum):
    PLANNING = 'planning'
    IN_PROGRESS = 'in_progress'
    COMPLETED = 'completed'

# Association table for project members (many-to-many)
project_members = db.Table('project_members',
    db.Column('project_id', db.Integer, db.ForeignKey('project.id'), primary_key=True),
    db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True)
)

class Project(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), nullable=False, default=ProjectStatus.PLANNING)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    # Phase 1 stand-in for role-based rates: flat hourly rate applied to every
    # billable time entry on this project. Phase 2 will introduce role rates
    # which override this; existing entries stay safe via billed_rate snapshot.
    default_hourly_rate = db.Column(db.Numeric(10, 2), nullable=True)
    # Freshdesk support group mapped to this project; new tickets in this group
    # get linked here and become eligible for round robin assignment.
    freshdesk_group_id = db.Column(db.BigInteger, nullable=True, unique=True)

    # Many-to-many relationship with managers
    managers = db.relationship('User',
                              secondary=db.Table('project_managers',
                                  db.Column('project_id', db.Integer, db.ForeignKey('project.id'), primary_key=True),
                                  db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True)
                              ),
                              backref=db.backref('projects', lazy='dynamic'))
    
    # Many-to-many relationship with project members (for PROJECT task visibility)
    members = db.relationship('User',
                             secondary=project_members,
                             backref=db.backref('member_projects', lazy='dynamic'),
                             lazy='dynamic')