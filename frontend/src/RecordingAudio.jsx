/**
 * Play a saved recording. The audio request needs the family token, so the
 * file is fetched first and played from a temporary browser URL.
 */
import { useEffect, useState } from 'react'
import { apiFetch } from './family.js'

export default function RecordingAudio({ src, t }) {
  const [url, setUrl] = useState('')
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let objectUrl = ''
    let cancelled = false
    setUrl('')
    setFailed(false)
    apiFetch(src)
      .then(async (response) => {
        if (!response.ok) throw new Error('missing')
        const blob = await response.blob()
        if (cancelled) return
        objectUrl = URL.createObjectURL(blob)
        setUrl(objectUrl)
      })
      .catch(() => {
        if (!cancelled) setFailed(true)
      })
    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [src])

  if (failed) return <p className="muted">{t('cannotPlay')}</p>
  if (!url) return <p className="muted">{t('loadingAudio')}</p>
  return (
    <audio controls src={url} preload="metadata">
      {t('cannotPlay')}
    </audio>
  )
}
