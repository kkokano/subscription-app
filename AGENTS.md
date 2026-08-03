# AGENTS.md — Substrack

このファイルを Codex を含む開発エージェント向けの継続的な作業指示の正本とする。作業前に本ファイルと `docs/spec.md` を読む。

## プロジェクト概要

個人向けサブスク支出管理アプリ。現在はフェーズ1（MVP）を開発中。機能・受け入れ条件の正本は `docs/spec.md` とする。

## 開発者と学習目標

- 開発者は Flask / Docker / PostgreSQL / SQLAlchemy を扱った経験がある。
- React と AWS は学習中であり、この2つを本プロジェクトの主な学習対象とする。
- React と AWS に関する変更は、コードだけでなく「なぜそうするか」を短く説明する。
- Flask / DB / Docker の説明は簡潔でよい。
- 開発者がレビューできるよう、意図の読み取れる小さな変更を優先する。

## 進め方

1. `docs/spec.md` を仕様の正本とする。
2. 1機能ずつ小さく変更し、動作確認してから次へ進む。
3. 大きな一括書き換えや技術スタック変更は、理由・影響・移行コストを示してユーザーの承認を得る。
4. 「動いた」と主張するときは、テスト・ログ・画面などの証拠を示す。
5. コミット・プッシュ・GitHub公開は、ユーザーが明示的に依頼したときだけ行う。

## 現在の技術構成

| レイヤー | 技術 |
|---|---|
| フロントエンド | React + TypeScript + Vite |
| バックエンドAPI | Flask + flask-sqlalchemy + flask-migrate |
| データベース | PostgreSQL |
| ローカル環境 | Docker / Docker Compose |
| AWS検証環境 | EC2（Ubuntu） |

- フェーズ1では現在の React + Flask + PostgreSQL を維持する。置き換えは別途承認がない限り行わない。
- AWS上の本番用コンテナ構成、公開方法、HTTPS、DB配置は未確定。ローカル開発用設定をそのまま本番扱いしない。
- EC2へのSSH接続確認は、アプリのデプロイ完了を意味しない。

## 実装規約

- Flask はアプリケーションファクトリ + Blueprint 方式を維持する。
- 日時は timezone-aware なUTCで保存し、`datetime.utcnow()` は使わない。
- 認証情報や環境依存値をソースコードへ埋め込まない。必須設定は不足時に失敗させる。
- ローカル開発用のDB接続先・CORS・Flask設定は `compose.development.yml` の固定値を使い、`.env` の事前コピーを要求しない。
- AWS公開時の認証情報や環境依存値は、ローカル開発用の固定値を流用せず、デプロイ構成を決める段階で安全な渡し方を定める。
- バックエンド変更には可能な範囲で `backend/tests/` のpytestを添える。
- 秘密鍵、パスワード、APIキーをリポジトリへ追加しない。
- 応答とプロジェクト内の説明文は日本語を基本とする。

## 開発と本番の境界

- `compose.development.yml`、Vite開発サーバー、Flask開発サーバーはローカル開発用とする。
- AWSで公開する際は、フロントエンドを本番ビルドし、FlaskはGunicorn等の本番用WSGIサーバーで起動する。
- 公開前に、セキュリティグループ、DBの非公開化、CORSまたは同一オリジン化、秘密情報の渡し方を確認する。
- フェーズ1は認証機能を含まないため、個人データを入れた状態で無制限に一般公開しない。

## ローカル起動

```sh
# db + backend + frontend を起動
docker compose -f compose.development.yml up -d

# 停止（DBデータは残す）
docker compose -f compose.development.yml down

# 停止してDBデータも削除
docker compose -f compose.development.yml down -v
```

- フロントエンド: `http://localhost:5173`
- バックエンドAPI: `http://localhost:5001/api/...`
- PostgreSQL（ホスト側）: `localhost:5433`

## 現在確認済みの範囲

2026-07-14時点で、バックエンドのヘルスチェック、サブスクリプションCRUD、サマリー計算の動作確認記録がある。現在の作業で再確認していない限り、最新状態でも成功すると断定しない。
