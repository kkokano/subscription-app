"""登録、編集、削除、一覧、月額の合計、次の更新日、カテゴリ、解約、支出の推移と予測のテスト。契約の内容はすべて架空のもの。"""

import re
import sqlite3
from datetime import date
from io import BytesIO

import pytest

from app import (
    build_chart,
    calculate_category_breakdown,
    calculate_forecast,
    calculate_next_renewal,
    calculate_spending_history,
    choose_category_class,
    choose_tick_step,
    create_app,
    format_chart_amount,
)

# テストの中での「今日」。実際の日付に関係なく、いつ実行しても同じ結果になるようにする
TODAY = date(2026, 1, 15)

SAMPLE = {
    "name": "テスト動画",
    "price": "1200",
    "cycle": "月額",
    "renewal_date": "2026-01-31",
    "memo": "家族で使う",
}


@pytest.fixture
def client(tmp_path):
    """テストごとに新しいデータベースを作り、本物のデータに触らないようにする。"""
    app = create_app(tmp_path / "test.db", get_today=lambda: TODAY)
    app.config["TESTING"] = True
    return app.test_client()


def read_token(page):
    """画面のフォームに埋め込まれた、CSRF対策のトークンを取り出す。"""
    return re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)


def post(client, path, data=None, **options):
    """ブラウザと同じように、トークンを付けて送信する。"""
    token = read_token(client.get("/new").text)
    return client.post(path, data={**(data or {}), "csrf_token": token}, **options)


def remove_spans(page):
    """見た目のためのspanタグを取り除き、中の文字だけを残す。

    「月額の合計」と金額のように、大きさを変えるためにタグで分けた文字を、続けて確かめられる。
    スマホでだけ出す項目名（cell-label）は、マスの値ではないので、文字ごと取り除く。
    """
    page = re.sub(r'<span class="cell-label">.*?</span>', "", page)
    return re.sub(r"</?span[^>]*>", "", page)


def count_cells(page, text):
    """表のマス（td）のうち、中身がtextとぴったり同じものを数える。"""
    return re.findall(r"<td[^>]*>(.*?)</td>", remove_spans(page)).count(text)


