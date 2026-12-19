from enum import Enum
from models.models import db
from datetime import datetime

class TimeEntryStatus(str, Enum):
    DRAFT = 'draft'
    SUBMITTED = 'submitted'
    APPROVED = 'approved'
    REJECTED = 'rejected'

class TimeEntry(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    task_id = db.Column(db.Integer, db.ForeignKey('task.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    hours = db.Column(db.Float, nullable=False)
    comments = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default=TimeEntryStatus.DRAFT)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # PO is inherited from the task at save time. billed_rate and billed_amount
    # are snapshots so historical entries stay correct if the project rate changes.
    po_id = db.Column(db.Integer, db.ForeignKey('purchase_order.id'), nullable=True)
    billed_rate = db.Column(db.Numeric(10, 2), nullable=True)
    billed_amount = db.Column(db.Numeric(10, 2), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    user = db.relationship('User', backref=db.backref('time_entries', lazy=True))
    task = db.relationship('Task', backref=db.backref('time_entries', lazy=True))
    purchase_order = db.relationship('PurchaseOrder', backref=db.backref('time_entries', lazy='dynamic'))