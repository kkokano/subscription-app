import type { CategoryTotal } from "./types"
import { categoryLabel, yen } from "./format"

// カテゴリ別の棒。いちばん大きいカテゴリを幅100%として比べる。
function CategoryBreakdown({ totals }: { totals: CategoryTotal[] }) {
  const max = Math.max(...totals.map((t) => t.monthly_total), 1)
  return (
    <section className="panel categories">
      <h2>カテゴリ別（月あたり）</h2>
      <ul>
        {totals.map((t) => (
          <li key={t.category ?? ""}>
            <div>
              <span>{categoryLabel(t.category)}</span>
              <strong>{yen(t.monthly_total)}</strong>
            </div>
            <div className="bar">
              <div style={{ width: `${(t.monthly_total / max) * 100}%` }} />
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default CategoryBreakdown