def test_登録がないときの一覧(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "まだ登録がありません" in response.text


def test_登録すると一覧に出る(client):
    assert client.get("/new").status_code == 200

    response = post(client,"/new", data=SAMPLE, follow_redirects=True)

    assert response.status_code == 200
    for text in ["テスト動画", "1,200円", "月額", "2026-01-31", "家族で使う"]:
        assert text in response.text


def test_一覧は次の更新日の早い順に並ぶ(client):
    # 登録された日は「あとの契約」のほうが早いが、次の更新日は2026-02-10になる
    post(client, "/new", data={**SAMPLE, "name": "あとの契約", "renewal_date": "2025-12-10"})
    post(client, "/new", data={**SAMPLE, "name": "先の契約", "renewal_date": "2026-02-01"})

    page = client.get("/").text

    assert page.index("先の契約") < page.index("あとの契約")


@pytest.mark.parametrize(
    ("registered", "cycle", "today", "expected"),
    [
        # 今日か未来の日付は、そのまま使う
        ("2026-01-15", "月額", "2026-01-15", "2026-01-15"),
        ("2026-03-01", "月額", "2026-01-15", "2026-03-01"),
        # 過去の日付は、今日以降になるまで進める
        ("2026-01-14", "月額", "2026-01-15", "2026-02-14"),
        ("2025-10-20", "月額", "2026-01-15", "2026-01-20"),
        ("2025-12-10", "月額", "2025-12-11", "2026-01-10"),
        ("2023-01-14", "年額", "2026-01-15", "2027-01-14"),
        ("2023-01-15", "年額", "2026-01-15", "2026-01-15"),
        # 31日の月額: 31日がない月は末日にし、31日がある月は31日に戻す
        ("2026-01-31", "月額", "2026-02-01", "2026-02-28"),
        ("2026-01-31", "月額", "2026-02-28", "2026-02-28"),
        ("2026-01-31", "月額", "2026-03-01", "2026-03-31"),
        ("2026-01-31", "月額", "2026-04-01", "2026-04-30"),
        ("2028-01-31", "月額", "2028-02-01", "2028-02-29"),
        # 2月29日の年額: ふつうの年は2月28日にし、うるう年は2月29日に戻す
        ("2024-02-29", "年額", "2024-03-01", "2025-02-28"),
        ("2024-02-29", "年額", "2027-03-01", "2028-02-29"),
        # 2月29日の月額: 3月からは29日に戻す
        ("2024-02-29", "月額", "2024-03-01", "2024-03-29"),
    ],
)
def test_次の更新日の計算(registered, cycle, today, expected):
    result = calculate_next_renewal(
        date.fromisoformat(registered), cycle, date.fromisoformat(today)
    )

    assert result == date.fromisoformat(expected)


@pytest.mark.parametrize(
    ("renewal_date", "shown", "label"),
    [
        ("2026-01-15", "2026-01-15（今日）", "本日更新"),
        ("2025-12-15", "2026-01-15（今日）", "本日更新"),  # 周期で進めた日が今日になる
        ("2026-01-16", "2026-01-16（1日後）", "もうすぐ更新"),
        ("2025-12-22", "2026-01-22（7日後）", "もうすぐ更新"),  # 7日後までが「もうすぐ」
        ("2025-12-23", "2026-01-23（8日後）", None),
    ],
)
def test_何日後かと更新が近いことが分かる(client, renewal_date, shown, label):
    post(client, "/new", data={**SAMPLE, "renewal_date": renewal_date})

    page = client.get("/").text

    assert shown in page
    # 当てはまる表示だけが出て、もう片方は出ない
    for text in ["本日更新", "もうすぐ更新"]:
        assert (text in page) == (text == label)
    # 背景の色は、どちらの表示でも付く
    assert ('class="soon"' in page) == (label is not None)


@pytest.mark.parametrize("path", ["/new", "/1/edit"])
def test_フォームに更新日の説明が出る(client, path):
    post(client, "/new", data=SAMPLE)

    page = client.get(path).text

    assert "計算の基準になる日" in page
    assert "一覧には、支払い周期で進めた「次の更新日」" in page


def test_次の更新日を表示しても登録された日は変わらない(client):
    post(client, "/new", data={**SAMPLE, "renewal_date": "2025-10-31"})

    assert "2026-01-31（16日後）" in client.get("/").text
    # 編集のフォームには、登録したときの日付が出る
    assert 'value="2025-10-31"' in client.get("/1/edit").text


def test_月額だけの合計(client):
    post(client, "/new", data={**SAMPLE, "price": "1200"})
    post(client, "/new", data={**SAMPLE, "price": "500"})

    page = client.get("/").text

    assert "月額の合計: 1,700円" in remove_spans(page)
    # 年額のものがなければ、換算の説明は出さない
    assert "月額に換算" not in page


def test_年額は12で割って合計に入れる(client):
    post(client, "/new", data={**SAMPLE, "price": "1200"})
    post(client, "/new", data={**SAMPLE, "price": "5000", "cycle": "年額"})
    post(client, "/new", data={**SAMPLE, "price": "5000", "cycle": "年額"})

    page = client.get("/").text

    # 1200 + 10000 ÷ 12 = 2033.33…。1件ずつ丸めると2,034円になってしまう
    assert "月額の合計: 2,033円" in remove_spans(page)
    assert "12で割って月額に換算し" in page


def test_合計の1円未満は四捨五入する(client):
    # 1002 ÷ 12 = 83.5 なので、84円になる
    post(client, "/new", data={**SAMPLE, "price": "1002", "cycle": "年額"})

    assert "月額の合計: 84円" in remove_spans(client.get("/").text)


def test_登録がないときの合計は0円(client):
    page = client.get("/").text

    assert "月額の合計: 0円" in remove_spans(page)
    assert "月額に換算" not in page
    assert "まだ登録がありません" in page


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("name", "  ", "名前を入力してください"),
        ("name", "あ" * 101, "名前は100文字以内で"),
        ("price", "", "料金は整数で"),
        ("price", "12.5", "料金は整数で"),
        ("price", "-1", "料金は0〜"),
        ("price", "10000000", "料金は0〜"),
        ("cycle", "週額", "支払い周期は"),
        ("renewal_date", "", "更新日を正しい日付で"),
        ("renewal_date", "2026-02-30", "更新日を正しい日付で"),
    ],
)
def test_間違った入力は保存されない(client, field, value, message):
    response = post(client,"/new", data={**SAMPLE, field: value})

    assert response.status_code == 400
    assert message in response.text
    # 入力した内容はフォームに残る
    assert "家族で使う" in response.text
    assert "まだ登録がありません" in client.get("/").text


def test_編集すると内容が変わる(client):
    post(client,"/new", data=SAMPLE)

    # フォームには今の内容が入っている
    form = client.get("/1/edit").text
    assert 'value="テスト動画"' in form
    assert 'value="1200"' in form

    changed = {**SAMPLE, "name": "テスト音楽", "price": "9800", "cycle": "年額"}
    page = post(client,"/1/edit", data=changed, follow_redirects=True).text

    assert "テスト音楽" in page
    assert "9,800円" in page
    assert "年額" in page
    assert "テスト動画" not in page


def test_編集で間違った入力をすると元の内容が残る(client):
    post(client,"/new", data=SAMPLE)

    response = post(client,"/1/edit", data={**SAMPLE, "name": ""})

    assert response.status_code == 400
    assert "テスト動画" in client.get("/").text


def test_削除は確認してから行う(client):
    post(client,"/new", data=SAMPLE)
    post(client,"/new", data={**SAMPLE, "name": "残す契約"})

    # 確認の画面を開いただけでは消えない
    assert "「テスト動画」を削除しますか" in client.get("/1/delete").text
    assert "テスト動画" in client.get("/").text

    # 「削除する」を押すと、選んだものだけが消える
    page = post(client,"/1/delete", follow_redirects=True).text
    assert "テスト動画" not in page
    assert "残す契約" in page


@pytest.mark.parametrize("path", ["/999/edit", "/999/delete", "/999/cancel", "/999/restore"])
def test_存在しないサブスクは404になる(client, path):
    assert client.get(path).status_code == 404
    assert post(client,path, data=SAMPLE).status_code == 404


def test_入力したHTMLはただの文字として表示される(client):
    post(client,"/new", data={**SAMPLE, "name": "<script>alert(1)</script>"})

    page = client.get("/").text

    assert "<script>" not in page
    assert "&lt;script&gt;" in page


