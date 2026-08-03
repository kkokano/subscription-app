"""サブスクの CRUD API。"""
from datetime import date

from flask import Blueprint, request, jsonify, abort

from ..extensions import db
from ..models import Subscription

bp = Blueprint("subscriptions", __name__, url_prefix="/api/subscriptions")

VALID_CYCLES = {"monthly", "yearly"}


def _parse_date(value):
    """ISO文字列(YYYY-MM-DD)を date に変換。空なら None。"""
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        abort(400, description="next_billing_date は YYYY-MM-DD 形式で指定してください")


def _apply_payload(sub, data, *, partial=False):
    """リクエストボディの値をモデルに反映する。"""
    if "name" in data:
        if not data["name"]:
            abort(400, description="name は必須です")
        sub.name = data["name"]
    elif not partial:
        abort(400, description="name は必須です")

    if "price" in data:
        try:
            sub.price = float(data["price"])
        except (ValueError, TypeError):
            abort(400, description="price は数値で指定してください")
    elif not partial:
        abort(400, description="price は必須です")

    if "currency" in data:
        sub.currency = data["currency"] or "JPY"
    if "billing_cycle" in data:
        if data["billing_cycle"] not in VALID_CYCLES:
            abort(400, description="billing_cycle は monthly か yearly です")
        sub.billing_cycle = data["billing_cycle"]
    if "next_billing_date" in data:
        sub.next_billing_date = _parse_date(data["next_billing_date"])
    if "category" in data:
        sub.category = data["category"] or None


@bp.get("")
def list_subscriptions():
    items = Subscription.query.order_by(Subscription.created_at.desc()).all()
    return jsonify([s.to_dict() for s in items])


@bp.post("")
def create_subscription():
    data = request.get_json(silent=True) or {}
    sub = Subscription()
    _apply_payload(sub, data, partial=False)
    db.session.add(sub)
    db.session.commit()
    return jsonify(sub.to_dict()), 201


@bp.get("/<int:sub_id>")
def get_subscription(sub_id):
    sub = db.session.get(Subscription, sub_id)
    if sub is None:
        abort(404, description="見つかりません")
    return jsonify(sub.to_dict())


@bp.put("/<int:sub_id>")
def update_subscription(sub_id):
    sub = db.session.get(Subscription, sub_id)
    if sub is None:
        abort(404, description="見つかりません")
    data = request.get_json(silent=True) or {}
    _apply_payload(sub, data, partial=True)
    db.session.commit()
    return jsonify(sub.to_dict())


@bp.delete("/<int:sub_id>")
def delete_subscription(sub_id):
    sub = db.session.get(Subscription, sub_id)
    if sub is None:
        abort(404, description="見つかりません")
    db.session.delete(sub)
    db.session.commit()
    return "", 204
