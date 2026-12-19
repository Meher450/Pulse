from enum import Enum
from datetime import datetime
from models.models import db


class PurchaseOrderStatus(str, Enum):
    ACTIVE = "active"
    CANCELLED = "cancelled"


class PurchaseOrder(db.Model):
    __tablename__ = "purchase_order"

    id = db.Column(db.Integer, primary_key=True)
    po_number = db.Column(db.String(50), unique=True, nullable=False)
    description = db.Column(db.Text)
    amount_total = db.Column(db.Numeric(12, 2), nullable=False)
    currency = db.Column(db.String(3), nullable=False, default="INR")
    valid_from = db.Column(db.Date, nullable=False)
    valid_until = db.Column(db.Date, nullable=True)  # optional — open-ended PO
    status = db.Column(db.String(20), nullable=False, default=PurchaseOrderStatus.ACTIVE)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # PO belongs to one project
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=True)
    project = db.relationship("Project", backref=db.backref("purchase_orders", lazy="dynamic"))

    creator = db.relationship("User", foreign_keys=[created_by])
