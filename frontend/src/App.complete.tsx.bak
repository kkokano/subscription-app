import { useEffect, useState } from "react"
import type { Subscription, Summary } from "./types"
import { fetchSubscriptions, fetchSummary, deleteSubscription } from "./api"
import SubscriptionForm from "./SubscriptionForm"
import "./App.css"

function App() {
  const [subs, setSubs] = useState<Subscription[]>([])
  const [summary, setSummary] = useState<Summary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // フォームの状態: 閉じている / 追加中 / 編集中
  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Subscription | null>(null)

  // 一覧と集計をまとめて取り直す。変更のたびにこれを呼べば画面が最新になる。
  const loadData = async () => {
    const [s, sum] = await Promise.all([fetchSubscriptions(), fetchSummary()])
    setSubs(s)
    setSummary(sum)
  }

  useEffect(() => {
    loadData()
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  const handleAddClick = () => {
    setEditing(null)
    setFormOpen(true)
  }

  const handleEditClick = (sub: Subscription) => {
    setEditing(sub)
    setFormOpen(true)
  }

  const handleSaved = () => {
    setFormOpen(false)
    setEditing(null)
    loadData() // 保存後に最新化
  }

  const handleDelete = async (sub: Subscription) => {
    if (!window.confirm(`「${sub.name}」を削除しますか？`)) return
    try {
      await deleteSubscription(sub.id)
      loadData()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  if (loading) return <p className="status">読み込み中...</p>
  if (error) return <p className="status status--error">エラー: {error}</p>

  return (
    <main className="container">
      <div className="header">
        <h1 className="title">Substrack</h1>
        {!formOpen && (
          <button className="btn btn--primary" onClick={handleAddClick}>
            ＋ 追加
          </button>
        )}
      </div>

      {summary && (
        <section className="summary">
          <div className="summary__item">
            <span className="summary__label">今月の合計</span>
            <span className="summary__amount">
              ¥{summary.monthly_total.toLocaleString()}
            </span>
            <span className="summary__per">/ 月</span>
          </div>
          <div className="summary__item">
            <span className="summary__label">年間換算</span>
            <span className="summary__amount">
              ¥{summary.yearly_total.toLocaleString()}
            </span>
            <span className="summary__per">/ 年</span>
          </div>
        </section>
      )}

      {formOpen && (
        <SubscriptionForm
          editing={editing}
          onSaved={handleSaved}
          onCancel={() => setFormOpen(false)}
        />
      )}

      <section className="list">
        {subs.length === 0 ? (
          <p className="status">まだ登録がありません。</p>
        ) : (
          subs.map((sub) => (
            <article key={sub.id} className="card">
              <span className="card__name">{sub.name}</span>
              <span className="card__price">
                ¥{sub.price.toLocaleString()}
                <small>/{sub.billing_cycle === "monthly" ? "月" : "年"}</small>
              </span>
              <span className="card__next">
                {sub.next_billing_date ? `次回 ${sub.next_billing_date}` : "—"}
              </span>
              <span className="card__actions">
                <button className="btn btn--sm" onClick={() => handleEditClick(sub)}>
                  編集
                </button>
                <button
                  className="btn btn--sm btn--danger"
                  onClick={() => handleDelete(sub)}
                >
                  削除
                </button>
              </span>
            </article>
          ))
        )}
      </section>
    </main>
  )
}

export default App