def test_上限ちょうどの長さなら保存できる(client):
    # ブラウザは改行を \r\n で送るが、1文字として数える
    memo = "あ" * 499 + "\r\n" + "い" * 500

    response = post(client, "/new", data={**SAMPLE, "name": "名" * 100, "memo": memo})

    assert response.status_code == 302
    assert "名" * 100 in client.get("/").text


def test_長すぎるメモは登録も編集もできない(client):
    too_long = {**SAMPLE, "memo": "あ" * 1001}

    response = post(client, "/new", data=too_long)
    assert response.status_code == 400
    assert "メモは1000文字以内で" in response.text
    assert "まだ登録がありません" in client.get("/").text

    post(client, "/new", data=SAMPLE)
    assert post(client, "/1/edit", data=too_long).status_code == 400
    assert "家族で使う" in client.get("/").text


@pytest.mark.parametrize("path", ["/new", "/1/edit", "/1/delete", "/1/cancel"])
def test_どのフォームにもトークンが入っている(client, path):
    post(client, "/new", data=SAMPLE)

    with client.session_transaction() as session:
        expected = session["csrf_token"]

    assert read_token(client.get(path).text) == expected


@pytest.mark.parametrize("path", ["/new", "/1/edit", "/1/delete", "/1/cancel"])
@pytest.mark.parametrize("token", [{}, {"csrf_token": ""}, {"csrf_token": "にせもの"}])
def test_トークンがないか間違っていると何も変わらない(client, path, token):
    post(client, "/new", data=SAMPLE)
    before = client.get("/").text

    # 共通のpost()を使わず、トークンなし、または偽物のトークンで送る
    # 解約の画面でも、トークンのほかは正しい入力になるように解約日も入れておく
    data = {**SAMPLE, "name": "勝手な変更", "cancelled_date": "2026-01-10", **token}
    response = client.post(path, data=data)

    assert response.status_code == 400
    assert client.get("/").text == before


def test_セッションがないと空のトークンでも送信できない(client):
    assert client.post("/new", data={**SAMPLE, "csrf_token": ""}).status_code == 400
    assert "まだ登録がありません" in client.get("/").text


def test_秘密鍵は自動で作られ次の起動でも同じものを使う(tmp_path):
    first = create_app(tmp_path / "test.db")
    second = create_app(tmp_path / "test.db")
    key_file = tmp_path / "secret_key"

    assert len(first.config["SECRET_KEY"]) == 64
    assert first.config["SECRET_KEY"] == second.config["SECRET_KEY"] == key_file.read_text()
    # 本人以外は読み書きできない
    assert key_file.stat().st_mode & 0o077 == 0


def read_breakdown(page):
    """一覧画面の内訳の表から、1行ごとに [カテゴリ, 件数, 月額の合計, 割合] を取り出す。"""
    table = re.search(r'<table class="breakdown">.*?<tbody>(.*?)</tbody>', page, re.DOTALL).group(1)
    return [
        re.findall(r"<td[^>]*>(.*?)</td>", row)
        for row in re.findall(r"<tr>(.*?)</tr>", remove_spans(table), re.DOTALL)
    ]


@pytest.mark.parametrize("category", ["", "未分類"])
def test_未分類の色はグレーになる(category):
    assert choose_category_class(category) == "cat-none"


def test_カテゴリの色は名前から決まりいつも同じになる(client):
    # "123456789" のcrc32は 0xCBF43926 と決まっていて、8で割った余りは6。
    # 起動するたびに値が変わる計算に置き換えてしまうと、ここで気付ける
    assert choose_category_class("123456789") == "cat-6"

    # 一覧と内訳で、同じ色のバッジが出る
    post(client, "/new", data={**SAMPLE, "category": "動画"})
    badge = f'<span class="badge {choose_category_class("動画")}">動画</span>'
    assert client.get("/").text.count(badge) == 2


def test_カテゴリを登録して編集できる(client):
    # 前後の空白は取り除く
    post(client, "/new", data={**SAMPLE, "category": " 動画 "})

    assert count_cells(client.get("/").text, "動画") == 2  # 一覧と内訳に1つずつ
    assert 'value="動画" aria-describedby="category_note"' in client.get("/1/edit").text

    changed = {**SAMPLE, "category": "娯楽"}
    page = post(client, "/1/edit", data=changed, follow_redirects=True).text

    assert count_cells(page, "娯楽") == 2
    assert count_cells(page, "動画") == 0


def test_登録済みのカテゴリが重複なしで候補に出る(client):
    for category in ["動画", "動画", "音楽", ""]:
        post(client, "/new", data={**SAMPLE, "category": category})

    for path in ["/new", "/1/edit"]:
        datalist = re.search(r"<datalist.*?</datalist>", client.get(path).text, re.DOTALL).group()
        options = re.findall(r'<option value="([^"]*)">', datalist)
        assert sorted(options) == sorted(["動画", "音楽"])


@pytest.mark.parametrize("category", ["", "  ", "未分類"])
def test_カテゴリが未入力なら未分類になる(client, category):
    post(client, "/new", data={**SAMPLE, "category": category})
    # 未入力のものと「未分類」と入力したものは、同じ行にまとまる
    post(client, "/new", data={**SAMPLE, "category": ""})

    page = client.get("/").text
    assert count_cells(page, "未分類") == 3  # 一覧に2行、内訳に1行
    assert read_breakdown(page) == [["未分類", "2件", "2,400円", "100.0%"]]
    # 編集のフォームでは空のままにする
    assert 'value="" aria-describedby="category_note"' in client.get("/1/edit").text


