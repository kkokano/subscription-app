import { useState } from "react"
import type { Subscription } from "./types"
import { categoryLabel, formatDate, formatDaysUntil, yen } from "./format"
import RowMenu, { type MenuItem } from "./RowMenu"

type SortKey = "date" | "price"

const SORTS: { key: SortKey; label: string }[] = [
  { key: "date", label: "更新日順" },
  { key: "price", label: "金額順" },
]

// 日付が未登録のものは最後に並べる
const daysOrLast = (s: Subscription) => s.days_until ?? Number.MAX_SAFE_INTEGER

const compare: Record<SortKey, (a: Subscription, b: Subscription) => number> = {
  date: (a, b) => daysOrLast(a) - daysOrLast(b) || a.id - b.id,
  price: (a, b) => b.monthly_price - a.monthly_price || a.id - b.id,
}

type Props = {
  subs: Subscription[]
  onEdit: (sub: Subscription) => void
  onCancel: (sub: Subscription) => void
  onDelete: (sub: Subscription) => void
}

function SubscriptionList({ subs, onEdit, onCancel, onDelete }: Props) {
  // 並び順はこの部品の中だけで使うので、App ではなくここに持つ
  const [sortKey, setSortKey] = useState<SortKey>("date")
  // sort は元の配列を書き換えるので、[...subs] でコピーしてから並べ替える
  const sorted = [...subs].sort(compare[sortKey])

  const menuItems = (sub: Subscription): MenuItem[] => [
    { label: "編集", onClick: () => onEdit(sub) },
    ...(sub.cancel_url ? [{ label: "解約ページを開く", href: sub.cancel_url }] : []),
    { label: "解約済みにする", onClick: () => onCancel(sub) },
    { label: "削除", onClick: () => onDelete(sub), danger: true },
  ]

  return (
    <section className="panel list">
      <div className="list__head">
        <h2>契約中のサブスク</h2>
        <div className="segments" role="group" aria-label="並び順">
          {SORTS.map(({ key, label }) => (
            <button
              key={key}
              type="button"
              aria-pressed={sortKey === key}
              onClick={() => setSortKey(key)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <ul>
        {sorted.map((sub) => (
          <li key={sub.id} className="row">
            <span className="row__icon" aria-hidden="true">
              {[...sub.name][0]}
            </span>
            <div className="row__name">
              <strong>{sub.name}</strong>
              <span>{categoryLabel(sub.category)}</span>
              {sub.memo && <span className="row__memo">{sub.memo}</span>}
            </div>
            <div className="row__price">
              <strong>{yen(sub.price)}</strong>
              <small> /{sub.billing_cycle === "monthly" ? "月" : "年"}</small>
              {sub.billing_cycle === "yearly" && (
                <span>月あたり {yen(sub.monthly_price)}</span>
              )}
            </div>
            <div className="row__date">
              {sub.next_billing_date && sub.days_until !== null ? (
                <>
                  <strong className={sub.days_until <= 7 ? "is-soon" : undefined}>
                    {formatDaysUntil(sub.days_until)}
                  </strong>
                  <span>{formatDate(sub.next_billing_date)}</span>
                </>
              ) : (
                <span>請求日が未登録</span>
              )}
            </div>
            <RowMenu label={`${sub.name}の操作`} items={menuItems(sub)} />
          </li>
        ))}
      </ul>
    </section>
  )
}

export default SubscriptionList
