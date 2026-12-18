"""サブスク管理アプリの本体。画面ごとの処理とデータベースの読み書きをまとめている。"""

import calendar
import csv
import io
import secrets
import sqlite3
import unicodedata
import zlib
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from flask import (
    Flask,
    abort,
    current_app,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

MAX_CSV_BYTES = 1024 * 1024
MAX_CSV_ROWS = 1000
MAX_CSV_ERRORS = 20
CSV_HEADER = ["名前", "料金", "周期", "更新日", "カテゴリ", "メモ", "解約日"]
CYCLES = ["月額", "年額"]
MAX_PRICE = 9_999_999
MAX_NAME_LENGTH = 100
MAX_MEMO_LENGTH = 1000
MAX_CATEGORY_LENGTH = 50
MAX_REASON_LENGTH = 200
UNCATEGORIZED = "未分類"  # カテゴリが空のものを、画面でこう表示する
SOON_DAYS = 7  # 更新日がこの日数以内なら「もうすぐ更新」（当日は「本日更新」）と表示する
HISTORY_MONTHS = 12  # 支出の推移で見せる月数（今月を含む）
CATEGORY_COLOR_COUNT = 8  # カテゴリの色の数。style.cssの .cat-0〜.cat-7 と合わせる

# 推移グラフ（SVG）の寸法。SVGの座標は左上が (0, 0) で、yは下に行くほど大きくなる
CHART_WIDTH = 848
CHART_LEFT = 88  # 棒を描く範囲の左端。これより左に、目盛りの金額を書く
CHART_TOP = 24  # いちばん上の目盛りの高さ。棒の上に金額を書けるように空けておく
CHART_BOTTOM = 224  # 0円の線の高さ。これより下に、月の名前を書く
CHART_BAR_WIDTH = 24
CHART_MIN_BAR_HEIGHT = 3  # 支出が少ない月でも、0円の月と見分けられるようにする
CHART_TICKS = 4  # 0円より上の目盛りの数


# ---- データベース ----


def get_db():
    """データベースへの接続を返す。1回のアクセスの間は同じ接続を使い回す。"""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        # row["name"] のように、列の名前で値を取り出せるようにする
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(error=None):
    """アクセスの処理が終わったら、接続を閉じる。"""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def add_missing_columns(db):
    """古いデータベースに、あとから増えた列を追加する。

    登録済みのものは空文字になる（カテゴリは「未分類」、解約日は「契約中」の意味）。
    """
    columns = [row["name"] for row in db.execute("PRAGMA table_info(subscriptions)")]
    for column in ["category", "cancelled_date", "cancel_reason"]:
        if column not in columns:
            db.execute(f"ALTER TABLE subscriptions ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
    db.commit()


def get_categories():
    """登録済みのカテゴリを、重複なしのリストで返す。フォームの入力候補に使う。"""
    rows = get_db().execute(
        "SELECT DISTINCT category FROM subscriptions WHERE category != '' ORDER BY category"
    )
    return [row["category"] for row in rows]


def get_subscription(subscription_id):
    """サブスクを1件取り出す。見つからなければ404のページを出す。"""
    subscription = get_db().execute(
        "SELECT * FROM subscriptions WHERE id = ?", (subscription_id,)
    ).fetchone()
    if subscription is None:
        abort(404)
    return subscription


# ---- CSRF対策（ほかのサイトから勝手に送信されるのを防ぐ） ----


def load_secret_key(path):
    """セッションの署名に使う秘密鍵を返す。ファイルがなければ、ランダムな鍵を作って保存する。"""
    if not path.exists():
        path.touch(mode=0o600)  # 本人だけが読み書きできるようにする
        path.write_text(secrets.token_hex(32))
    return path.read_text()


def get_csrf_token():
    """フォームに埋め込むトークン（合言葉）を返す。まだなければ作ってセッションに入れる。"""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


def check_csrf_token():
    """POSTのとき、フォームとセッションのトークンが同じか確かめる。違えば400で止める。"""
    if request.method != "POST":
        return
    expected = session.get("csrf_token", "")
    sent = request.form.get("csrf_token", "")
    # compare_digestは日本語の文字列を比べられないので、encodeしてから渡す
    if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
        abort(400, "フォームを確認できませんでした。フォームを開き直して、もう一度送信してください。")


# ---- 入力のチェック ----


def validate_subscription(data):
    """フォームまたはCSVの入力を読み取り、（入力された値, エラー文のリスト）を返す。"""
    values = {
        "name": data.get("name", "").strip(),
        "price": data.get("price", "").strip(),
        "cycle": data.get("cycle", ""),
        "renewal_date": data.get("renewal_date", ""),
        "category": data.get("category", "").strip(),
        # ブラウザは改行を2文字（\r\n）で送るので、1文字にそろえてから数える
        "memo": data.get("memo", "").replace("\r\n", "\n").strip(),
    }
    errors = []

    # stripで先頭や末尾の制御文字が消える前の入力を調べる
    for field, label in (("name", "名前"), ("category", "カテゴリ"), ("memo", "メモ")):
        text = data.get(field, "")
        if field == "memo":
            text = text.replace("\r\n", "").replace("\n", "")
        if any(unicodedata.category(char) == "Cc" for char in text):
            errors.append(f"{label}に制御文字は使えません。")

    if not values["name"]:
        errors.append("名前を入力してください。")
    elif len(values["name"]) > MAX_NAME_LENGTH:
        errors.append(f"名前は{MAX_NAME_LENGTH}文字以内で入力してください。")

    try:
        price = int(values["price"])
    except ValueError:
        errors.append("料金は整数で入力してください。")
    else:
        if 0 <= price <= MAX_PRICE:
            values["price"] = price
        else:
            errors.append(f"料金は0〜{MAX_PRICE:,}円で入力してください。")

    if values["cycle"] not in CYCLES:
        errors.append("支払い周期は月額か年額を選んでください。")

    try:
        # 2026-02-30 のような、存在しない日付もここでエラーになる
        renewal = date.fromisoformat(values["renewal_date"])
        values["renewal_date"] = renewal.isoformat()
        if renewal.year < 2000:
            errors.append("更新日は2000年1月1日以降にしてください。")
    except ValueError:
        errors.append("更新日を正しい日付で入力してください。")

    if values["category"] == UNCATEGORIZED:
        # 「未分類」と入力されたときも、未入力と同じ空文字で保存する
        values["category"] = ""
    if len(values["category"]) > MAX_CATEGORY_LENGTH:
        errors.append(f"カテゴリは{MAX_CATEGORY_LENGTH}文字以内で入力してください。")

    if len(values["memo"]) > MAX_MEMO_LENGTH:
        errors.append(f"メモは{MAX_MEMO_LENGTH}文字以内で入力してください。")

    return values, errors


def validate_cancellation(data, today):
    """解約の入力を読み取り、（入力された値, エラー文のリスト）を返す。"""
    values = {
        "cancelled_date": data.get("cancelled_date", ""),
        "cancel_reason": data.get("cancel_reason", "").strip(),
    }
    errors = []

    try:
        cancelled_date = date.fromisoformat(values["cancelled_date"])
    except ValueError:
        errors.append("解約日を正しい日付で入力してください。")
    else:
        values["cancelled_date"] = cancelled_date.isoformat()
        # 記録するとすぐ合計から外れるので、まだ来ていない日付は受け付けない
        if cancelled_date > today:
            errors.append("解約日は今日までの日付で入力してください。")

    if len(values["cancel_reason"]) > MAX_REASON_LENGTH:
        errors.append(f"理由は{MAX_REASON_LENGTH}文字以内で入力してください。")

    return values, errors


def read_csv(content, today):
    """全行を確認し、登録するデータとエラーを返す。"""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], ["CSVをUTF-8で保存してください。"]

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    rows = []
    errors = []
    line = 1
    try:
        header = next(reader, None)
        if header not in (CSV_HEADER, CSV_HEADER[:-1]):
            return [], ["1行目のヘッダーを見本に合わせてください。"]

        row_count = 0
        while len(errors) < MAX_CSV_ERRORS:
            # メモに改行があっても、データが始まる行を示す
            line = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                break
            row_count += 1
            if row_count > MAX_CSV_ROWS:
                errors.append(f"ヘッダーを除いて{MAX_CSV_ROWS}行以内にしてください。")
                break
            if not row:
                continue
            if len(row) != len(header):
                errors.append(f"{line}行目：列数をヘッダーと合わせてください。")
                continue

            name, price, cycle, renewal, category, memo = row[:6]
            cancelled = row[6] if len(row) == 7 else ""
            values, reasons = validate_subscription({
                "name": name, "price": price, "cycle": cycle,
                "renewal_date": renewal, "category": category, "memo": memo,
            })
            values["cancelled_date"] = cancelled
            if cancelled:
                cancel_values, cancel_errors = validate_cancellation(values, today)
                values.update(cancel_values)
                reasons.extend(cancel_errors)

            # fromisoformatはハイフンのない日付なども受け付ける
            if renewal != values["renewal_date"]:
                reasons.append("更新日はYYYY-MM-DD形式で入力してください。")
            if cancelled != values["cancelled_date"]:
                reasons.append("解約日はYYYY-MM-DD形式で入力してください。")
            if reasons:
                errors.append(f"{line}行目：" + "".join(reasons))
            else:
                rows.append(values)
    except csv.Error:
        errors.append(f"{line}行目：CSVの引用符や項目の長さを確認してください。")

    if not rows and not errors:
        errors.append("2行目以降に登録するデータを入力してください。")
    return rows, errors


# ---- 料金の計算 ----


def calculate_monthly_total(subscriptions):
    """月額の合計（円）を返す。年額のものは12で割り、1か月あたりの料金にして足す。"""
    monthly_sum = sum(row["price"] for row in subscriptions if row["cycle"] == "月額")
    yearly_sum = sum(row["price"] for row in subscriptions if row["cycle"] == "年額")
    # 1件ずつ丸めると誤差がたまるので、年額は全部足してから12で割る。
    # 先に6（12の半分）を足して切り捨てると、1円未満の四捨五入になる
    return monthly_sum + (yearly_sum + 6) // 12


def calculate_yearly_cost(subscriptions):
    """1年あたりの料金の合計（円）を返す。割り算がないので、丸めずに正確に比べられる。"""
    return sum(
        row["price"] * 12 if row["cycle"] == "月額" else row["price"] for row in subscriptions
    )


def calculate_percent(part, total):
    """partがtotalに占める割合（%）を、小数第2位で四捨五入して返す。"""
    if total == 0:
        # 全部が0円のときは、0で割らないように0%とする
        return Decimal("0.0")
    # 小数の書式（:.1f）で丸めると6.25が6.2になるので、Decimalで四捨五入する
    return (Decimal(part * 100) / total).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def calculate_category_breakdown(subscriptions):
    """カテゴリごとの件数、月額の合計、全体に占める割合（%）を、金額の多い順のリストで返す。"""
    # カテゴリの名前ごとに、サブスクを分ける
    groups = {}
    for subscription in subscriptions:
        category = subscription["category"] or UNCATEGORIZED
        groups.setdefault(category, []).append(subscription)

    total_cost = calculate_yearly_cost(subscriptions)
    breakdown = []
    for category, rows in groups.items():
        # 順番と割合は、月額に丸める前の1年あたりの料金で計算する
        yearly_cost = calculate_yearly_cost(rows)
        breakdown.append(
            {
                "category": category,
                "count": len(rows),
                "monthly_total": calculate_monthly_total(rows),
                "yearly_cost": yearly_cost,
                "percent": calculate_percent(yearly_cost, total_cost),
            }
        )
    # 金額が同じときは、カテゴリの名前の順にする
    return sorted(breakdown, key=lambda row: (-row["yearly_cost"], row["category"]))


# ---- 更新日の計算 ----


def add_months(start, months):
    """startのmonthsか月後の日付を返す。同じ日がない月では、その月の末日にする。"""
    # 1月を0として通し番号で数えると、年をまたぐ計算も割り算だけで済む
    years, month_index = divmod(start.month - 1 + months, 12)
    year = start.year + years
    month = month_index + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(start.day, last_day))


