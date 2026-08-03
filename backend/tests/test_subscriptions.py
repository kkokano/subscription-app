"""spec.md「受け入れ条件」をテストで担保する。"""


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.get_json()["status"] == "ok"


def test_crud_flow(client):
    # 追加
    r = client.post(
        "/api/subscriptions",
        json={"name": "Netflix", "price": 1490, "billing_cycle": "monthly"},
    )
    assert r.status_code == 201
    sid = r.get_json()["id"]

    # 一覧
    r = client.get("/api/subscriptions")
    assert r.status_code == 200
    assert len(r.get_json()) == 1

    # 編集
    r = client.put(f"/api/subscriptions/{sid}", json={"price": 980})
    assert r.status_code == 200
    assert r.get_json()["price"] == 980

    # 削除 → 再取得で 404
    assert client.delete(f"/api/subscriptions/{sid}").status_code == 204
    assert client.get(f"/api/subscriptions/{sid}").status_code == 404


def test_summary_converts_yearly_to_monthly(client):
    # 月額 1490 + 年額 6000（=月換算 500）= 月 1990
    client.post(
        "/api/subscriptions",
        json={"name": "Netflix", "price": 1490, "billing_cycle": "monthly"},
    )
    client.post(
        "/api/subscriptions",
        json={"name": "Prime", "price": 6000, "billing_cycle": "yearly"},
    )
    r = client.get("/api/summary")
    body = r.get_json()
    assert body["count"] == 2
    assert body["monthly_total"] == 1990
    assert body["yearly_total"] == 23880


def test_validation_rejects_missing_name(client):
    r = client.post("/api/subscriptions", json={"price": 100})
    assert r.status_code == 400


def test_validation_rejects_bad_cycle(client):
    r = client.post(
        "/api/subscriptions",
        json={"name": "X", "price": 100, "billing_cycle": "weekly"},
    )
    assert r.status_code == 400