def test_長すぎるカテゴリは保存されない(client):
    response = post(client, "/new", data={**SAMPLE, "category": "あ" * 51})

    assert response.status_code == 400
    assert "カテゴリは50文字以内で" in response.text
    assert "あ" * 51 in response.text  # 入力した内容はフォームに残る
    assert "まだ登録がありません" in client.get("/").text

    # 上限ちょうどなら保存できる
    assert post(client, "/new", data={**SAMPLE, "category": "あ" * 50}).status_code == 302


def test_内訳は月額に換算して金額の多い順に並ぶ(client):
    for category, price, cycle in [
        ("音楽", "1000", "月額"),
        ("仕事", "24000", "年額"),  # 月2,000円。換算しないと先頭になってしまう
        ("動画", "4400", "月額"),
        ("動画", "7200", "年額"),  # 月600円
    ]:
        data = {**SAMPLE, "category": category, "price": price, "cycle": cycle}
        post(client, "/new", data=data)

    assert read_breakdown(client.get("/").text) == [
        ["動画", "2件", "5,000円", "62.5%"],
        ["仕事", "1件", "2,000円", "25.0%"],
        ["音楽", "1件", "1,000円", "12.5%"],
    ]


def test_内訳の年額は合計してから四捨五入する():
    # 10000 ÷ 12 = 833.33…。1件ずつ丸めると834円になってしまう
    rows = [{"category": "仕事", "price": 5000, "cycle": "年額"}] * 2

    assert calculate_category_breakdown(rows)[0]["monthly_total"] == 833


def test_内訳の割合は四捨五入する(client):
    # 100 ÷ 1600 = 6.25% なので、6.3%になる（偶数丸めだと6.2%になってしまう）
    post(client, "/new", data={**SAMPLE, "category": "動画", "price": "1500"})
    post(client, "/new", data={**SAMPLE, "category": "音楽", "price": "100"})

    assert read_breakdown(client.get("/").text) == [
        ["動画", "1件", "1,500円", "93.8%"],
        ["音楽", "1件", "100円", "6.3%"],
    ]


def test_すべて0円でも内訳を表示できる(client):
    post(client, "/new", data={**SAMPLE, "price": "0", "category": "無料"})

    assert read_breakdown(client.get("/").text) == [["無料", "1件", "0円", "0.0%"]]


def test_登録がないときは内訳を出さない(client):
    assert "カテゴリごとの内訳" not in client.get("/").text


def test_カテゴリの列がない古いデータベースも使える(tmp_path):
    path = tmp_path / "old.db"
    # 機能3までの表を作り、1件入れておく
    db = sqlite3.connect(path)
    db.execute(
        """
        CREATE TABLE subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price INTEGER NOT NULL,
            cycle TEXT NOT NULL,
            renewal_date TEXT NOT NULL,
            memo TEXT NOT NULL
        )
        """
    )
    db.execute(
        """
        INSERT INTO subscriptions (name, price, cycle, renewal_date, memo)
        VALUES ('前からの契約', 1200, '月額', '2026-01-31', '残るメモ')
        """
    )
    db.commit()
    db.close()

    client = create_app(path, get_today=lambda: TODAY).test_client()

    # 前からの内容は残り、カテゴリは未分類になる
    page = client.get("/").text
    assert "前からの契約" in page
    assert "残るメモ" in page
    assert read_breakdown(page) == [["未分類", "1件", "1,200円", "100.0%"]]

    # カテゴリを付けて保存でき、もう一度起動しても消えない
    post(client, "/1/edit", data={**SAMPLE, "category": "動画"})
    restarted = create_app(path, get_today=lambda: TODAY).test_client()
    assert read_breakdown(restarted.get("/").text) == [["動画", "1件", "1,200円", "100.0%"]]


CANCEL = {"cancelled_date": "2026-01-10", "cancel_reason": "見なくなった"}


def split_page(page):
    """一覧画面を、（契約中の部分, 解約済みの部分）に分ける。"""
    active, _, cancelled = page.partition("<h2>解約済み</h2>")
    return active, cancelled


def test_解約は確認してから記録する(client):
    post(client, "/new", data=SAMPLE)

    # 確認の画面には今日の日付が入っていて、開いただけでは解約にならない
    form = client.get("/1/cancel").text
    assert "「テスト動画」を解約済みにしますか" in form
    assert 'value="2026-01-15"' in form
    assert "解約済み" not in client.get("/").text

    page = post(client, "/1/cancel", data=CANCEL, follow_redirects=True).text

    # 契約中の一覧から、解約済みの一覧に移る
    active, cancelled = split_page(page)
    assert "テスト動画" not in active
    assert "契約中のサブスクはありません" in active
    for text in ["テスト動画", "2026-01-10", "見なくなった", "家族で使う"]:
        assert text in cancelled


