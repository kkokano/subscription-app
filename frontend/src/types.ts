// バックエンドの API が返す形に対応する TypeScript の型。
// これを定義しておくと、存在しないプロパティを触った時などに
// エディタ/ビルドが事前に間違いを教えてくれる（TS の恩恵）。

export type BillingCycle = "monthly" | "yearly"
export type Status = "active" | "canceled"

// サブスク1件。日付はすべて "YYYY-MM-DD" の文字列
export type Subscription = {
  id: number
  name: string
  price: number
  currency: string
  billing_cycle: BillingCycle
  monthly_price: number // 月あたりの金額（年額は12で割った値）
  billing_anchor_date: string | null // 登録した請求日。計算のもとになる
  next_billing_date: string | null // API が計算した次の請求日
  days_until: number | null // 次の請求日まであと何日か
  category: string | null
  status: Status
  canceled_on: string | null
  cancel_url: string | null
  memo: string | null
  created_at: string
  updated_at: string
}

export type CategoryTotal = {
  category: string | null
  monthly_total: number
}

// GET /api/summary のレスポンス（契約中のものだけの集計）
export type Summary = {
  monthly_total: number
  yearly_total: number
  this_month: number
  this_month_total: number
  this_month_count: number
  by_category: CategoryTotal[]
  count: number
  currency: string
}

// 追加・編集フォームから送るデータ（idや日時は含めない）
export type SubscriptionInput = {
  name: string
  price: number | null
  billing_cycle: BillingCycle
  billing_anchor_date: string | null
  category: string | null
  cancel_url: string | null
  memo: string | null
}
