"""サブスク1件を表すモデル。"""
from datetime import datetime, timezone

from ..extensions import db


def _now():
    """timezone-aware な現在時刻（UTC）。datetime.utcnow は非推奨のため使わない。"""
    return datetime.now(timezone.utc)


class Subscription(db.Model):
    __tablename__ = "subscriptions"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    currency = db.Column(db.String(3), nullable=False, default="JPY")
    # monthly / yearly
    billing_cycle = db.Column(db.String(10), nullable=False, default="monthly")
    next_billing_date = db.Column(db.Date, nullable=True)
    category = db.Column(db.String(50), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=_now)
    updated_at = db.Column(db.DateTime(timezone=True), default=_now, onupdate=_now)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "price": float(self.price),
            "currency": self.currency,
            "billing_cycle": self.billing_cycle,
            "next_billing_date": (
                self.next_billing_date.isoformat()
                if self.next_billing_date
                else None
            ),
            "category": self.category,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