def test_解約の理由はなくてもよく今日の日付でも記録できる(client):
    post(client, "/new", data=SAMPLE)

    assert post(client, "/1/cancel", data={"cancelled_date": "2026-01-15"}).status_code == 302
    assert "2026-01-15" in split_page(client.get("/").text)[1]


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("cancelled_date", "", "解約日を正しい日付で"),
        ("cancelled_date", "2026-02-30", "解約日を正しい日付で"),
        ("cancelled_date", "2026-01-16", "解約日は今日までの日付で"),
        ("cancel_reason", "あ" * 201, "理由は200文字以内で"),
    ],
)
def test_間違った入力では解約にならない(client, field, value, message):
    post(client, "/new", data=SAMPLE)

    data = {**CANCEL, field: value}
    response = post(client, "/1/cancel", data=data)

    assert response.status_code == 400
    assert message in response.text
    # 入力した内容はフォームに残る
    assert f'value="{data["cancel_reason"]}"' in response.text
    assert "解約済み" not in client.get("/").text


def test_解約済みは合計と内訳と更新日の強調から外れる(client):
    post(client, "/new", data={**SAMPLE, "category": "動画"})
    # 今日が更新日で、年額のもの。契約中なら強調と換算の説明が出る
    yearly = {"price": "12000", "cycle": "年額", "renewal_date": "2026-01-15"}
    post(client, "/new", data={**SAMPLE, **yearly, "category": "仕事"})
    before = client.get("/").text
    assert "月額の合計: 2,200円" in remove_spans(before)
    assert "本日更新" in before

    page = post(client, "/2/cancel", data=CANCEL, follow_redirects=True).text

    assert "月額の合計: 1,200円" in remove_spans(page)
    assert "月額に換算" not in page
    assert read_breakdown(page) == [["動画", "1件", "1,200円", "100.0%"]]
    assert "本日更新" not in page
    assert 'class="soon"' not in page


def test_すべて解約すると合計は0円で内訳を出さない(client):
    post(client, "/new", data=SAMPLE)

    page = post(client, "/1/cancel", data=CANCEL, follow_redirects=True).text

    assert "月額の合計: 0円" in remove_spans(page)
    assert "カテゴリごとの内訳" not in page
    assert "まだ登録がありません" not in page


def test_解約済みは解約日の新しい順に並ぶ(client):
    post(client, "/new", data={**SAMPLE, "name": "新しい解約"})
    post(client, "/new", data={**SAMPLE, "name": "古い解約"})
    post(client, "/1/cancel", data={"cancelled_date": "2026-01-05"})
    post(client, "/2/cancel", data={"cancelled_date": "2025-12-01"})

    page = client.get("/").text

    assert page.index("新しい解約") < page.index("古い解約")


def test_解約を取り消すと契約中に戻る(client):
    post(client, "/new", data=SAMPLE)
    before = client.get("/").text
    post(client, "/1/cancel", data=CANCEL)

    # 確認の画面を開いただけでは戻らない
    form = client.get("/1/restore").text
    assert "「テスト動画」を契約中に戻しますか" in form
    assert "<h2>解約済み</h2>" in client.get("/").text
    # トークンがないときも戻らない
    assert client.post("/1/restore").status_code == 400
    assert "<h2>解約済み</h2>" in client.get("/").text

    # 戻すと、合計や内訳も含めて、解約する前と同じ画面になる
    assert post(client, "/1/restore", follow_redirects=True).text == before


def test_解約済みをもう一度解約しても前の記録は変わらない(client):
    post(client, "/new", data=SAMPLE)
    post(client, "/1/cancel", data=CANCEL)
    before = client.get("/").text

    assert client.get("/1/cancel").status_code == 302
    post(client, "/1/cancel", data={"cancelled_date": "2026-01-01", "cancel_reason": "別の理由"})

    assert client.get("/").text == before


def test_契約中のものは取り消しの画面を開けない(client):
    post(client, "/new", data=SAMPLE)

    assert client.get("/1/restore").status_code == 302


def test_解約済みを編集しても解約の記録は残る(client):
    post(client, "/new", data=SAMPLE)
    post(client, "/1/cancel", data=CANCEL)

    changed = {**SAMPLE, "name": "テスト音楽"}
    page = post(client, "/1/edit", data=changed, follow_redirects=True).text

    cancelled = split_page(page)[1]
    for text in ["テスト音楽", "2026-01-10", "見なくなった"]:
        assert text in cancelled


def test_解約の列がない古いデータベースも使える(tmp_path):
    path = tmp_path / "old.db"
    # 機能4までの表を作り、1件入れておく
    db = sqlite3.connect(path)
    db.execute(
        """
        CREATE TABLE subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price INTEGER NOT NULL,
            cycle TEXT NOT NULL,
            renewal_date TEXT NOT NULL,
            memo TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT ''
        )
        """
    )
    db.execute(
        """
        INSERT INTO subscriptions (name, price, cycle, renewal_date, memo, category)
        VALUES ('前からの契約', 1200, '月額', '2026-01-31', '残るメモ', '動画')
        """
    )
    db.commit()
    db.close()

    client = create_app(path, get_today=lambda: TODAY).test_client()

    # 前からの内容は残り、契約中の扱いになる
    page = client.get("/").text
    assert "前からの契約" in page
    assert "解約済み" not in page
    assert read_breakdown(page) == [["動画", "1件", "1,200円", "100.0%"]]

    # 解約を記録でき、もう一度起動しても消えない
    post(client, "/1/cancel", data=CANCEL)
    restarted = create_app(path, get_today=lambda: TODAY).test_client()
    cancelled = split_page(restarted.get("/").text)[1]
    for text in ["前からの契約", "2026-01-10", "見なくなった"]:
        assert text in cancelled


