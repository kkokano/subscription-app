"""サブスク管理アプリの本体。画面ごとの処理とデータベースの読み書きをまとめている。"""

import secrets
import sqlite3
from datetime import date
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


# ---- アプリと画面 ----


def create_app(database=None):
    """アプリを作る。テストのときは、databaseに別のファイルを指定する。"""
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

    app.teardown_appcontext(close_db)

    # 表がまだなければ作る
    with app.app_context(), app.open_resource("schema.sql") as file:
        get_db().executescript(file.read().decode("utf-8"))

    @app.get("/")
    def index():
        """一覧と月額の合計。一覧は更新日の早い順に並べる。"""
        subscriptions = get_db().execute(
            "SELECT * FROM subscriptions ORDER BY renewal_date, id"
        ).fetchall()
        return render_template(
            "index.html",
            subscriptions=subscriptions,
            monthly_total=calculate_monthly_total(subscriptions),
            # 年額のものが1件でもあれば、月額に換算したことを画面で説明する
            has_yearly=any(row["cycle"] == "年額" for row in subscriptions),
        )

    @app.route("/new", methods=["GET", "POST"])
    def new():
        """登録。GETなら空のフォームを出し、POSTなら保存する。"""
        if request.method == "GET":
            return render_template(
                "form.html", title="サブスクの登録", values={}, errors=[], cycles=CYCLES
            )

        values, errors = read_form()
        if errors:
            # 入力した内容を残したまま、フォームを出し直す
            return render_template(
                "form.html", title="サブスクの登録", values=values, errors=errors, cycles=CYCLES
            ), 400

        db = get_db()
        db.execute(
            """
            INSERT INTO subscriptions (name, price, cycle, renewal_date, memo)
            VALUES (:name, :price, :cycle, :renewal_date, :memo)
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
            return render_template(
                "form.html", title="サブスクの編集", values=subscription, errors=[], cycles=CYCLES
            )

        values, errors = read_form()
        if errors:
            return render_template(
                "form.html", title="サブスクの編集", values=values, errors=errors, cycles=CYCLES
            ), 400

        db = get_db()
        db.execute(
            """
            UPDATE subscriptions
            SET name = :name, price = :price, cycle = :cycle,
                renewal_date = :renewal_date, memo = :memo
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
