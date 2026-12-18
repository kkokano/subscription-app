"""サブスク管理アプリの本体。画面ごとの処理とデータベースの読み書きをまとめている。"""

import calendar
import secrets
import sqlite3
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

CYCLES = ["月額", "年額"]
MAX_PRICE = 9_999_999
MAX_NAME_LENGTH = 100
MAX_MEMO_LENGTH = 1000
MAX_CATEGORY_LENGTH = 50
UNCATEGORIZED = "未分類"  # カテゴリが空のものを、画面でこう表示する
SOON_DAYS = 7  # 更新日がこの日数以内なら「もうすぐ更新」（当日は「本日更新」）と表示する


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


def add_category_column(db):
    """カテゴリの列がない古いデータベースに、列を追加する。登録済みのものは空（未分類）になる。"""
    columns = [row["name"] for row in db.execute("PRAGMA table_info(subscriptions)")]
    if "category" not in columns:
        db.execute("ALTER TABLE subscriptions ADD COLUMN category TEXT NOT NULL DEFAULT ''")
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


def read_form():
    """フォームの入力を読み取り、（入力された値, エラー文のリスト）を返す。"""
    values = {
        "name": request.form.get("name", "").strip(),
        "price": request.form.get("price", "").strip(),
        "cycle": request.form.get("cycle", ""),
        "renewal_date": request.form.get("renewal_date", ""),
        "category": request.form.get("category", "").strip(),
        # ブラウザは改行を2文字（\r\n）で送るので、1文字にそろえてから数える
        "memo": request.form.get("memo", "").replace("\r\n", "\n").strip(),
    }
    errors = []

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
        values["renewal_date"] = date.fromisoformat(values["renewal_date"]).isoformat()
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
    app.jinja_env.globals["MAX_NAME_LENGTH"] = MAX_NAME_LENGTH
    app.jinja_env.globals["MAX_MEMO_LENGTH"] = MAX_MEMO_LENGTH
    app.jinja_env.globals["MAX_CATEGORY_LENGTH"] = MAX_CATEGORY_LENGTH
    app.jinja_env.globals["UNCATEGORIZED"] = UNCATEGORIZED

    app.teardown_appcontext(close_db)

    # 表がまだなければ作る。前からある表にカテゴリの列がなければ、追加する
    with app.app_context(), app.open_resource("schema.sql") as file:
        get_db().executescript(file.read().decode("utf-8"))
        add_category_column(get_db())

    @app.get("/")
    def index():
        """一覧、月額の合計、カテゴリごとの内訳。一覧は次の更新日の早い順に並べる。"""
        subscriptions = get_db().execute("SELECT * FROM subscriptions").fetchall()
        return render_template(
            "index.html",
            subscriptions=add_renewal_info(subscriptions, get_today()),
            monthly_total=calculate_monthly_total(subscriptions),
            breakdown=calculate_category_breakdown(subscriptions),
            # 年額のものが1件でもあれば、月額に換算したことを画面で説明する
            has_yearly=any(row["cycle"] == "年額" for row in subscriptions),
        )

    @app.route("/new", methods=["GET", "POST"])
    def new():
        """登録。GETなら空のフォームを出し、POSTなら保存する。"""
        if request.method == "GET":
            return render_form("サブスクの登録", values={}, errors=[])

        values, errors = read_form()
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

        values, errors = read_form()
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

    return app
