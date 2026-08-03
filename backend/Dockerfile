FROM python:3.13-slim

# uv（高速パッケージインストーラ）を導入
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app

# 依存だけ先に入れてレイヤキャッシュを効かせる
COPY pyproject.toml ./
RUN uv pip install --system -r pyproject.toml

COPY . .

ENV FLASK_APP=run.py
EXPOSE 5000

# 起動時にマイグレーションを適用してからアプリを立ち上げる
ENTRYPOINT ["sh", "./entrypoint.sh"]
CMD ["python", "run.py"]
