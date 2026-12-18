import type { Subscription } from "./types"
import { formatDate, yen } from "./format"

const WITHIN_DAYS = 7

// もうすぐ請求されるものを知らせる。該当がなければ何も出さない。
function UpcomingBanner({ subs }: { subs: Subscription[] }) {
  const upcoming = subs
    .filter((s) => s.days_until !== null && s.days_until <= WITHIN_DAYS)
    .sort((a, b) => a.days_until! - b.days_until!)
  if (upcoming.length === 0) return null

  return (
    <section className="upcoming">
      <h2>
        {WITHIN_DAYS}日以内に更新：{upcoming.length}件
      </h2>
      <ul>
        {upcoming.map((s) => (
          <li key={s.id}>
            {s.name} が {formatDate(s.next_billing_date!)} に {yen(s.price)}
          </li>
        ))}
      </ul>
    </section>
  )
}

export default UpcomingBanner
