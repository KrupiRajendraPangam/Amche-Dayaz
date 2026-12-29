/**
 * Right-side family-book chat. A popup invites a question, then the panel
 * finds a saved recording and plays the elder's original audio.
 */
import { useEffect, useId, useRef, useState } from 'react'
import Recorder from './Recorder.jsx'
import RecordingAudio from './RecordingAudio.jsx'
import { IconChat, IconCloseChat, IconMic, IconSend } from './icons.jsx'

function BookAvatar() {
  return <img className="ask-avatar" src="/logo-512.png" alt="" />
}

function Reference({ t, children }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  return (
    <div className={open ? 'ask-reference is-open' : 'ask-reference'}>
      <button
        type="button"
        className="ask-reference-toggle"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => setOpen((value) => !value)}
      >
        <span>{open ? t('hideReference') : t('showReference')}</span>
        <svg className="ask-reference-arrow" viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
          <path d="M5 7.5l5 5 5-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      {open && (
        <div id={id} className="ask-reference-body">
          {children}
        </div>
      )}
    </div>
  )
}

export default function AskChat({
  open,
  hintOpen,
  t,
  languageName,
  languageCode,
  askMode,
  typedQuestion,
  askedQuestion,
  askNote,
  answer,
  showEnglish,
  busy,
  categoryLabel,
  onOpen,
  onClose,
  onDismissHint,
  onAskMode,
  onTypedChange,
  onTypedSubmit,
  onSpokenReady,
  onSpokenClear,
  onSpokenSubmit,
  onToggleEnglish,
  onOpenBook,
  canRecord = true,
  onRecordAnswer,
  onSeeWaiting,
  onAskAgain,
}) {
  const typing = askMode !== 'speak'
  const shownQuestion = answer?.question || askedQuestion
  const threadRef = useRef(null)
  const recording = answer?.recording
  const chunk = answer?.matched_chunk
  const refined = chunk && answer.refined_answer
  const spokenLang = recording?.language_code?.split('-')[0] || 'kok'

  const source = recording && (
    <>
      <p className="muted">
        {categoryLabel(recording.category)} · {t('toldBy', { name: recording.teller_name })}
      </p>
      {recording.title && <h3>{recording.title}</h3>}
      {chunk ? (
        <div className="ask-passage">
          <p className="ask-passage-label">{t('whatWasSaid')}</p>
          <div className="ask-passage" lang={spokenLang}>
            {chunk.context_before && <p className="ask-context">…{chunk.context_before}</p>}
            <p className="transcript">{chunk.text}</p>
            {chunk.context_after && <p className="ask-context">{chunk.context_after}…</p>}
          </div>
        </div>
      ) : (
        <p className="transcript" lang={spokenLang}>
          {recording.transcript}
        </p>
      )}
      {recording.english_translation && (
        <>
          <button type="button" className="ask-chip" onClick={onToggleEnglish}>
            {showEnglish ? t('hideEnglish') : t('showEnglish')}
          </button>
          {showEnglish && <p className="transcript">{recording.english_translation}</p>}
        </>
      )}
      <button type="button" className="ask-chip solid" onClick={onOpenBook}>
        {t('openInBook')}
      </button>
    </>
  )

  useEffect(() => {
    const thread = threadRef.current
    if (!thread || (!shownQuestion && !busy && !answer)) return
    const refinedAnswer = thread.querySelector('.ask-refined')
    if (refinedAnswer) {
      const row = refinedAnswer.closest('.ask-row')
      thread.scrollTop += row.getBoundingClientRect().top - thread.getBoundingClientRect().top - 8
      return
    }
    thread.scrollTop = thread.scrollHeight
  }, [open, shownQuestion, busy, answer, askMode])

  return (
    <div className={open ? 'ask-chat is-open' : 'ask-chat'}>
      {hintOpen && !open && (
        <div className="ask-hint" role="status">
          <button type="button" className="ask-hint-open" onClick={onOpen}>
            {t('askAny')}
          </button>
          <button type="button" className="ask-hint-close" onClick={onDismissHint} aria-label={t('askHintClose')}>
            ×
          </button>
        </div>
      )}

      {open && (
        <section className="ask-panel" aria-label={t('askReady')}>
          <header className="ask-panel-head">
            <BookAvatar />
            <div>
              <h2>{t('askReady')}</h2>
            </div>
            <button type="button" className="ask-panel-close" onClick={onClose} aria-label={t('askChatClose')}>
              <IconCloseChat />
            </button>
          </header>

          <div className="ask-thread" ref={threadRef}>
            <div className="ask-row book">
              <BookAvatar />
              <div className="ask-bubble book">
                <p>{t('askAny')}</p>
                <p className="ask-help">{t('askHelp')}</p>
              </div>
            </div>

            {shownQuestion && (
              <div className="ask-row you">
                <p className="ask-bubble you">{shownQuestion}</p>
              </div>
            )}

            {busy && (
              <div className="ask-row book">
                <BookAvatar />
                <p className="ask-bubble book" role="status">
                  {t('askLooking')}
                </p>
              </div>
            )}

            {answer?.status === 'answered' && (
              <div className="ask-row book">
                <BookAvatar />
                <div className="ask-bubble book ask-answer">
                  {refined ? (
                    <p className="ask-refined">{refined}</p>
                  ) : (
                    <p className="ask-answer-title">{t('answerTitle')}</p>
                  )}
                  <RecordingAudio src={recording.audio_url} t={t} />
                  {refined ? <Reference t={t}>{source}</Reference> : source}
                  <button type="button" className="ask-chip" onClick={onAskAgain}>
                    {t('askAgain')}
                  </button>
                </div>
              </div>
            )}

            {answer?.status === 'not_told_yet' && (
              <div className="ask-row book">
                <BookAvatar />
                <div className="ask-bubble book ask-answer">
                  <p className="ask-answer-title">{t('notToldYet')}</p>
                  <p>{t('notToldHelp')}</p>
                  {canRecord && (
                    <button type="button" className="ask-chip solid" onClick={onRecordAnswer}>
                      {t('recordAnswer')}
                    </button>
                  )}
                  <button type="button" className="ask-chip" onClick={onSeeWaiting}>
                    {t('seeWaiting')}
                  </button>
                  <button type="button" className="ask-chip" onClick={onAskAgain}>
                    {t('askAgain')}
                  </button>
                </div>
              </div>
            )}

          </div>

          {!answer && !busy && (
            <div className="ask-composer">
              <p className="ask-language">
                {t('questionLanguage')}: {languageName}
              </p>
              <div className="ask-mode-row">
                <button
                  type="button"
                  className={askMode === 'speak' ? 'ask-mode active' : 'ask-mode'}
                  onClick={() => onAskMode('speak')}
                >
                  {t('speakQuestion')}
                </button>
                <button
                  type="button"
                  className={typing ? 'ask-mode active' : 'ask-mode'}
                  onClick={() => onAskMode('type')}
                >
                  {t('typeQuestion')}
                </button>
              </div>
              {askMode === 'speak' && (
                <>
                  <p>{t('speakThenFind')}</p>
                  <Recorder
                    language={languageCode}
                    startLabel={t('speakYourQuestion')}
                    t={t}
                    onRecorded={onSpokenReady}
                    onCleared={onSpokenClear}
                    onKeep={onSpokenSubmit}
                  />
                </>
              )}
              {typing && (
                <form
                  className="ask-type"
                  onSubmit={(event) => {
                    event.preventDefault()
                    onTypedSubmit()
                  }}
                >
                  <button
                    type="button"
                    className="ask-icon-button"
                    onClick={() => onAskMode('speak')}
                    aria-label={t('askSpeakNow')}
                  >
                    <IconMic />
                  </button>
                  <label className="ask-type-field">
                    <span>{t('yourQuestion')}</span>
                    <input
                      value={typedQuestion}
                      onChange={(event) => onTypedChange(event.target.value)}
                      placeholder={t('askAny')}
                    />
                  </label>
                  <button type="submit" className="ask-send" disabled={busy} aria-label={t('findRecording')}>
                    <IconSend />
                  </button>
                </form>
              )}
            </div>
          )}

          {askNote && (
            <p className="status ask-note" role="status">
              {askNote}
            </p>
          )}
        </section>
      )}

      {!open && (
        <button
          type="button"
          className="ask-launcher"
          onClick={onOpen}
          aria-expanded={open}
          aria-label={t('askChatOpen')}
        >
          <IconChat />
        </button>
      )}
    </div>
  )
}