def calculate_next_renewal(registered_date, cycle, today):
    """登録された更新日を支払い周期ごとに進めて、今日以降で最初の更新日を返す。

    登録された日が今日か未来なら、そのまま返す。
    同じ日がない月では、その月の末日を更新日とする。
    - 1月31日の月額: 2月28日（うるう年は29日）、3月31日、4月30日、…
    - 2月29日の年額: うるう年でない年は2月28日、うるう年は2月29日
    """
    months_per_cycle = 12 if cycle == "年額" else 1
    next_date = registered_date
    count = 0
    while next_date < today:
        count += 1
        # 前回の更新日からではなく、いつも登録された日から数える。
        # 前回から数えると、1月31日→2月28日→3月28日のように日がずれてしまう
        next_date = add_months(registered_date, months_per_cycle * count)
    return next_date


def add_renewal_info(subscriptions, today):
    """次の更新日と残り日数を付けて、次の更新日の早い順に並べたリストを返す。

    データベースの更新日は書き換えず、一覧を開くたびに計算する。
    """
    rows = []
    for subscription in subscriptions:
        registered_date = date.fromisoformat(subscription["renewal_date"])
        next_renewal = calculate_next_renewal(registered_date, subscription["cycle"], today)
        days_left = (next_renewal - today).days
        rows.append(
            {
                **dict(subscription),
                "next_renewal": next_renewal,
                "days_left": days_left,
                "is_soon": days_left <= SOON_DAYS,
            }
        )
    # 次の更新日が同じときは、登録した順（idの順）にする
    return sorted(rows, key=lambda row: (row["next_renewal"], row["id"]))


