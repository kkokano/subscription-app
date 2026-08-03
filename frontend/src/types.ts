// バックエンドの API が返す形に対応する TypeScript の型。
// これを定義しておくと、存在しないプロパティを触った時などに
// エディタ/ビルドが事前に間違いを教えてくれる（TS の恩恵）。

export type BillingCycle = "monthly" | "yearly"

// subscriptions テーブル1件に対応
export type Subscription = {
  id: number
  name: string
  price: number
  currency: string
  billing_cycle: BillingCycle
  next_billing_date: string | null
  category: string | null
  created_at: string
  updated_at: string
}

// GET /api/summary のレスポンス
export type Summary = {
  monthly_total: number
  yearly_total: number
  count: number
  currency: string
}

// 追加・編集フォームから送るデータ（idや日時は含めない）
export type SubscriptionInput = {
  name: string
  price: number
  billing_cycle: BillingCycle
  next_billing_date: string | null
  category: string | null
}
