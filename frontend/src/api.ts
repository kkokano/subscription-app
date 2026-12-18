// バックエンド API との通信をここに集約する。
// 画面からは「どのURLか」を意識せず、関数を呼ぶだけにする。

import type { Status, Subscription, SubscriptionInput, Summary } from "./types"

// API のベース URL。
// - 開発時: ブラウザはホストの localhost:5001（compose のポート公開）を叩く。
// - 本番時: ビルド時に環境変数 VITE_API_BASE_URL で差し替える。
const BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:5001"

// 入力エラーのとき、どの項目が悪いかも一緒に持ち運ぶためのエラー
export class ApiError extends Error {
  fields: Record<string, string>

  constructor(message: string, fields: Record<string, string> = {}) {
    super(message)
    this.fields = fields
  }
}

// 全部の通信がここを通る。失敗したときの扱いを1か所にまとめるため。
async function request<T>(path: string, method = "GET", data?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      headers: data ? { "Content-Type": "application/json" } : undefined,
      // JavaScript のデータを JSON の文字列に変えて送る
      body: data ? JSON.stringify(data) : undefined,
    })
  } catch {
    // fetch が例外を投げるのは、サーバーまで届かなかったとき
    throw new ApiError("サーバーにつながりません。Docker が起動しているか確認してください")
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null)
    throw new ApiError(
      body?.error ?? `うまくいきませんでした（エラー番号 ${res.status}）`,
      body?.fields
    )
  }
  // 204 は「成功したけど中身なし」（削除のとき）
  return res.status === 204 ? (undefined as T) : res.json()
}

const PATH = "/api/subscriptions"

export const fetchSubscriptions = () => request<Subscription[]>(PATH)
export const fetchSummary = () => request<Summary>("/api/summary")

export const createSubscription = (data: SubscriptionInput) =>
  request<Subscription>(PATH, "POST", data)

export const updateSubscription = (id: number, data: SubscriptionInput) =>
  request<Subscription>(`${PATH}/${id}`, "PUT", data)

export const changeStatus = (id: number, status: Status) =>
  request<Subscription>(`${PATH}/${id}`, "PUT", { status })

export const deleteSubscription = (id: number) =>
  request<void>(`${PATH}/${id}`, "DELETE")

export const EXPORT_URL = `${BASE}/api/export`