# ---- 支出の推移と予測 ----


def find_payment_date(subscription, month_start):
    """その月（month_startは月の1日）に支払いがあれば支払日を、なければNoneを返す。

    月額は毎月、年額は登録された更新日と同じ月に、1回だけ支払う。
    開始日の記録はないので、登録された更新日より前も同じ周期で支払っていたものとする。
    """
    registered_date = date.fromisoformat(subscription["renewal_date"])
    # 登録された更新日の月から何か月後か。前の月ならマイナスになる
    months = (month_start.year - registered_date.year) * 12 + (
        month_start.month - registered_date.month
    )
    if subscription["cycle"] == "年額" and months % 12 != 0:
        return None

    payment_date = add_months(registered_date, months)
    cancelled_date = subscription["cancelled_date"]
    # 解約日より後の支払いはない。解約日と同じ日の支払いは、あったものとして数える
    if cancelled_date and payment_date > date.fromisoformat(cancelled_date):
        return None
    return payment_date


def list_payments(subscriptions, month_start):
    """その月に発生する支払いを、支払日の早い順のリストで返す。"""
    payments = []
    for subscription in subscriptions:
        payment_date = find_payment_date(subscription, month_start)
        if payment_date is not None:
            payments.append(
                {
                    "name": subscription["name"],
                    "price": subscription["price"],
                    "date": payment_date,
                }
            )
    return sorted(payments, key=lambda payment: (payment["date"], payment["name"]))


