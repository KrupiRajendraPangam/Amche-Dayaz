/**
 * A popup for an error, so the message is not only a line at the top of the screen.
 */
import { useEffect, useRef } from 'react'

export default function NoticeDialog({ title, message, closeLabel, onClose }) {
  const closeRef = useRef(null)

  useEffect(() => {
    if (!message) return undefined
    closeRef.current?.focus()
    function onKey(event) {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [message, onClose])

  if (!message) return null

  return (
    <div className="notice-backdrop">
      <div className="notice-dialog" role="alertdialog" aria-modal="true" aria-labelledby="notice-title" aria-describedby="notice-message">
        <h2 id="notice-title">{title}</h2>
        <p id="notice-message">{message}</p>
        <button ref={closeRef} type="button" className="big-button" onClick={onClose}>
          {closeLabel}
        </button>
      </div>
    </div>
  )
}
