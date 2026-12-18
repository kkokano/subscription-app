// 表示用の文字を作る関数

export const yen = (amount: number) => `¥${amount.toLocaleString("ja-JP")}`

const WEEKDAYS = ["日", "月", "火", "水", "木", "金", "土"]

// "2026-12-20" → "12/20（日）"。今年でなければ年も付ける
export function formatDate(iso: string) {
  // new Date("2026-12-20") は UTC 扱いになるので、分解して現地の日付を作る
  const [year, month, day] = iso.split("-").map(Number)
  const weekday = WEEKDAYS[new Date(year, month - 1, day).getDay()]
  const prefix = year === new Date().getFullYear() ? "" : `${year}/`
  return `${prefix}${month}/${day}（${weekday}）`
}

export function formatDaysUntil(days: number) {
  if (days === 0) return "今日"
  if (days === 1) return "明日"
  return `あと${days}日`
}

export const categoryLabel = (category: string | null) => category ?? "未分類"
