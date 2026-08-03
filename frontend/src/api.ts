// バックエンド API との通信をここに集約する。
// 画面(App.tsx)からは「どのURLか」を意識せず、関数を呼ぶだけにする。

import type { Subscription, Summary, SubscriptionInput } from "./types"

// API のベース URL。
// - 開発時: ブラウザはホストの localhost:5001（compose のポート公開）を叩く。
// - 本番時: ビルド時に環境変数 VITE_API_BASE_URL で差し替える
//   （AWS では React と API が別ドメインになるため）。
const BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:5001"

// --- 読み取り系 ---

export async function fetchSubscriptions(): Promise<Subscription[]> {
  const res = await fetch(`${BASE}/api/subscriptions`)
  if (!res.ok) throw new Error(`一覧の取得に失敗しました (${res.status})`)
  return res.json()
}

export async function fetchSummary(): Promise<Summary> {
  const res = await fetch(`${BASE}/api/summary`)
  if (!res.ok) throw new Error(`集計の取得に失敗しました (${res.status})`)
  return res.json()
}

// --- 書き込み系 ---

export async function createSubscription(
  data: SubscriptionInput
): Promise<Subscription> {
  const res = await fetch(`${BASE}/api/subscriptions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  })
  if (!res.ok) throw new Error(`追加に失敗しました (${res.status})`)
  return res.json()
}

export async function updateSubscription(
  id: number,
  data: SubscriptionInput
): Promise<Subscription> {
  const res = await fetch(`${BASE}/api/subscriptions/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  })
  if (!res.ok) throw new Error(`更新に失敗しました (${res.status})`)
  return res.json()
}

export async function deleteSubscription(id: number): Promise<void> {
  const res = await fetch(`${BASE}/api/subscriptions/${id}`, {
    method: "DELETE",
  })
  if (!res.ok) throw new Error(`削除に失敗しました (${res.status})`)
}
