"""環境変数を Flask 設定へ変換する設定層。

環境ごとに設定クラスを分け、秘密情報はデフォルト値を持たせない
（未設定なら create_app で fail-fast させる）。
"""
import os


class Config:
    """全環境共通のベース設定。"""

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # DB 接続先は環境変数から。デフォルト値（＝認証情報の埋め込み）は持たせない。
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL")
    # 許可する CORS オリジン（カンマ区切り）。空要素は除外。
    CORS_ORIGINS = [
        o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()
    ]


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False


_CONFIG_BY_NAME = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
}


def get_config(name=None):
    """FLASK_ENV（既定: development）に対応する設定クラスを返す。"""
    name = name or os.environ.get("FLASK_ENV", "development")
    return _CONFIG_BY_NAME.get(name, DevelopmentConfig)
