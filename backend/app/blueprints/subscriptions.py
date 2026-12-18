"""サブスクの CRUD API。"""
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from flask import Blueprint, abort, jsonify, request

from ..billing import today_jst
from ..errors import ValidationError
from ..extensions import db
from ..models import Subscription

bp = Blueprint("subscriptions", __name__, url_prefix="/api/subscriptions")

VALID_CYCLES = {"monthly", "yearly"}
VALID_STATUSES = {"active", "canceled"}
MAX_PRICE = 10_000_000


def _text(value, label, max_length):
    """前後の空白を除いた文字列。空なら None。"""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{label}は文字で入力してください")
    value = value.strip()
    if len(value) > max_length:
        raise ValueError(f"{label}は{max_length}文字以内で入力してください")
    return value or None


def _name(value):
    name = _text(value, "サービス名", 120)
    if name is None:
        raise ValueError("サービス名を入力してください")
    return name


def _price(value):
    message = f"金額は0〜{MAX_PRICE:,}円の整数で入力してください"
    if value is None or isinstance(value, bool):
        raise ValueError(message)
    try:
        price = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(message) from None
    # NaN や Infinity は大小比較の前に弾く
    if not price.is_finite() or not 0 <= price <= MAX_PRICE or price % 1:
        raise ValueError(message)
    return price


def _choice(value, choices, message):
    if not isinstance(value, str) or value not in choices:
        raise ValueError(message)
    return value


def _date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError("日付は YYYY-MM-DD の形で入力してください") from None


def _url(value):
    url = _text(value, "URL", 500)
    if url is None:
        return None
    message = "URLは http:// か https:// で始めてください"
    try:
        parts = urlsplit(url)
    except ValueError:
        raise ValueError(message) from None
    # javascript: などのリンクを画面に出さないため、http(s) だけ許可する
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError(message)
    return url


# 項目名 → 値を確認して変換する関数
PARSERS = {
    "name": _name,
    "price": _price,
    "currency": lambda v: _choice(v, {"JPY"}, "いまは日本円だけに対応しています"),
    "billing_cycle": lambda v: _choice(
        v, VALID_CYCLES, "請求周期は月額か年額を選んでください"
    ),
    "billing_anchor_date": _date,
    "category": lambda v: _text(v, "カテゴリ", 50),
    "status": lambda v: _choice(v, VALID_STATUSES, "状態が正しくありません"),
    "canceled_on": _date,
    "cancel_url": _url,
    "memo": lambda v: _text(v, "メモ", 500),
}
REQUIRED = ("name", "price")


def _apply_payload(sub, *, creating):
    """リクエストの値を確認し、全部正しいときだけモデルに反映する。"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, description="JSON で送信してください")

    values, errors = {}, {}
    for field, parse in PARSERS.items():
        if field not in data and not (creating and field in REQUIRED):
            continue
        try:
            values[field] = parse(data.get(field))
        except ValueError as e:
            errors[field] = str(e)
    if errors:
        raise ValidationError(errors)

    for field, value in values.items():
        setattr(sub, field, value)

    # 解約日は状態に合わせる。契約中に戻したら消す。
    if sub.status == "canceled":
        sub.canceled_on = sub.canceled_on or today_jst()
    else:
        sub.canceled_on = None


def _get_or_404(sub_id):
    sub = db.session.get(Subscription, sub_id)
    if sub is None:
        abort(404, description="このサブスクは見つかりません。削除された可能性があります")
    return sub


@bp.get("")
def list_subscriptions():
    today = today_jst()
    items = Subscription.query.order_by(
        Subscription.created_at.desc(), Subscription.id.desc()
    ).all()
    return jsonify([s.to_dict(today) for s in items])


@bp.post("")
def create_subscription():
    sub = Subscription()
    _apply_payload(sub, creating=True)
    db.session.add(sub)
    db.session.commit()
    return jsonify(sub.to_dict()), 201


@bp.get("/<int:sub_id>")
def get_subscription(sub_id):
    return jsonify(_get_or_404(sub_id).to_dict())


@bp.put("/<int:sub_id>")
def update_subscription(sub_id):
    sub = _get_or_404(sub_id)
    _apply_payload(sub, creating=False)
    db.session.commit()
    return jsonify(sub.to_dict())


@bp.delete("/<int:sub_id>")
def delete_subscription(sub_id):
    db.session.delete(_get_or_404(sub_id))
    db.session.commit()
    return "", 204
