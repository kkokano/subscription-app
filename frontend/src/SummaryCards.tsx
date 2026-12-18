import type { Summary } from "./types"
import { yen } from "./format"

function SummaryCards({ summary }: { summary: Summary }) {
  return (
    <section className="summary" aria-label="合計">
      <div className="panel summary__main">
        <p className="summary__label">月あたりの平均</p>
        <p className="summary__amount">{yen(summary.monthly_total)}</p>
        <p className="summary__note">年額の契約も12で割って合計</p>
      </div>
      <div className="panel">
        <p className="summary__label">{summary.this_month}月に請求される額</p>
        <p className="summary__amount">{yen(summary.this_month_total)}</p>
        <p className="summary__note">{summary.this_month_count}件</p>
      </div>
      <div className="panel">
        <p className="summary__label">1年あたり</p>
        <p className="summary__amount">{yen(summary.yearly_total)}</p>
        <p className="summary__note">契約中 {summary.count}件</p>
      </div>
    </section>
  )
}

export default SummaryCards
