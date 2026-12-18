"""spec.md「受け入れ条件」をテストで担保する。"""
from datetime import date

import pytest

URL = "/api/subscriptions"


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    """今日を 2026-12-16 に固定する。"""
    for module in ("models.subscription", "blueprints.subscriptions",
                   "blueprints.summary", "blueprints.export"):
        monkeypatch.setattr(f"app.{module}.today_jst", lambda: date(2026, 12, 16))


def add(client, **values):
    r = client.post(URL, json={"name": "Netflix", "price": 1490, **values})
    assert r.status_code == 201, r.get_json()
    return r.get_json()


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.get_json()["status"] == "ok"


def test_crud_flow(client):
    sid = add(client)["id"]
    assert len(client.get(URL).get_json()) == 1

    r = client.put(f"{URL}/{sid}", json={"price": 980})
    assert r.status_code == 200
    assert r.get_json()["price"] == 980

    assert client.delete(f"{URL}/{sid}").status_code == 204
    r = client.get(f"{URL}/{sid}")
    assert r.status_code == 404
    assert "見つかりません" in r.get_json()["error"]


def test_next_billing_date_moves_forward_without_changing_anchor(client):
    sub = add(client, billing_anchor_date="2026-11-28")
    assert sub["billing_anchor_date"] == "2026-11-28"
    assert sub["next_billing_date"] == "2026-12-28"
    assert sub["days_until"] == 12


def test_summary(client):
    add(client, price=1490, category="動画", billing_anchor_date="2026-12-20")
    add(client, price=6000, category="仕事", billing_cycle="yearly",
        billing_anchor_date="2027-03-01")
    body = client.get("/api/summary").get_json()
    assert body["count"] == 2
    assert body["monthly_total"] == 1990
    assert body["yearly_total"] == 23880
    # 年額は3月請求なので、12月は月額の分だけ
    assert body["this_month"] == 12
    assert body["this_month_total"] == 1490
    assert body["this_month_count"] == 1
    assert body["by_category"] == [
        {"category": "動画", "monthly_total": 1490},
        {"category": "仕事", "monthly_total": 500},
    ]


def test_summary_rounds_once(client):
    for _ in range(3):
        add(client, price=1000, billing_cycle="yearly")  # 月あたり 83.33…
    assert client.get("/api/summary").get_json()["monthly_total"] == 250


def test_cancel_and_restore(client):
    sid = add(client, billing_anchor_date="2026-12-20")["id"]

    sub = client.put(f"{URL}/{sid}", json={"status": "canceled"}).get_json()
    assert sub["canceled_on"] == "2026-12-16"
    assert sub["next_billing_date"] is None
    assert client.get("/api/summary").get_json()["count"] == 0

    sub = client.put(f"{URL}/{sid}", json={"status": "active"}).get_json()
    assert sub["canceled_on"] is None
    assert sub["next_billing_date"] == "2026-12-20"


@pytest.mark.parametrize(
    "field, value",
    [
        ("name", ""), ("name", "   "), ("name", "あ" * 121), ("name", 5),
        ("price", -500), ("price", "abc"), ("price", None), ("price", True),
        ("price", "NaN"), ("price", "Infinity"), ("price", 9.99), ("price", 10**9),
        ("currency", "USD"),
        ("billing_cycle", "weekly"), ("billing_cycle", []),
        ("billing_anchor_date", "2026-02-30"), ("billing_anchor_date", 5),
        ("status", "paused"),
        ("cancel_url", "javascript:alert(1)"), ("cancel_url", "example.com"),
        ("memo", "あ" * 501),
    ],
)
def test_validation_names_the_field(client, field, value):
    r = client.post(URL, json={"name": "X", "price": 100, field: value})
    assert r.status_code == 400
    assert list(r.get_json()["fields"]) == [field]
    assert client.get(URL).get_json() == []


def test_validation_missing_required(client):
    assert set(client.post(URL, json={}).get_json()["fields"]) == {"name", "price"}
    assert client.post(URL, data="x").status_code == 400
    assert client.post(URL, json=[1]).status_code == 400


def test_invalid_update_changes_nothing(client):
    sid = add(client)["id"]
    assert client.put(f"{URL}/{sid}", json={"name": "新", "price": -1}).status_code == 400
    assert client.get(f"{URL}/{sid}").get_json()["name"] == "Netflix"


def test_export_csv(client):
    add(client, name="=1+1", memo="家族, 共有", billing_anchor_date="2026-11-28")
    r = client.get("/api/export")
    assert r.mimetype == "text/csv"
    text = r.get_data(as_text=True)
    assert text.startswith("\ufeffサービス名")
    assert "'=1+1,1490,月額,2026-11-28,2026-12-28" in text
    assert '"家族, 共有"' in text