def calculate_spending_history(subscriptions, today):
    """今月までの12か月について、月ごとの支出の合計を、古い順のリストで返す。"""
    this_month = today.replace(day=1)
    history = []
    for months_ago in reversed(range(HISTORY_MONTHS)):
        month = add_months(this_month, -months_ago)
        total = sum(payment["price"] for payment in list_payments(subscriptions, month))
        history.append({"month": month, "total": total})
    return history


def calculate_forecast(active_subscriptions, today):
    """来月の支払いの内訳と合計を返す。契約中のものだけを渡して使う。"""
    next_month = add_months(today.replace(day=1), 1)
    payments = list_payments(active_subscriptions, next_month)
    return {
        "month": next_month,
        "payments": payments,
        "total": sum(payment["price"] for payment in payments),
    }


def choose_tick_step(max_total):
    """グラフの目盛りの間隔（円）を、100、200、500、1000、2000、…の中から選ぶ。

    いちばん上の目盛りが、最大の金額以上になる最小の間隔を返す。
    最小が100円なので、全部0円のときも、あとで0で割ることはない。
    """
    base = 100
    while True:
        for step in [base, base * 2, base * 5]:
            if step * CHART_TICKS >= max_total:
                return step
        base *= 10


def format_chart_amount(amount):
    """グラフに書く金額を返す。100万円以上は、隣の月と重ならないように「123.4万」と短くする。

    小数第2位から先は切り捨てる。四捨五入すると、1億円の手前が「10,000万」になってしまう。
    """
    if amount < 1_000_000:
        return f"{amount:,}"
    if amount < 100_000_000:
        unit, unit_name = 10_000, "万"
    else:
        unit, unit_name = 100_000_000, "億"
    # 小数の誤差が出ないように、整数のまま、単位の10分の1がいくつ入るかを数える
    whole, tenth = divmod(amount // (unit // 10), 10)
    decimal = f".{tenth}" if tenth else ""
    return f"{whole:,}{decimal}{unit_name}"


def build_chart(history):
    """月ごとの支出から、棒グラフを描くための座標を計算する。"""
    step = choose_tick_step(max(row["total"] for row in history))
    axis_max = step * CHART_TICKS

    def to_y(amount):
        """金額を、SVGの縦の位置に直す。"""
        return round(CHART_BOTTOM - (CHART_BOTTOM - CHART_TOP) * amount / axis_max, 1)

    slot_width = (CHART_WIDTH - CHART_LEFT) / len(history)  # 1か月分の横幅
    bars = []
    for index, row in enumerate(history):
        height = round(CHART_BOTTOM - to_y(row["total"]), 1)
        if row["total"] > 0:
            height = max(height, CHART_MIN_BAR_HEIGHT)
        bars.append(
            {
                **row,
                "center": round(CHART_LEFT + slot_width * (index + 0.5), 1),
                "y": round(CHART_BOTTOM - height, 1),
                "height": height,
                "label": format_chart_amount(row["total"]),
                # 年は、左端と1月にだけ書く
                "show_year": index == 0 or row["month"].month == 1,
            }
        )
    ticks = [
        {"label": format_chart_amount(step * n), "y": to_y(step * n)}
        for n in range(CHART_TICKS + 1)
    ]
    return {
        "width": CHART_WIDTH,
        "left": CHART_LEFT,
        "bottom": CHART_BOTTOM,
        "bar_width": CHART_BAR_WIDTH,
        "bars": bars,
        "ticks": ticks,
    }


# ---- 表示の補助 ----


def choose_category_class(category):
    """カテゴリの色を決めるCSSのクラス名（cat-0〜cat-7）を返す。未分類はグレーのcat-none。

    名前だけから計算するので、並び順や件数が変わっても、同じカテゴリはいつも同じ色になる。
    色の数には限りがあるので、違うカテゴリが同じ色になることもある。
    """
    if not category or category == UNCATEGORIZED:
        return "cat-none"
    # Pythonのhash()は起動するたびに値が変わるので、いつも同じ値になるcrc32を使う
    return f"cat-{zlib.crc32(category.encode()) % CATEGORY_COLOR_COUNT}"


# ---- アプリと画面 ----


def render_form(title, values, errors):
    """登録と編集で共通のフォームを表示する。"""
    return render_template(
        "form.html",
        title=title,
        values=values,
        errors=errors,
        cycles=CYCLES,
        categories=get_categories(),
    )


def render_cancel_form(subscription, values, errors, today):
    """解約日と理由を入力する、解約の確認画面を表示する。"""
    return render_template(
        "cancel.html", subscription=subscription, values=values, errors=errors, today=today
    )


def create_app(database=None, get_today=date.today):
    """アプリを作る。

    テストのときは、databaseに別のファイルを、get_todayに決まった日付を返す関数を指定する。
    """
    app = Flask(__name__)

    if database is None:
        # ふだんは instance/subscriptions.db に保存する（Gitには入れない）
        Path(app.instance_path).mkdir(exist_ok=True)
        database = Path(app.instance_path) / "subscriptions.db"
    app.config["DATABASE"] = database

    # 秘密鍵は、データベースと同じフォルダの secret_key に保存する
    app.config["SECRET_KEY"] = load_secret_key(Path(database).with_name("secret_key"))
    # ほかのサイトからのPOSTには、セッションのCookieを付けない
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    # すべてのPOSTを、画面ごとの処理の前にチェックする
    app.before_request(check_csrf_token)
    # テンプレートの中で使えるようにする
    app.jinja_env.globals["csrf_token"] = get_csrf_token
    app.jinja_env.globals["MAX_CSV_ROWS"] = MAX_CSV_ROWS
    app.jinja_env.globals["MAX_CSV_ERRORS"] = MAX_CSV_ERRORS
    app.jinja_env.globals["MAX_NAME_LENGTH"] = MAX_NAME_LENGTH
    app.jinja_env.globals["MAX_MEMO_LENGTH"] = MAX_MEMO_LENGTH
    app.jinja_env.globals["MAX_CATEGORY_LENGTH"] = MAX_CATEGORY_LENGTH
    app.jinja_env.globals["MAX_REASON_LENGTH"] = MAX_REASON_LENGTH
    app.jinja_env.globals["UNCATEGORIZED"] = UNCATEGORIZED
    app.jinja_env.globals["SOON_DAYS"] = SOON_DAYS
    # {{ category | category_class }} のように書いて使う
    app.jinja_env.filters["category_class"] = choose_category_class

    app.teardown_appcontext(close_db)

    # 表がまだなければ作る。前からある表に足りない列があれば、追加する
    with app.app_context(), app.open_resource("schema.sql") as file:
        get_db().executescript(file.read().decode("utf-8"))
        add_missing_columns(get_db())

    @app.get("/")
    def index():
        """契約中の一覧、月額の合計、カテゴリごとの内訳、支出の推移と予測、解約済みの一覧。

        契約中は次の更新日の早い順、解約済みは解約日の新しい順に並べる。
        """
        # 1回でまとめて取り出し、解約日が空かどうかで契約中と解約済みに分ける。
        # この並び順は解約済みのためのもの。契約中はadd_renewal_infoで並べ直す
        rows = get_db().execute(
            "SELECT * FROM subscriptions ORDER BY cancelled_date DESC, id DESC"
        ).fetchall()
        # 合計、内訳、次の更新日、来月の予測は、契約中のものだけで計算する
        active = [row for row in rows if not row["cancelled_date"]]
        cancelled = [row for row in rows if row["cancelled_date"]]
        today = get_today()
        return render_template(
            "index.html",
            subscriptions=add_renewal_info(active, today),
            cancelled=cancelled,
            monthly_total=calculate_monthly_total(active),
            breakdown=calculate_category_breakdown(active),
            # 推移には、解約済みのものの解約日までの支払いも入れる
            chart=build_chart(calculate_spending_history(rows, today)),
            forecast=calculate_forecast(active, today),
            # 年額のものが1件でもあれば、月額に換算したことを画面で説明する
            has_yearly=any(row["cycle"] == "年額" for row in active),
        )

    # CSRFチェックでフォームを読み込む前に、送信全体にも上限を設ける
    app.config["MAX_CONTENT_LENGTH"] = MAX_CSV_BYTES + 64 * 1024

    @app.errorhandler(413)
    def too_large(error):
        if request.endpoint == "import_csv":
            return render_template("import.html", errors=["CSVは1 MiB以内にしてください。"]), 413
        return error

    @app.route("/import", methods=["GET", "POST"])
    def import_csv():
        """CSVに誤りがなければ、全件をまとめて登録する。"""
        if request.method == "GET":
            return render_template("import.html", errors=[])

        upload = request.files.get("file")
        if not upload:
            return render_template("import.html", errors=["CSVを選んでください。"]), 400
        content = upload.read(MAX_CSV_BYTES + 1)
        if len(content) > MAX_CSV_BYTES:
            abort(413)

        rows, errors = read_csv(content, get_today())
        if errors:
            return render_template("import.html", errors=errors), 400

        with get_db() as db:
            db.executemany(
                """
                INSERT INTO subscriptions (name, price, cycle, renewal_date, category, memo, cancelled_date)
                VALUES (:name, :price, :cycle, :renewal_date, :category, :memo, :cancelled_date)
                """,
                rows,
            )
        return redirect(url_for("index"))

    @app.route("/new", methods=["GET", "POST"])
    def new():
        """登録。GETなら空のフォームを出し、POSTなら保存する。"""
        if request.method == "GET":
            return render_form("サブスクの登録", values={}, errors=[])

        values, errors = validate_subscription(request.form)
        if errors:
            # 入力した内容を残したまま、フォームを出し直す
            return render_form("サブスクの登録", values, errors), 400

        db = get_db()
        db.execute(
            """
            INSERT INTO subscriptions (name, price, cycle, renewal_date, category, memo)
            VALUES (:name, :price, :cycle, :renewal_date, :category, :memo)
            """,
            values,
        )
        db.commit()
        return redirect(url_for("index"))

    @app.route("/<int:subscription_id>/edit", methods=["GET", "POST"])
    def edit(subscription_id):
        """編集。GETなら今の内容が入ったフォームを出し、POSTなら上書きする。"""
        subscription = get_subscription(subscription_id)
        if request.method == "GET":
            return render_form("サブスクの編集", values=subscription, errors=[])

        values, errors = validate_subscription(request.form)
        if errors:
            return render_form("サブスクの編集", values, errors), 400

        db = get_db()
        db.execute(
            """
            UPDATE subscriptions
            SET name = :name, price = :price, cycle = :cycle,
                renewal_date = :renewal_date, category = :category, memo = :memo
            WHERE id = :id
            """,
            {**values, "id": subscription_id},
        )
        db.commit()
        return redirect(url_for("index"))

    @app.route("/<int:subscription_id>/delete", methods=["GET", "POST"])
    def delete(subscription_id):
        """削除。GETなら確認の画面を出し、POSTなら実際に削除する。"""
        subscription = get_subscription(subscription_id)
        if request.method == "GET":
            return render_template("delete.html", subscription=subscription)

        db = get_db()
        db.execute("DELETE FROM subscriptions WHERE id = ?", (subscription_id,))
        db.commit()
        return redirect(url_for("index"))

    @app.route("/<int:subscription_id>/cancel", methods=["GET", "POST"])
    def cancel(subscription_id):
        """解約。GETなら解約日と理由を入力する確認の画面を出し、POSTなら記録する。"""
        subscription = get_subscription(subscription_id)
        if subscription["cancelled_date"]:
            # すでに解約済みなら、前の記録を上書きしないように一覧へ戻す
            return redirect(url_for("index"))

        today = get_today()
        if request.method == "GET":
            # 解約日には、はじめから今日の日付を入れておく
            values = {"cancelled_date": today.isoformat(), "cancel_reason": ""}
            return render_cancel_form(subscription, values, [], today)

        values, errors = validate_cancellation(request.form, today)
        if errors:
            return render_cancel_form(subscription, values, errors, today), 400

        db = get_db()
        # 上で確かめたあとに別のリクエストが先に解約しても、その記録を上書きしないように、
        # 契約中（解約日が空）のときだけ書き込む
        db.execute(
            """
            UPDATE subscriptions
            SET cancelled_date = :cancelled_date, cancel_reason = :cancel_reason
            WHERE id = :id AND cancelled_date = ''
            """,
            {**values, "id": subscription_id},
        )
        db.commit()
        return redirect(url_for("index"))

    @app.route("/<int:subscription_id>/restore", methods=["GET", "POST"])
    def restore(subscription_id):
        """解約の取り消し。GETなら確認の画面を出し、POSTなら契約中に戻す。"""
        subscription = get_subscription(subscription_id)
        if not subscription["cancelled_date"]:
            # 契約中のものは、取り消す記録がないので一覧へ戻す
            return redirect(url_for("index"))
        if request.method == "GET":
            return render_template("restore.html", subscription=subscription)

        db = get_db()
        # 解約日を空にすると、契約中の扱いに戻る。解約と同じように、解約済みのときだけ書き込む
        db.execute(
            """
            UPDATE subscriptions
            SET cancelled_date = '', cancel_reason = ''
            WHERE id = ? AND cancelled_date != ''
            """,
            (subscription_id,),
        )
        db.commit()
        return redirect(url_for("index"))

    return app
