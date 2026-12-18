"""サブスク1件を表すモデル。"""
from datetime import datetime, timezone

from ..billing import monthly_price, next_billing_date, today_jst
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
    # 請求日の計算のもとになる日付。次の請求日はここから計算し、この値は書き換えない。
    billing_anchor_date = db.Column(db.Date, nullable=True)
    category = db.Column(db.String(50), nullable=True)
    # active / canceled
    status = db.Column(
        db.String(10), nullable=False, default="active", server_default="active"
    )
    canceled_on = db.Column(db.Date, nullable=True)
    cancel_url = db.Column(db.String(500), nullable=True)
    memo = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=_now)
    updated_at = db.Column(db.DateTime(timezone=True), default=_now, onupdate=_now)

    @property
    def is_active(self):
        return self.status == "active"

    def to_dict(self, today=None):
        today = today or today_jst()
        next_date = (
            next_billing_date(self.billing_anchor_date, self.billing_cycle, today)
            if self.is_active
            else None
        )
        return {
            "id": self.id,
            "name": self.name,
            "price": float(self.price),
            "currency": self.currency,
            "billing_cycle": self.billing_cycle,
            "monthly_price": round(monthly_price(self.price, self.billing_cycle)),
            "billing_anchor_date": _iso(self.billing_anchor_date),
            "next_billing_date": _iso(next_date),
            "days_until": (next_date - today).days if next_date else None,
            "category": self.category,
            "status": self.status,
            "canceled_on": _iso(self.canceled_on),
            "cancel_url": self.cancel_url,
            "memo": self.memo,
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
        }


def _iso(value):
    return value.isoformat() if value else None
