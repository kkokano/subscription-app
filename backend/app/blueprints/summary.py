"""月額合計・年額換算を返す集計 API。"""
from flask import Blueprint, jsonify

from ..models import Subscription

bp = Blueprint("summary", __name__, url_prefix="/api/summary")


@bp.get("")
def summary():
    subs = Subscription.query.all()
    monthly_total = 0.0
    for s in subs:
        price = float(s.price)
        # 年額のものは 12 で割って月額に換算して合算する
        if s.billing_cycle == "yearly":
            monthly_total += price / 12
        else:
            monthly_total += price

    return jsonify(
        {
            "monthly_total": round(monthly_total),
            "yearly_total": round(monthly_total * 12),
            "count": len(subs),
            "currency": "JPY",
        }
    )
