/**
 * Microphone recorder with stop, cancel, preview, and a live Saaras transcript preview.
 * Chrome and Android usually produce WebM; Safari and iPhone usually produce MP4.
 */
import { useEffect, useRef, useState } from 'react'
import { IconCheck, IconClose, IconMic, IconStop } from './icons.jsx'
import { createLiveTranscriptSession } from './liveTranscript.js'
import { translate } from './i18n.js'
import NoticeDialog from './NoticeDialog.jsx'

const english = (key, vars) => translate('en', key, vars)

function pickMimeType() {
  if (typeof MediaRecorder === 'undefined') return ''
  const types = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg']
  return types.find((type) => MediaRecorder.isTypeSupported(type)) || ''
}

function extensionFor(mimeType) {
  if (mimeType.includes('mp4')) return 'm4a'
  if (mimeType.includes('ogg')) return 'ogg'
  return 'webm'
}

export default function Recorder({
  disabled,
  language,
  onRecorded,
  onCleared,
  onRecordingChange,
  onStopped,
  onKeep,
  startLabel,
  maxSeconds,
  confirmReview = false,
  t = english,
}) {
  const micLabel = startLabel || t('recordMic')
  const [phase, setPhase] = useState('idle')
  const [seconds, setSeconds] = useState(0)
  const [error, setError] = useState('')
  const [previewUrl, setPreviewUrl] = useState('')
  const [finalLines, setFinalLines] = useState([])
  const [partial, setPartial] = useState('')
  const [liveNote, setLiveNote] = useState('')
  const recorderRef = useRef(null)
  const chunksRef = useRef([])
  const timerRef = useRef(null)
  const streamRef = useRef(null)
  const liveRef = useRef(null)
  const discardRef = useRef(false)
  const previewUrlRef = useRef('')

  useEffect(() => () => cleanupAll(), [])

  useEffect(() => {
    onRecordingChange?.(phase === 'recording')
  }, [phase, onRecordingChange])

  function stopTracks() {
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
    if (timerRef.current) {
      clearInterval(timerRef.current)
      timerRef.current = null
    }
  }

  function clearPreview() {
    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current)
      previewUrlRef.current = ''
    }
    setPreviewUrl('')
  }

  async function stopLive() {
    const session = liveRef.current
    liveRef.current = null
    if (session) await session.stop()
  }

  function cleanupAll() {
    discardRef.current = true
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      recorderRef.current.stop()
    }
    stopTracks()
    stopLive()
    clearPreview()
  }

  function resetTranscript() {
    setFinalLines([])
    setPartial('')
    setLiveNote('')
  }

  async function start() {
    setError('')
    resetTranscript()
    clearPreview()
    discardRef.current = false

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setError(t('noMic'))
      return
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      streamRef.current = stream
      const mimeType = pickMimeType()
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream)
      chunksRef.current = []
      recorder.ondataavailable = (event) => {
        if (event.data?.size) chunksRef.current.push(event.data)
      }
      recorder.onstop = async () => {
        const type = recorder.mimeType || mimeType || 'audio/webm'
        const blob = new Blob(chunksRef.current, { type })
        stopTracks()
        await stopLive()
        setPhase(discardRef.current ? 'idle' : 'ready')
        if (discardRef.current) {
          onCleared?.()
          return
        }
        const file = new File([blob], `story.${extensionFor(type)}`, { type })
        const url = URL.createObjectURL(blob)
        previewUrlRef.current = url
        setPreviewUrl(url)
        onRecorded(file)
        onStopped?.()
      }
      recorderRef.current = recorder
      recorder.start()
      setSeconds(0)
      setPhase('recording')
      timerRef.current = setInterval(() => {
        setSeconds((value) => {
          const next = value + 1
          if (maxSeconds && next >= maxSeconds) queueMicrotask(() => stop())
          return next
        })
      }, 1000)

      try {
        const session = createLiveTranscriptSession({
          languageCode: language,
          onEvent: (event) => {
            if (event.type === 'partial') setPartial(event.text || '')
            if (event.type === 'final') {
              setPartial('')
              if (event.text) setFinalLines((lines) => [...lines, event.text])
            }
            if (event.type === 'error') setLiveNote(event.message)
          },
        })
        liveRef.current = session
        await session.start(stream)
        setLiveNote(t('listeningWords'))
      } catch {
        setLiveNote(t('liveUnavailable'))
      }
    } catch {
      stopTracks()
      setPhase('idle')
      setError(t('micBlocked'))
    }
  }

  function stop() {
    discardRef.current = false
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      recorderRef.current.stop()
    }
  }

  function cancel() {
    discardRef.current = true
    resetTranscript()
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      recorderRef.current.stop()
    } else {
      stopTracks()
      setPhase('idle')
      onCleared?.()
    }
  }

  function discard() {
    discardRef.current = true
    clearPreview()
    resetTranscript()
    setPhase('idle')
    onCleared?.()
  }

  function speakAgain() {
    discard()
    start()
  }

  const liveText = [...finalLines, partial].filter(Boolean).join(' ')

  return (
    <div className="recorder">
      {phase === 'idle' && (
        <button type="button" className="big-button" onClick={start} disabled={disabled}>
          <IconMic />
          {micLabel}
        </button>
      )}

      {phase === 'idle' && confirmReview && <p className="hint">{t('voiceSpeakHint')}</p>}

      {phase === 'recording' && (
        <div className="recorder-live">
          <p className="recording-status" role="status">
            <span className="pulse" aria-hidden="true" />
            {t('recordingSeconds', { seconds })}
          </p>
          {confirmReview && <p className="hint">{t('voiceStopHint')}</p>}
          <div className="button-row">
            <button type="button" className="big-button recording" onClick={stop}>
              <IconStop />
              {t('stop')}
            </button>
            <button type="button" className="big-button secondary" onClick={cancel}>
              <IconClose />
              {t('cancel')}
            </button>
          </div>
        </div>
      )}

      {phase === 'ready' && (
        <div className="recorder-ready">
          {previewUrl && (
            <audio controls src={previewUrl}>
              {t('cannotPlay')}
            </audio>
          )}
          {confirmReview ? (
            <>
              <p className="hint">{t('voiceReviewHint')}</p>
              <div className="voice-review-actions">
                <button
                  type="button"
                  className="voice-review-button send"
                  onClick={onKeep}
                  disabled={disabled || !onKeep}
                  aria-label={t('voiceSendTick')}
                >
                  <IconCheck />
                  <span>{t('voiceSendTick')}</span>
                </button>
                <button
                  type="button"
                  className="voice-review-button again"
                  onClick={speakAgain}
                  disabled={disabled}
                  aria-label={t('voiceSpeakAgain')}
                >
                  <IconClose />
                  <span>{t('voiceSpeakAgain')}</span>
                </button>
              </div>
            </>
          ) : (
            <div className={onKeep ? 'stack-actions' : 'button-row'}>
              {onKeep && (
                <button type="button" className="big-button" onClick={onKeep} disabled={disabled}>
                  {t('recordingGood')}
                </button>
              )}
              <button type="button" className="big-button" onClick={start} disabled={disabled}>
                <IconMic />
                {t('recordAgain')}
              </button>
              <button type="button" className="big-button secondary" onClick={discard} disabled={disabled}>
                <IconClose />
                {t('discard')}
              </button>
            </div>
          )}
        </div>
      )}

      {!confirmReview && (phase === 'recording' || liveText) && (
        <div className="live-transcript" aria-live="polite">
          <p className="live-label">{t('livePreview')}</p>
          <p className="live-text">{liveText || liveNote || t('listening')}</p>
          <p className="hint">{t('savedLater')}</p>
        </div>
      )}

      <NoticeDialog
        title={t('errorTitle')}
        message={error}
        closeLabel={t('noticeClose')}
        onClose={() => setError('')}
      />
    </div>
  )
}
