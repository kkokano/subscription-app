"""全件を CSV で書き出す API。"""
import csv
import io

from flask import Blueprint, Response

from ..billing import today_jst
from ..models import Subscription

bp = Blueprint("export", __name__, url_prefix="/api/export")

HEADER = [
    "サービス名", "金額", "請求周期", "基準日", "次の請求日", "カテゴリ",
    "状態", "解約日", "解約ページ", "メモ",
]


def _safe(value):
    """Excel が式として実行しないよう、記号で始まる文字には ' を付ける。"""
    if value is None:
        return ""
    return f"'{value}" if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


@bp.get("")
def export_csv():
    today = today_jst()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(HEADER)
    for s in Subscription.query.order_by(Subscription.id).all():
        d = s.to_dict(today)
        writer.writerow(
            [
                _safe(s.name),
                int(s.price),
                "年額" if s.billing_cycle == "yearly" else "月額",
                d["billing_anchor_date"] or "",
                d["next_billing_date"] or "",
                _safe(s.category),
                "契約中" if s.is_active else "解約済み",
                d["canceled_on"] or "",
                _safe(s.cancel_url),
                _safe(s.memo),
            ]
        )
    # 先頭の BOM は、Excel で開いたときの文字化けを防ぐため
    return Response(
        "\ufeff" + out.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=subscriptions-{today.isoformat()}.csv"
        },
    )
