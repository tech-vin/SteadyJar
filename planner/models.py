import uuid
from datetime import datetime

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

CURRENCIES = {
    "INR": {"locale": "en-IN", "symbol": "₹"},
    "USD": {"locale": "en-US", "symbol": "$"},
    "EUR": {"locale": "de-DE", "symbol": "€"},
    "GBP": {"locale": "en-GB", "symbol": "£"},
    "JPY": {"locale": "ja-JP", "symbol": "¥"},
    "AUD": {"locale": "en-AU", "symbol": "$"},
    "CAD": {"locale": "en-CA", "symbol": "$"},
}

FREQUENCIES = {"monthly", "half-yearly", "yearly", "one-time"}


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    currency = db.Column(db.String(3), nullable=False, default="INR")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    funds = db.relationship("Fund", backref="owner", cascade="all, delete-orphan", lazy="dynamic")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "currency": self.currency,
            "createdAt": self.created_at.isoformat() + "Z",
        }


class Fund(db.Model):
    __tablename__ = "funds"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    name = db.Column(db.String(60), nullable=False)
    category = db.Column(db.String(40), nullable=False, default="Other")
    frequency = db.Column(db.String(20), nullable=False, default="yearly")
    target = db.Column(db.Float, nullable=False)
    saved = db.Column(db.Float, nullable=False, default=0)
    due_date = db.Column(db.String(10), nullable=False)
    buffer = db.Column(db.Float, nullable=False, default=0)
    note = db.Column(db.String(160), nullable=False, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "frequency": self.frequency,
            "target": self.target,
            "saved": self.saved,
            "dueDate": self.due_date,
            "buffer": self.buffer,
            "note": self.note,
        }
