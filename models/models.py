from flask_sqlalchemy import SQLAlchemy
from enum import Enum

db = SQLAlchemy()

class UserRole(str, Enum):
    ADMIN = 'admin'
    MANAGER = 'manager'
    EMPLOYEE = 'employee'

# Association table for user managers (many-to-many)
user_managers = db.Table('user_managers',
    db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True),
    db.Column('manager_id', db.Integer, db.ForeignKey('user.id'), primary_key=True)
)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(150), unique=True, nullable=False)
    user_code = db.Column(db.String(5), unique=True, nullable=True)
    user_name = db.Column(db.String(50), nullable=True)
    profile_picture = db.Column(db.String(255))
    password_hash = db.Column(db.String(255))
    role = db.Column(db.String(20), nullable=False, default=UserRole.EMPLOYEE)
    is_active = db.Column(db.Boolean, default=False)
    activation_token = db.Column(db.String(100), unique=True)
    # Freshdesk agent responder_id, set once per support developer so round robin
    # assignment can push the assignee update back to Freshdesk.
    freshdesk_agent_id = db.Column(db.BigInteger, nullable=True, unique=True)
    
    # Many-to-many relationship for user managers
    managers = db.relationship('User',
        secondary=user_managers,
        primaryjoin=(user_managers.c.user_id == id),
        secondaryjoin=(user_managers.c.manager_id == id),
        backref=db.backref('managed_users', lazy='dynamic'),
        lazy='joined'  # Change from 'dynamic' to 'joined' for eager loading
    )