import type { Subscription } from "./types"
import { formatDate, yen } from "./format"
import RowMenu from "./RowMenu"

type Props = {
  subs: Subscription[]
  onRestore: (sub: Subscription) => void
  onDelete: (sub: Subscription) => void
}

// 解約済みの記録。普段は見ないので、たたんでおく。
function CanceledList({ subs, onRestore, onDelete }: Props) {
  if (subs.length === 0) return null
  return (
    <details className="panel canceled">
      <summary>解約済み {subs.length}件</summary>
      <ul>
        {subs.map((sub) => (
          <li key={sub.id}>
            <div>
              <strong>{sub.name}</strong>
              <span>
                {yen(sub.price)} /{sub.billing_cycle === "monthly" ? "月" : "年"}
                {sub.canceled_on && `　${formatDate(sub.canceled_on)} に解約`}
              </span>
            </div>
            <RowMenu
              label={`${sub.name}の操作`}
              items={[
                { label: "契約中に戻す", onClick: () => onRestore(sub) },
                { label: "削除", onClick: () => onDelete(sub), danger: true },
              ]}
            />
          </li>
        ))}
      </ul>
    </details>
  )
}

export default CanceledList
