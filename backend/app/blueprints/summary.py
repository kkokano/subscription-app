"""合計を返す集計 API。契約中のものだけを数える。"""
from collections import defaultdict
from decimal import Decimal

from flask import Blueprint, jsonify

from ..billing import is_billed_in_month, monthly_price, today_jst, yearly_price
from ..models import Subscription

bp = Blueprint("summary", __name__, url_prefix="/api/summary")


@bp.get("")
def summary():
    today = today_jst()
    subs = Subscription.query.filter_by(status="active").all()

    billed = [
        s
        for s in subs
        if is_billed_in_month(
            s.billing_anchor_date, s.billing_cycle, today.year, today.month
        )
    ]
    by_category = defaultdict(Decimal)
    for s in subs:
        by_category[s.category] += monthly_price(s.price, s.billing_cycle)

    return jsonify(
        {
            # 丸めるのは最後の1回だけ。1件ずつ丸めると合計がずれる。
            "monthly_total": round(sum(by_category.values(), Decimal(0))),
            "yearly_total": round(
                sum((yearly_price(s.price, s.billing_cycle) for s in subs), Decimal(0))
            ),
            "this_month": today.month,
            "this_month_total": round(sum((s.price for s in billed), Decimal(0))),
            "this_month_count": len(billed),
            "by_category": [
                {"category": category, "monthly_total": round(total)}
                for category, total in sorted(
                    by_category.items(), key=lambda item: item[1], reverse=True
                )
            ],
            "count": len(subs),
            "currency": "JPY",
        }
    )
