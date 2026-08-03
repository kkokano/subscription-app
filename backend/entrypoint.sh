#!/bin/sh
set -e

# DB のテーブルを最新のマイグレーションに合わせてから起動する。
# （DB が起動済みかは compose の depends_on: healthcheck が保証する）
flask db upgrade

exec "$@"
