import { useEffect, useRef, type ReactNode } from "react"

type Props = {
  title: string
  onClose: () => void
  children: ReactNode // <Modal>〜</Modal> の間に書いた中身が入る
}

// 画面の上に重ねて開く窓。中身は何でも入れられる。
// ブラウザ標準の <dialog> を使うと、後ろを操作できなくする処理や
// Esc キーで閉じる処理を自分で書かずに済む。
function Modal({ title, onClose, children }: Props) {
  // ref は、React が作った実際の HTML 要素を直接触りたいときに使う
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    // 入力欄があれば、開いてすぐ打てるようにする
    dialog?.querySelector("input")?.focus()
    return () => dialog?.close()
  }, [])

  return (
    <dialog
      ref={ref}
      className="modal"
      aria-labelledby="modal-title"
      onCancel={(e) => {
        e.preventDefault() // 閉じるかどうかは親の state で決める
        onClose()
      }}
    >
      <div className="modal__head">
        <h2 id="modal-title">{title}</h2>
        <button type="button" className="icon-btn" aria-label="閉じる" onClick={onClose}>
          ×
        </button>
      </div>
      {children}
    </dialog>
  )
}

export default Modal
