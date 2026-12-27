/**
 * Right-side family-book chat. A popup invites a question, then the panel
 * finds a saved recording and plays the elder's original audio.
 */
import { useEffect, useRef } from 'react'
import Recorder from './Recorder.jsx'
import { IconChat, IconCloseChat, IconMic, IconSend } from './icons.jsx'

function BookAvatar() {
  return <img className="ask-avatar" src="/logo-512.png" alt="" />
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
  onRecordAnswer,
  onSeeWaiting,
  onAskAgain,
}) {
  const typing = askMode !== 'speak'
  const shownQuestion = answer?.question || askedQuestion
  const threadRef = useRef(null)

  useEffect(() => {
    const thread = threadRef.current
    if (!thread || (!shownQuestion && !busy && !answer)) return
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
                  <p className="ask-answer-title">{t('answerTitle')}</p>
                  <p className="muted">
                    {categoryLabel(answer.recording.category)} · {t('toldBy', { name: answer.recording.teller_name })}
                  </p>
                  <audio controls src={answer.recording.audio_url} preload="metadata">
                    {t('cannotPlay')}
                  </audio>
                  {answer.recording.title && <h3>{answer.recording.title}</h3>}
                  <p className="transcript" lang={answer.recording.language_code?.split('-')[0] || 'kok'}>
                    {answer.recording.transcript}
                  </p>
                  {answer.recording.english_translation && (
                    <>
                      <button type="button" className="ask-chip" onClick={onToggleEnglish}>
                        {showEnglish ? t('hideEnglish') : t('showEnglish')}
                      </button>
                      {showEnglish && <p className="transcript">{answer.recording.english_translation}</p>}
                    </>
                  )}
                  <button type="button" className="ask-chip solid" onClick={onOpenBook}>
                    {t('openInBook')}
                  </button>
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
                  <button type="button" className="ask-chip solid" onClick={onRecordAnswer}>
                    {t('recordAnswer')}
                  </button>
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
