/**
 * Play a saved recording. An <audio> element cannot send the family token, so this asks
 * for a short-lived signed link and lets the browser stream from it.
 */
import { useEffect, useRef, useState } from 'react'
import { apiFetch } from './family.js'

// A link that fails sooner than this is broken, not expired, so asking again would not help.
const RENEW_AFTER_MS = 60 * 1000

export default function RecordingAudio({ src, t }) {
  const [url, setUrl] = useState('')
  const [failed, setFailed] = useState(false)
  const [renewals, setRenewals] = useState(0)
  const linkedAt = useRef(0)

  useEffect(() => {
    let cancelled = false
    setUrl('')
    setFailed(false)
    apiFetch(`${src}-link`)
      .then(async (response) => {
        if (!response.ok) throw new Error('missing')
        const body = await response.json()
        if (!body.url) throw new Error('missing')
        if (cancelled) return
        linkedAt.current = Date.now()
        setUrl(body.url)
      })
      .catch(() => {
        if (!cancelled) setFailed(true)
      })
    return () => {
      cancelled = true
    }
  }, [src, renewals])

  function onError() {
    // The link expires after a few hours. A page left open gets a new one.
    if (Date.now() - linkedAt.current > RENEW_AFTER_MS) setRenewals((count) => count + 1)
    else setFailed(true)
  }

  if (failed) return <p className="muted">{t('cannotPlay')}</p>
  if (!url) return <p className="muted">{t('loadingAudio')}</p>
  return (
    <audio controls src={url} preload="metadata" onError={onError}>
      {t('cannotPlay')}
    </audio>
  )
}
