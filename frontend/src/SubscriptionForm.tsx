import { useState, type ReactNode, type SubmitEvent } from "react"
import type { BillingCycle, Subscription } from "./types"
import { ApiError, createSubscription, updateSubscription } from "./api"

type Props = {
  editing: Subscription | null // null なら「追加」、値があれば「編集」
  categories: string[] // 入力の候補に出すカテゴリ
  onSaved: (name: string) => void // 保存成功後に呼ぶ（一覧を再取得させる）
  onCancel: () => void
}

function SubscriptionForm({ editing, categories, onSaved, onCancel }: Props) {
  // 入力値は state で持つ。フォームは開くたびに作り直されるので、
  // 最初の値に編集対象を入れておくだけでよい。
  const [name, setName] = useState(editing?.name ?? "")
  const [price, setPrice] = useState(editing ? String(editing.price) : "")
  const [cycle, setCycle] = useState<BillingCycle>(editing?.billing_cycle ?? "monthly")
  const [anchorDate, setAnchorDate] = useState(editing?.billing_anchor_date ?? "")
  const [category, setCategory] = useState(editing?.category ?? "")
  const [cancelUrl, setCancelUrl] = useState(editing?.cancel_url ?? "")
  const [memo, setMemo] = useState(editing?.memo ?? "")

  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)

  const handleSubmit = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault() // ブラウザの丸ごとリロードを止める
    setSaving(true)
    setError(null)
    const data = {
      name,
      price: price === "" ? null : Number(price),
      billing_cycle: cycle,
      billing_anchor_date: anchorDate || null,
      category: category || null,
      cancel_url: cancelUrl || null,
      memo: memo || null,
    }
    try {
      if (editing) await updateSubscription(editing.id, data)
      else await createSubscription(data)
      onSaved(name.trim())
    } catch (e) {
      setError(e as ApiError)
      setSaving(false)
    }
  }

  const fieldErrors = error?.fields ?? {}

  return (
    // noValidate: ブラウザ標準の吹き出しを止め、API が返す理由を欄の下に出す
    <form className="form" onSubmit={handleSubmit} noValidate>
      <Field label="サービス名" error={fieldErrors.name}>
        <input value={name} onChange={(e) => setName(e.target.value)} />
      </Field>

      <div className="form__pair">
        <Field label="金額（円）" error={fieldErrors.price}>
          <input
            type="number"
            inputMode="numeric"
            min="0"
            value={price}
            onChange={(e) => setPrice(e.target.value)}
          />
        </Field>
        <Field label="請求周期" error={fieldErrors.billing_cycle}>
          <select value={cycle} onChange={(e) => setCycle(e.target.value as BillingCycle)}>
            <option value="monthly">月額</option>
            <option value="yearly">年額</option>
          </select>
        </Field>
      </div>

      <Field
        label="請求日"
        hint="分かる請求日を1つ入れると、次からは自動で計算します"
        error={fieldErrors.billing_anchor_date}
      >
        <input
          type="date"
          value={anchorDate}
          onChange={(e) => setAnchorDate(e.target.value)}
        />
      </Field>

      <Field label="カテゴリ（任意）" error={fieldErrors.category}>
        <input
          list="category-options"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
        />
      </Field>
      <datalist id="category-options">
        {categories.map((c) => (
          <option key={c} value={c} />
        ))}
      </datalist>

      <Field label="解約ページのURL（任意）" error={fieldErrors.cancel_url}>
        <input
          type="url"
          value={cancelUrl}
          onChange={(e) => setCancelUrl(e.target.value)}
          placeholder="https://"
        />
      </Field>

      <Field label="メモ（任意）" error={fieldErrors.memo}>
        <textarea rows={2} value={memo} onChange={(e) => setMemo(e.target.value)} />
      </Field>

      {/* 欄ごとの理由がないエラー（通信の失敗など）だけ、ここに出す */}
      {error && Object.keys(fieldErrors).length === 0 && (
        <p className="form__error" role="alert">
          {error.message}
        </p>
      )}

      <div className="form__actions">
        <button type="button" className="btn" onClick={onCancel}>
          やめる
        </button>
        <button type="submit" className="btn btn--primary" disabled={saving}>
          {saving ? "保存中…" : "保存"}
        </button>
      </div>
    </form>
  )
}

type FieldProps = { label: string; hint?: string; error?: string; children: ReactNode }

// ラベル・入力欄・補足・エラーの組。どの欄も同じ見た目になるようにまとめる。
function Field({ label, hint, error, children }: FieldProps) {
  return (
    <label className={error ? "field field--error" : "field"}>
      <span className="field__label">{label}</span>
      {children}
      {hint && !error && <span className="field__hint">{hint}</span>}
      {error && (
        <span className="field__error" role="alert">
          {error}
        </span>
      )}
    </label>
  )
}

export default SubscriptionForm