def make_row(**changes):
    """支出の計算に使う、サブスク1件分のデータを作る。"""
    row = {
        "name": "テスト動画",
        "price": 1000,
        "cycle": "月額",
        "renewal_date": "2026-01-20",
        "cancelled_date": "",
    }
    return {**row, **changes}


def get_totals(rows, today=TODAY):
    """支出の推移を、{"2026-01": 1000} のような形にして返す。"""
    history = calculate_spending_history(rows, today)
    return {row["month"].strftime("%Y-%m"): row["total"] for row in history}


@pytest.mark.parametrize("renewal_date", ["2020-05-31", "2026-01-20", "2026-08-01"])
def test_推移の月額は今月までの12か月に毎月数える(renewal_date):
    # 登録した更新日が過去でも未来でも、同じ周期で支払っていたものとして数える
    totals = get_totals([make_row(renewal_date=renewal_date)])

    # 年をまたいで、2025年2月から2026年1月まで古い順に並ぶ
    assert list(totals) == [f"2025-{month:02}" for month in range(2, 13)] + ["2026-01"]
    assert set(totals.values()) == {1000}


@pytest.mark.parametrize("renewal_date", ["2023-11-30", "2025-11-30", "2026-11-30"])
def test_推移の年額は支払う月だけに全額を数える(renewal_date):
    totals = get_totals([make_row(cycle="年額", price=12000, renewal_date=renewal_date)])

    assert {month: total for month, total in totals.items() if total} == {"2025-11": 12000}


def test_推移は同じ月の支払いを足す():
    rows = [make_row(), make_row(cycle="年額", price=12000, renewal_date="2025-12-01")]

    totals = get_totals(rows)

    assert totals["2025-11"] == 1000
    assert totals["2025-12"] == 13000


@pytest.mark.parametrize(
    ("cancelled_date", "november"),
    [("2025-11-19", 0), ("2025-11-20", 1000), ("2025-11-21", 1000)],
)
def test_推移の解約済みは解約日までの支払いだけを数える(cancelled_date, november):
    # 支払日は毎月20日。解約日と同じ日の支払いは数える
    totals = get_totals([make_row(cancelled_date=cancelled_date)])

    assert totals["2025-10"] == 1000
    assert totals["2025-11"] == november
    assert totals["2025-12"] == totals["2026-01"] == 0


def test_推移の年額も解約日より後は数えない():
    yearly = {"cycle": "年額", "renewal_date": "2024-11-20"}

    assert get_totals([make_row(**yearly, cancelled_date="2025-11-19")])["2025-11"] == 0
    assert get_totals([make_row(**yearly, cancelled_date="2025-11-20")])["2025-11"] == 1000


def test_来月の予測は来月に支払うものだけを支払日の順に出す():
    rows = [
        make_row(name="月額", renewal_date="2026-01-31"),
        make_row(name="来月の年額", cycle="年額", price=5000, renewal_date="2024-02-10"),
        make_row(name="別の月の年額", cycle="年額", price=9000, renewal_date="2026-03-01"),
    ]

    forecast = calculate_forecast(rows, TODAY)

    assert forecast["month"] == date(2026, 2, 1)
    assert forecast["total"] == 6000
    # 31日の月額は、2月は末日の28日になる
    assert forecast["payments"] == [
        {"name": "来月の年額", "price": 5000, "date": date(2026, 2, 10)},
        {"name": "月額", "price": 1000, "date": date(2026, 2, 28)},
    ]


def test_12月31日の来月は翌年の1月になる():
    rows = [make_row(cycle="年額", renewal_date="2025-01-05")]

    forecast = calculate_forecast(rows, date(2026, 12, 31))

    assert forecast["month"] == date(2027, 1, 1)
    assert forecast["payments"][0]["date"] == date(2027, 1, 5)


@pytest.mark.parametrize(
    ("max_total", "step"),
    [(0, 100), (400, 100), (401, 200), (2000, 500), (2001, 1000), (9_999_999, 5_000_000)],
)
def test_グラフの目盛りは最大の金額が収まる間隔になる(max_total, step):
    assert choose_tick_step(max_total) == step


def test_グラフの棒の高さは金額に比例する():
    bars = build_chart(
        [
            {"month": date(2025, 12, 1), "total": 0},
            {"month": date(2026, 1, 1), "total": 200},
            {"month": date(2026, 2, 1), "total": 400},
        ]
    )["bars"]

    # 400円がいちばん上の目盛りと同じ高さ（200）になる
    assert [bar["height"] for bar in bars] == [0, 100, 200]
    assert [bar["show_year"] for bar in bars] == [True, True, False]


def test_支出が少ない月も棒の高さが0にならない():
    bars = build_chart(
        [
            {"month": date(2025, 12, 1), "total": 0},
            {"month": date(2026, 1, 1), "total": 1},
            {"month": date(2026, 2, 1), "total": 20_000_000},
        ]
    )["bars"]

    # 0円の月は棒を出さず、1円でも支出があれば最小の高さ（3）にする
    assert [bar["height"] for bar in bars] == [0, 3, 200]
    # 棒の下の端は、0円の線（224）にそろう
    assert [bar["y"] + bar["height"] for bar in bars] == [224, 224, 224]


