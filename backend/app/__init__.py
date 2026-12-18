"""アプリケーションファクトリ。"""
from flask import Flask

from config import get_config
from .errors import register_error_handlers
from .extensions import db, migrate, cors


def create_app(config_class=None):
    app = Flask(__name__)
    app.config.from_object(config_class or get_config())

    # 秘密情報の未設定を早期に検知（fail-fast）
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("DATABASE_URL が未設定です")

    # 拡張の初期化
    db.init_app(app)
    migrate.init_app(app, db)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    # モデルを読み込む（migrate に認識させるため）
    from . import models  # noqa: F401

    # Blueprint 登録
    from .blueprints.subscriptions import bp as subscriptions_bp
    from .blueprints.summary import bp as summary_bp
    from .blueprints.export import bp as export_bp
    from .blueprints.health import bp as health_bp

    app.register_blueprint(subscriptions_bp)
    app.register_blueprint(summary_bp)
    app.register_blueprint(export_bp)
    app.register_blueprint(health_bp)
    register_error_handlers(app)

    return app
