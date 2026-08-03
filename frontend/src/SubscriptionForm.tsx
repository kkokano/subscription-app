import { useEffect, useState } from "react"
import type { BillingCycle, Subscription } from "./types"
import { createSubscription, updateSubscription } from "./api"

type Props = {
  editing: Subscription | null // null なら「追加」、値があれば「編集」
  onSaved: () => void // 保存成功後に呼ぶ（一覧を再取得させる）
  onCancel: () => void
}

function SubscriptionForm({ editing, onSaved, onCancel }: Props) {
  // 各入力欄の状態。フォームは「入力値を state で持つ」のが React 流。
  const [name, setName] = useState("")
  const [price, setPrice] = useState("")
  const [cycle, setCycle] = useState<BillingCycle>("monthly")
  const [nextDate, setNextDate] = useState("")
  const [category, setCategory] = useState("")
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  // 編集対象が変わったら、その内容をフォームに流し込む
  useEffect(() => {
    if (editing) {
      setName(editing.name)
      setPrice(String(editing.price))
      setCycle(editing.billing_cycle)
      setNextDate(editing.next_billing_date ?? "")
      setCategory(editing.category ?? "")
    } else {
      setName("")
      setPrice("")
      setCycle("monthly")
      setNextDate("")
      setCategory("")
    }
  }, [editing])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault() // ブラウザの丸ごとリロードを止める
    setSaving(true)
    setErr(null)
    const data = {
      name,
      price: Number(price),
      billing_cycle: cycle,
      next_billing_date: nextDate || null,
      category: category || null,
    }
    try {
      if (editing) {
        await updateSubscription(editing.id, data)
      } else {
        await createSubscription(data)
      }
      onSaved()
    } catch (e) {
      setErr((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <form className="form" onSubmit={handleSubmit}>
      <h2 className="form__title">{editing ? "編集" : "サブスクを追加"}</h2>

      <label className="form__row">
        <span>サービス名</span>
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
          placeholder="Netflix"
        />
      </label>

      <label className="form__row">
        <span>金額（円）</span>
        <input
          type="number"
          value={price}
          onChange={(e) => setPrice(e.target.value)}
          required
          min="0"
          placeholder="1490"
        />
      </label>

      <label className="form__row">
        <span>請求周期</span>
        <select
          value={cycle}
          onChange={(e) => setCycle(e.target.value as BillingCycle)}
        >
          <option value="monthly">月額</option>
          <option value="yearly">年額</option>
        </select>
      </label>

      <label className="form__row">
        <span>次回請求日</span>
        <input
          type="date"
          value={nextDate}
          onChange={(e) => setNextDate(e.target.value)}
        />
      </label>

      <label className="form__row">
        <span>カテゴリ</span>
        <input
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          placeholder="video など（任意）"
        />
      </label>

      {err && <p className="form__error">{err}</p>}

      <div className="form__actions">
        <button type="submit" className="btn btn--primary" disabled={saving}>
          {saving ? "保存中..." : "保存"}
        </button>
        <button type="button" className="btn" onClick={onCancel}>
          キャンセル
        </button>
      </div>
    </form>
  )
}

export default SubscriptionForm