@pytest.mark.parametrize(
    ("amount", "label"),
    [
        (0, "0"),
        (999_999, "999,999"),
        (1_000_000, "100万"),
        (1_234_567, "123.4万"),
        (99_999_999, "9,999.9万"),  # 切り上げて「10,000万」にはしない
        (100_000_000, "1億"),
        (1_299_999_999, "12.9億"),
    ],
)
def test_グラフの金額は100万円以上なら短くする(amount, label):
    assert format_chart_amount(amount) == label


def read_chart(page):
    """一覧画面のグラフから、棒の説明（「2026年1月: 1,000円」）を取り出す。"""
    svg = re.search(r'<svg class="chart".*?</svg>', page, re.DOTALL).group()
    return re.findall(r"<title>(.*?)</title>", svg)


def read_forecast(page):
    """一覧画面の予測の表から、1行ごとに [名前, 支払日, 金額] を取り出す。"""
    table = re.search(r'<table class="forecast">.*?<tbody>(.*?)</tbody>', page, re.DOTALL).group(1)
    return [
        re.findall(r"<td[^>]*>(.*?)</td>", row)
        for row in re.findall(r"<tr>(.*?)</tr>", table, re.DOTALL)
    ]


def test_画面に推移と来月の予測が出る(client):
    post(client, "/new", data=SAMPLE)
    post(client, "/new", data={**SAMPLE, "name": "解約する契約", "price": "500"})
    cancel = {"cancelled_date": "2025-12-31"}
    page = post(client, "/2/cancel", data=cancel, follow_redirects=True).text

    # 解約したものは、解約日までの推移には入り、予測には入らない
    bars = read_chart(page)
    assert len(bars) == 12
    assert bars[0] == "2025年2月: 1,700円"
    assert bars[-2:] == ["2025年12月: 1,700円", "2026年1月: 1,200円"]
    assert "2026年2月の予測: 1,200円" in remove_spans(page)
    assert read_forecast(page) == [["テスト動画", "2026-02-28", "1,200円"]]
    assert "登録した更新日より前も、同じ周期と今の料金で支払っていたもの" in page


def test_予測の表の最後に合計が出る(client):
    post(client, "/new", data=SAMPLE)
    post(client, "/new", data={**SAMPLE, "price": "500"})

    page = client.get("/").text

    footer = re.search(r"<tfoot>.*?</tfoot>", page, re.DOTALL).group()
    assert "合計" in footer
    assert count_cells(footer, "1,700円") == 1


def test_月別の金額の一覧はグラフと同じ内容になる(client):
    # グラフの棒の上では短くなる金額も、一覧では正確に出す
    post(client, "/new", data={**SAMPLE, "price": "1234567"})

    page = client.get("/").text

    table = re.search(r'<table class="monthly">.*?</table>', page, re.DOTALL).group()
    cells = re.findall(r"<td[^>]*>(.*?)</td>", table)
    rows = [f"{month}: {amount}" for month, amount in zip(cells[::2], cells[1::2])]
    assert rows == read_chart(page)
    assert rows[-1] == "2026年1月: 1,234,567円"


def test_カード型になる表は役割と項目名がHTMLにある(client):
    # 理由とメモが空でも、マスの数は見出しと同じにして、読み上げで列がずれないようにする
    post(client, "/new", data={**SAMPLE, "memo": ""})
    post(client, "/new", data={**SAMPLE, "memo": ""})
    cancel = {"cancelled_date": "2026-01-10"}
    page = post(client, "/2/cancel", data=cancel, follow_redirects=True).text

    tables = re.findall(r'<table role="table" class="list.*?</table>', page, re.DOTALL)
    assert len(tables) == 2
    for table in tables:
        headers = re.findall(r'<th role="columnheader"[^>]*>(.*?)</th>', table)
        assert table.count('<td role="cell"') == len(headers)
        # 名前と操作のほかは、見出しと同じ項目名が、同じ順に付く
        assert re.findall(r'<span class="cell-label">(.*?)</span>', table) == headers[1:-1]


def test_高額な月が続いても棒の上の金額は短く正確な金額は説明に出る(client):
    for _ in range(11):
        post(client, "/new", data={**SAMPLE, "price": "9999999"})

    page = client.get("/").text

    labels = re.findall(r'<text class="chart-value"[^>]*>(.*?)</text>', page)
    assert labels == ["1億"] * 12  # 109,999,989円の端数を切り捨てたもの
    assert read_chart(page)[-1] == "2026年1月: 109,999,989円"
    # 左の目盛りも同じ書き方にする
    assert ">2億円</text>" in page


def test_登録がないときは推移と予測を出さない(client):
    page = client.get("/").text

    assert "<svg" not in page
    assert "来月の支出の予測" not in page


def test_すべて0円でも推移と予測を表示できる(client):
    post(client, "/new", data={**SAMPLE, "price": "0"})

    page = client.get("/").text

    assert read_chart(page)[-1] == "2026年1月: 0円"
    assert "2026年2月の予測: 0円" in remove_spans(page)
    assert read_forecast(page) == [["テスト動画", "2026-02-28", "0円"]]


def test_すべて解約しても推移は残り予測は0円になる(client):
    post(client, "/new", data=SAMPLE)
    page = post(client, "/1/cancel", data=CANCEL, follow_redirects=True).text

    assert read_chart(page)[-2:] == ["2025年12月: 1,200円", "2026年1月: 0円"]
    assert "2026年2月の予測: 0円" in remove_spans(page)
    assert "来月に支払うものはありません" in page


