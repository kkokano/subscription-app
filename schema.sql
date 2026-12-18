-- サブスク1件を1行で保存する表
CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,          -- 名前
    price INTEGER NOT NULL,      -- 料金（円）
    cycle TEXT NOT NULL,         -- 支払い周期（「月額」か「年額」）
    renewal_date TEXT NOT NULL,  -- 更新日（例: 2026-01-31）
    memo TEXT NOT NULL,          -- メモ（なければ空文字）
    category TEXT NOT NULL DEFAULT '',  -- カテゴリ（空文字は「未分類」）
    cancelled_date TEXT NOT NULL DEFAULT '',  -- 解約日（空文字は「契約中」）
    cancel_reason TEXT NOT NULL DEFAULT ''  -- 解約の理由（なければ空文字）
);
