import { useCallback, useEffect, useState } from "react"
import type { Subscription, Summary } from "./types"
import {
  EXPORT_URL,
  changeStatus,
  deleteSubscription,
  fetchSubscriptions,
  fetchSummary,
} from "./api"
import CanceledList from "./CanceledList"
import CategoryBreakdown from "./CategoryBreakdown"
import Modal from "./Modal"
import SubscriptionForm from "./SubscriptionForm"
import SubscriptionList from "./SubscriptionList"
import SummaryCards from "./SummaryCards"
import UpcomingBanner from "./UpcomingBanner"
import "./App.css"

const DEFAULT_CATEGORIES = ["動画", "音楽", "仕事", "学習", "ゲーム", "ニュース", "生活"]

type Data = { subs: Subscription[]; summary: Summary }

// いま開いている窓。同時に2つ開くことはないので、1つの state で表す。
type Dialog =
  | { type: "form"; editing: Subscription | null }
  | { type: "delete"; sub: Subscription }

type Notice = { text: string; isError: boolean }

// App の役目は「データを取ってきて、各部品に渡す」こと。見た目は各部品に任せる。
function App() {
  const [data, setData] = useState<Data | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  const [dialog, setDialog] = useState<Dialog | null>(null)

  // 一覧と集計をまとめて取り直す。変更のたびにこれを呼べば画面が最新になる。
  const loadData = useCallback(async () => {
    try {
      const [subs, summary] = await Promise.all([fetchSubscriptions(), fetchSummary()])
      setData({ subs, summary })
      // つながったら、前に出ていたエラーは消す
      setNotice((current) => (current?.isError ? null : current))
      return true
    } catch (e) {
      setNotice({ text: (e as Error).message, isError: true })
      return false
    }
  }, [])

  useEffect(() => {
    loadData()
    // 開きっぱなしでも「あと何日」がずれないよう、画面に戻ったときに取り直す
    const onVisible = () => {
      if (document.visibilityState === "visible") loadData()
    }
    document.addEventListener("visibilitychange", onVisible)
    return () => document.removeEventListener("visibilitychange", onVisible)
  }, [loadData])

  // 成功の知らせは数秒で消す。エラーは読む前に消えないよう残す。
  useEffect(() => {
    if (!notice || notice.isError) return
    const timer = setTimeout(() => setNotice(null), 4000)
    return () => clearTimeout(timer)
  }, [notice])

  // 取り直してから、終わったことを知らせる
  const reloadAndNotify = async (text: string) => {
    if (await loadData()) setNotice({ text, isError: false })
  }

  // 解約・復帰・削除は「API を呼ぶ → 取り直す → 知らせる」で流れが同じ
  const run = async (action: () => Promise<unknown>, doneText: string) => {
    setDialog(null)
    try {
      await action()
    } catch (e) {
      setNotice({ text: (e as Error).message, isError: true })
      return
    }
    await reloadAndNotify(doneText)
  }

  const openForm = (editing: Subscription | null) => setDialog({ type: "form", editing })
  const confirmDelete = (sub: Subscription) => setDialog({ type: "delete", sub })

  const active = data?.subs.filter((s) => s.status === "active") ?? []
  const canceled = data?.subs.filter((s) => s.status === "canceled") ?? []
  const usedCategories = data?.subs.flatMap((s) => s.category ?? []) ?? []
  const categories = [...new Set([...usedCategories, ...DEFAULT_CATEGORIES])]

  return (
    <main className="container">
      <header className="header">
        <h1>サブスク</h1>
        {data && data.subs.length > 0 && (
          <a className="btn" href={EXPORT_URL}>
            書き出し
          </a>
        )}
        <button type="button" className="btn btn--primary" onClick={() => openForm(null)}>
          ＋ 追加
        </button>
      </header>

      <div role="status">
        {notice && (
          <div className={notice.isError ? "notice notice--error" : "notice"}>
            <span>{notice.text}</span>
            {notice.isError && (
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setNotice(null)
                  loadData()
                }}
              >
                読み込み直す
              </button>
            )}
            {/* 一度も読み込めていないときは、閉じると何も残らないので出さない */}
            {data && (
              <button
                type="button"
                className="icon-btn"
                aria-label="お知らせを閉じる"
                onClick={() => setNotice(null)}
              >
                ×
              </button>
            )}
          </div>
        )}
      </div>

      {!data && !notice && <p className="loading">読み込み中…</p>}

      {data && active.length === 0 && (
        <section className="panel empty">
          <h2>{canceled.length > 0 ? "契約中のサブスクはありません" : "まだ登録がありません"}</h2>
          <p>契約しているサービスを追加すると、合計と次の請求日が出ます。</p>
          <button type="button" className="btn btn--primary" onClick={() => openForm(null)}>
            サブスクを追加
          </button>
        </section>
      )}

      {data && active.length > 0 && (
        <>
          <SummaryCards summary={data.summary} />
          <UpcomingBanner subs={active} />
          <div className="columns">
            <SubscriptionList
              subs={active}
              onEdit={openForm}
              onCancel={(sub) =>
                run(
                  () => changeStatus(sub.id, "canceled"),
                  `「${sub.name}」を解約済みにしました`
                )
              }
              onDelete={confirmDelete}
            />
            <CategoryBreakdown totals={data.summary.by_category} />
          </div>
        </>
      )}

      <CanceledList
        subs={canceled}
        onRestore={(sub) =>
          run(() => changeStatus(sub.id, "active"), `「${sub.name}」を契約中に戻しました`)
        }
        onDelete={confirmDelete}
      />

      {dialog?.type === "form" && (
        <Modal
          title={dialog.editing ? "サブスクを編集" : "サブスクを追加"}
          onClose={() => setDialog(null)}
        >
          <SubscriptionForm
            editing={dialog.editing}
            categories={categories}
            onCancel={() => setDialog(null)}
            onSaved={(name) => {
              setDialog(null)
              reloadAndNotify(`「${name}」を保存しました`)
            }}
          />
        </Modal>
      )}

      {dialog?.type === "delete" && (
        <Modal title={`「${dialog.sub.name}」を削除しますか？`} onClose={() => setDialog(null)}>
          <p className="modal__text">
            記録も消えて、元に戻せません。
            {dialog.sub.status === "active" &&
              "やめた記録を残したいときは「解約済みにする」を使ってください。"}
          </p>
          <div className="form__actions">
            <button type="button" className="btn" onClick={() => setDialog(null)}>
              やめる
            </button>
            <button
              type="button"
              className="btn btn--danger"
              onClick={() =>
                run(
                  () => deleteSubscription(dialog.sub.id),
                  `「${dialog.sub.name}」を削除しました`
                )
              }
            >
              削除
            </button>
          </div>
        </Modal>
      )}
    </main>
  )
}

export default App