CSV_HEADER = "名前,料金,周期,更新日,カテゴリ,メモ,解約日\n"
CSV_ROW = '架空動画,800,月額,2026-01-15,娯楽,"家族,共用",\n'


def upload_csv(client, content):
    return post(client, "/import", {"file": (BytesIO(content), "sample.csv")})


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_CSVで契約中と解約済みを登録(client, encoding):
    assert 'href="/import"' in client.get("/").text
    page = client.get("/import").text
    assert CSV_HEADER in page
    assert read_token(page)
    content = CSV_HEADER + CSV_ROW + "架空学習,6000,年額,2025-01-01,,,2026-01-15"
    response = upload_csv(client, content.encode(encoding))
    assert response.status_code == 302
    active, cancelled = split_page(client.get("/").text)
    assert "架空動画" in active and "家族,共用" in active
    assert "架空学習" in cancelled and "架空学習" not in active


def test_CSVの解約日列を省略できる(client):
    content = "名前,料金,周期,更新日,カテゴリ,メモ\n架空動画,0,月額,2026-01-15,,"
    assert upload_csv(client, content.encode()).status_code == 302
    assert "架空動画" in client.get("/").text


def test_CSVのエラー行を示し全件を中止(client):
    content = (
        CSV_HEADER + CSV_ROW.replace("家族,共用", "家族\n共用")
        + ",-1,週額,2026-02-30,,,\n"
        + "架空学習,500,年額,2025-01-01,,,2026-01-16\n"
        + "列不足,100\n"
    )
    response = upload_csv(client, content.encode())
    assert response.status_code == 400
    assert "4行目：名前" in response.text
    assert "料金は0" in response.text
    assert "支払い周期は" in response.text
    assert "更新日を正しい" in response.text
    assert "5行目：解約日は今日まで" in response.text
    assert "6行目：列数" in response.text
    assert "まだ登録がありません" in client.get("/").text


@pytest.mark.parametrize("content", [
    b"\xff", b"", CSV_HEADER.encode(), CSV_ROW.encode(),
    (CSV_HEADER + '"abc').encode(),
    (CSV_HEADER + CSV_ROW.replace("2026-01-15", "20260115")).encode(),
])
def test_CSVの形式エラー(client, content):
    assert upload_csv(client, content).status_code == 400


def test_CSVにもトークンが必要(client):
    client.get("/import")
    data = {"file": (BytesIO((CSV_HEADER + CSV_ROW).encode()), "sample.csv")}
    assert client.post("/import", data=data).status_code == 400
    assert "まだ登録がありません" in client.get("/").text


@pytest.mark.parametrize("extra", [1, 100_000])
def test_CSVのサイズ超過(client, extra):
    response = upload_csv(client, b"x" * (1024 * 1024 + extra))
    assert response.status_code == 413
    assert "1 MiB" in response.text


def test_CSVはメモ内の改行を除いて1000行まで登録できる(client):
    row = CSV_ROW.replace("家族,共用", "家族\r\n共用")
    content = CSV_HEADER + row * 1000
    response = upload_csv(client, (content + CSV_ROW).encode())
    assert response.status_code == 400
    assert "1000行以内" in response.text
    assert "まだ登録がありません" in client.get("/").text
    assert upload_csv(client, content.encode()).status_code == 302


def test_CSVのエラーは最初の20件まで(client):
    response = upload_csv(client, (CSV_HEADER + "列不足\n" * 21).encode())
    assert response.status_code == 400
    assert response.text.count("行目：列数") == 20
    assert "21行目：列数" in response.text


@pytest.mark.parametrize("field, original, invalid, message", [
    ("renewal_date", "2026-01-15", "0001-01-01", "2000年1月1日以降"),
    ("renewal_date", "2026-01-15", "1999-12-31", "2000年1月1日以降"),
    ("name", "架空動画", "架空\x00動画", "名前に制御文字"),
    ("category", "娯楽", "\t娯楽", "カテゴリに制御文字"),
    ("memo", "家族,共用", "共用\x7f", "メモに制御文字"),
])
def test_CSVとフォームで不正な入力を拒否(client, field, original, invalid, message):
    content = CSV_HEADER + CSV_ROW.replace(original, invalid)
    response = upload_csv(client, content.encode())
    assert response.status_code == 400
    assert message in response.text
    response = post(client, "/new", {**SAMPLE, field: invalid})
    assert response.status_code == 400
    assert message in response.text
    assert "まだ登録がありません" in client.get("/").text


def test_CSVファイル未選択(client):
    response = post(client, "/import", {"file": (BytesIO(), "")})
    assert response.status_code == 400
    assert "CSVを選んでください" in response.text


def test_CSVの不正なトークンを拒否(client):
    client.get("/import")
    data = {
        "csrf_token": "invalid",
        "file": (BytesIO((CSV_HEADER + CSV_ROW).encode()), "sample.csv"),
    }
    assert client.post("/import", data=data).status_code == 400
    assert "まだ登録がありません" in client.get("/").text


def test_CSVの失敗時に既存の契約を保持する(client):
    response = post(client, "/new", {**SAMPLE, "renewal_date": "2000-01-01"})
    assert response.status_code == 302
    before = client.get("/").text
    assert SAMPLE["name"] in before
    content = CSV_HEADER + CSV_ROW + "列不足\n"
    assert upload_csv(client, content.encode()).status_code == 400
    assert client.get("/").text == before
