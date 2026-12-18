"""API のエラーを JSON でそろえて返す。"""
from flask import jsonify
from werkzeug.exceptions import HTTPException


class ValidationError(Exception):
    """入力エラー。fields は {項目名: 理由} で、画面は該当する欄の下に理由を出す。"""

    def __init__(self, fields):
        super().__init__("入力内容を確認してください")
        self.fields = fields


def register_error_handlers(app):
    @app.errorhandler(ValidationError)
    def handle_validation(e):
        return jsonify({"error": str(e), "fields": e.fields}), 400

    @app.errorhandler(HTTPException)
    def handle_http(e):
        return jsonify({"error": e.description}), e.code
