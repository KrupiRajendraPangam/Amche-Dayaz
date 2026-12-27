/**
 * Main UI for आमचें दायज (Our Heritage): choose a language, then record or
 * upload a family story, save it, and read or edit the transcript.
 */
import { useEffect, useState } from 'react'
import Recorder from './Recorder.jsx'
import FamilyBook from './FamilyBook.jsx'
import Landing from './Landing.jsx'
import { IconSave, IconUpload } from './icons.jsx'
import { LANGUAGES, languageByCode, readSavedLanguage, saveLanguage } from './languages.js'
import { translate } from './i18n.js'
import './App.css'

const CATEGORIES = [
  { id: 'ritual', key: 'ritual' },
  { id: 'culture', key: 'culture' },
  { id: 'recipe', key: 'recipe' },
  { id: 'story', key: 'story' },
]

const NAV = [
  ['home', 'home'],
  ['book', 'book'],
  ['record', 'record'],
  ['questions', 'questions'],
]

function languageLabel(code) {
  const language = languageByCode(code)
  return `${language.native} (${language.english})`
}

function makePreview(file) {
  try {
    return URL.createObjectURL(file)
  } catch {
    return ''
  }
}

function applyDocumentLanguage(code) {
  const language = languageByCode(code)
  document.documentElement.lang = language.id
  document.documentElement.dir = ['ur', 'ks', 'sd'].includes(language.id) ? 'rtl' : 'ltr'
}

function App() {
  const [recordings, setRecordings] = useState([])
  const [listError, setListError] = useState('')
  const [screen, setScreen] = useState('home')
  const [uiLanguage, setUiLanguage] = useState(readSavedLanguage)
  const [draftLanguage, setDraftLanguage] = useState('')
  const [changingLanguage, setChangingLanguage] = useState(false)
  const [recordStep, setRecordStep] = useState(1)
  const [uploadPreview, setUploadPreview] = useState('')
  const [askMode, setAskMode] = useState('')
  const [typedQuestion, setTypedQuestion] = useState('')
  const [askNote, setAskNote] = useState('')
  const [questionFile, setQuestionFile] = useState(null)
  const [answer, setAnswer] = useState(null)
  const [showAnswerEnglish, setShowAnswerEnglish] = useState(false)
  const [questions, setQuestions] = useState([])
  const [questionsReady, setQuestionsReady] = useState(false)
  const [pendingQuestion, setPendingQuestion] = useState(null)

  const [file, setFile] = useState(null)
  const [fileSource, setFileSource] = useState('upload')
  const [tellerName, setTellerName] = useState('')
  const [language, setLanguage] = useState(readSavedLanguage() || 'kok-IN')
  const [category, setCategory] = useState('story')
  const [consent, setConsent] = useState(false)
  const [isRecording, setIsRecording] = useState(false)

  const [status, setStatus] = useState('idle')
  const [error, setError] = useState('')

  const ui = languageByCode(uiLanguage || draftLanguage || 'kok-IN')
  const t = (key, vars) => translate(ui.id, key, vars)

  function categoryLabel(id) {
    return t(CATEGORIES.find((item) => item.id === id)?.key || id)
  }

  async function readError(response) {
    const data = await response.json().catch(() => ({}))
    return data.detail || data.error || t('tryAgain')
  }

  async function loadRecordings() {
    setListError('')
    try {
      const response = await fetch('/api/recordings')
      if (!response.ok) throw new Error(await readError(response))
      setRecordings(await response.json())
    } catch (err) {
      setListError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    }
  }

  useEffect(() => {
    if (screen === 'home' || screen === 'book') loadRecordings()
    if (screen === 'questions') loadQuestions()
  }, [screen])

  useEffect(() => {
    const pending = recordings.some((item) => item.transcript_status === 'pending')
    if (!pending) return undefined
    const timer = setInterval(() => loadRecordings(), 3000)
    return () => clearInterval(timer)
  }, [recordings, screen])

  function clearUploadPreview() {
    if (uploadPreview) URL.revokeObjectURL(uploadPreview)
    setUploadPreview('')
  }

  function resetRecordFlow() {
    clearUploadPreview()
    setFile(null)
    setFileSource('upload')
    setTellerName('')
    setConsent(false)
    setRecordStep(1)
    setError('')
  }

  function openRecord(question = null) {
    resetRecordFlow()
    setPendingQuestion(question)
    setScreen('record')
  }

  async function loadQuestions() {
    setListError('')
    setQuestionsReady(false)
    try {
      const response = await fetch('/api/questions')
      if (!response.ok) throw new Error(await readError(response))
      setQuestions(await response.json())
    } catch (err) {
      setListError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setQuestionsReady(true)
    }
  }

  async function findAnswer(request) {
    setStatus('saving')
    setAskNote('')
    setError('')
    try {
      const response = await fetch(request.url, request.options)
      if (!response.ok) throw new Error(await readError(response))
      const result = await response.json()
      setAnswer(result)
      setShowAnswerEnglish(false)
      setScreen('answer')
    } catch (err) {
      setAskNote(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setStatus('idle')
    }
  }

  function findTypedQuestion(question = typedQuestion) {
    const text = question.trim()
    if (!text) {
      setAskNote(t('writeFirst'))
      return
    }
    setTypedQuestion(text)
    findAnswer({
      url: '/api/ask',
      options: {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: text, language_code: uiLanguage }),
      },
    })
  }

  function findSpokenQuestion() {
    if (!questionFile) return
    const body = new FormData()
    body.append('file', questionFile)
    body.append('language_code', uiLanguage)
    findAnswer({ url: '/api/ask/spoken', options: { method: 'POST', body } })
  }

  async function deleteRecording(recording) {
    setStatus('saving')
    setError('')
    try {
      const response = await fetch(`/api/recordings/${recording.id}`, { method: 'DELETE' })
      if (!response.ok) throw new Error(await readError(response))
      await loadRecordings()
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setStatus('idle')
    }
  }

  async function saveRecording() {
    if (!file) return

    setStatus('saving')
    setError('')

    const body = new FormData()
    body.append('file', file)
    body.append('teller_name', tellerName)
    body.append('language_code', language)
    body.append('category', category)
    body.append('consent_given', consent ? 'true' : 'false')
    body.append('source', fileSource)
    if (pendingQuestion) body.append('question_id', pendingQuestion.id)

    try {
      const response = await fetch('/api/recordings', {
        method: 'POST',
        body,
      })
      if (!response.ok) throw new Error(await readError(response))
      resetRecordFlow()
      setPendingQuestion(null)
      await loadRecordings()
      setScreen('book')
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setStatus('idle')
    }
  }

  async function saveTranscript(recording, transcript) {
    setStatus('saving')
    setError('')
    const body = new FormData()
    body.append('transcript', transcript)
    try {
      const response = await fetch(`/api/recordings/${recording.id}`, {
        method: 'PATCH',
        body,
      })
      if (!response.ok) throw new Error(await readError(response))
      await loadRecordings()
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setStatus('idle')
    }
  }

  async function reprocess(recording, action = 'reprocess') {
    setStatus('saving')
    setError('')
    try {
      const response = await fetch(`/api/recordings/${recording.id}/${action}`, {
        method: 'POST',
      })
      if (!response.ok) throw new Error(await readError(response))
      await loadRecordings()
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setStatus('idle')
    }
  }

  const busy = status === 'saving'
  const exampleQuestions = [t('example1'), t('example2')]
  const showLanding = !uiLanguage || changingLanguage

  function chooseLanguage(code) {
    saveLanguage(code)
    setUiLanguage(code)
    setDraftLanguage(code)
    setLanguage(code)
    setChangingLanguage(false)
    applyDocumentLanguage(code)
    setScreen('home')
  }

  useEffect(() => {
    if (uiLanguage) applyDocumentLanguage(uiLanguage)
  }, [uiLanguage])

  if (showLanding) {
    return (
      <div className="app-shell">
        <Landing
          selected={draftLanguage}
          onSelect={setDraftLanguage}
          onContinue={() => chooseLanguage(draftLanguage)}
        />
      </div>
    )
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <img src="/logo-512.png" alt="" />
        <div className="brand">
          <h1 lang={ui.id}>{t('appName')}</h1>
          <p lang={ui.id}>{t('tagline')}</p>
        </div>
        <button
          type="button"
          className="change-language"
          onClick={() => {
            setDraftLanguage('')
            setChangingLanguage(true)
          }}
        >
          {t('changeLanguage')}
        </button>
        <nav className="desk-nav" aria-label="Main">
          {NAV.map(([id, key]) => (
            <button
              key={id}
              type="button"
              className={screen === id ? 'active' : ''}
              onClick={() => (id === 'record' ? openRecord() : setScreen(id))}
            >
              {t(key)}
            </button>
          ))}
        </nav>
      </header>

      <main className="screen">
        {screen === 'home' && (
          <section className="home">
            <div className="home-book">
              <div className="closed-book">
                <div className="spine" aria-hidden="true" />
                <div className="front">
                  <img src="/logo-512.png" alt="" />
                  <h2 lang="kok">आमचें दायज</h2>
                  <p className="home-tagline">{t('tagline')}</p>
                  <p>{t('eachPage')}</p>
                  <p className="muted">
                    {recordings.length === 0
                      ? t('noPagesHome')
                      : recordings.length === 1
                        ? t('oneRecordingInside')
                        : t('recordingsInside', { count: recordings.length })}
                  </p>
                  <button type="button" className="big-button secondary" onClick={() => setScreen('book')}>
                    {t('openBook')}
                  </button>
                </div>
                <div className="page-block" aria-hidden="true" />
              </div>
              <button type="button" className="big-button" onClick={() => openRecord()}>
                {t('recordNew')}
              </button>
            </div>
            <section className="card ask-card">
              <h2>{t('askTitle')}</h2>
              <p>{t('askHelp')}</p>
              <p className="ask-language">
                {t('questionLanguage')}: {languageLabel(uiLanguage)}
              </p>
              <button
                type="button"
                className="big-button"
                onClick={() => {
                  setAskMode('speak')
                  setAskNote('')
                  setQuestionFile(null)
                }}
              >
                {t('speakQuestion')}
              </button>
              {askMode === 'speak' && (
                <>
                  <p>{t('speakThenFind')}</p>
                  <Recorder
                    language={uiLanguage}
                    startLabel={t('speakYourQuestion')}
                    t={t}
                    onRecorded={(recorded) => setQuestionFile(recorded)}
                    onCleared={() => setQuestionFile(null)}
                    onKeep={findSpokenQuestion}
                  />
                </>
              )}
              <button
                type="button"
                className="big-button secondary"
                onClick={() => {
                  setAskMode('type')
                  setAskNote('')
                }}
              >
                {t('typeQuestion')}
              </button>
              {askMode === 'type' && (
                <>
                  <label className="field">
                    <span>{t('yourQuestion')}</span>
                    <input
                      value={typedQuestion}
                      onChange={(event) => setTypedQuestion(event.target.value)}
                      placeholder={t('example1')}
                    />
                  </label>
                  <button type="button" className="big-button" onClick={() => findTypedQuestion()} disabled={busy}>
                    {t('findRecording')}
                  </button>
                </>
              )}
              <h3>{t('orTapExample')}</h3>
              {exampleQuestions.map((question) => (
                <button
                  key={question}
                  type="button"
                  className="choice"
                  onClick={() => findTypedQuestion(question)}
                >
                  {question}
                </button>
              ))}
              {askNote && (
                <p className="status" role="status">
                  {askNote}
                </p>
              )}
            </section>
            {listError && (
              <p className="error" role="alert">
                {listError}
              </p>
            )}
          </section>
        )}

        {screen === 'answer' && answer && (
          <section className="card answer-screen">
            {answer.status === 'answered' ? (
              <>
                <h2>{t('answerTitle')}</h2>
                <p>{answer.question}</p>
                <p className="muted">
                  {categoryLabel(answer.recording.category)} · {t('toldBy', { name: answer.recording.teller_name })}
                </p>
                <audio controls src={answer.recording.audio_url} preload="metadata">
                  {t('cannotPlay')}
                </audio>
                {answer.recording.title && <h3>{answer.recording.title}</h3>}
                <h3>{t('whatWasSaid')}</h3>
                <p className="transcript" lang={answer.recording.language_code?.split('-')[0] || 'kok'}>
                  {answer.recording.transcript}
                </p>
                {answer.recording.english_translation && (
                  <>
                    <button
                      type="button"
                      className="big-button secondary"
                      onClick={() => setShowAnswerEnglish((open) => !open)}
                    >
                      {showAnswerEnglish ? t('hideEnglish') : t('showEnglish')}
                    </button>
                    {showAnswerEnglish && <p className="transcript">{answer.recording.english_translation}</p>}
                  </>
                )}
                <button type="button" className="big-button" onClick={() => setScreen('book')}>
                  {t('openInBook')}
                </button>
              </>
            ) : (
              <>
                <h2>{t('notToldYet')}</h2>
                <p>{answer.question}</p>
                <p>{t('notToldHelp')}</p>
                <button
                  type="button"
                  className="big-button"
                  onClick={() => openRecord(answer.saved_question)}
                >
                  {t('recordAnswer')}
                </button>
                <button type="button" className="big-button secondary" onClick={() => setScreen('questions')}>
                  {t('seeWaiting')}
                </button>
              </>
            )}
          </section>
        )}

        {screen === 'questions' && (
          <section className="questions-screen">
            <h2>{t('waitingTitle')}</h2>
            <p>{t('waitingHelp')}</p>
            {listError && (
              <p className="error" role="alert">
                {listError}
              </p>
            )}
            {!questionsReady && <p role="status">{t('lookingQuestions')}</p>}
            {questionsReady && questions.length === 0 && <p>{t('noWaiting')}</p>}
            <div className="stack-actions">
              {questions.map((question) => (
                <article className="card" key={question.id}>
                  <p>{question.question_text}</p>
                  <button type="button" className="big-button" onClick={() => openRecord(question)}>
                    {t('recordAnswer')}
                  </button>
                </article>
              ))}
            </div>
          </section>
        )}

        {screen === 'record' && (
          <section className="record-screen card">
            {busy ? (
              <>
                <p className="steps">{t('saving')}</p>
                <h2>{t('savingTitle')}</h2>
                <p role="status">{t('savingHelp')}</p>
              </>
            ) : (
              <>
                {recordStep === 1 && (
                  <>
                    <p className="steps">{t('stepOf', { step: 1 })}</p>
                    <h2>{t('whoSpeaking')}</h2>
                    {pendingQuestion && <p>{t('answering', { question: pendingQuestion.question_text })}</p>}
                    <p>{t('nameLanguageKind')}</p>

                    <label className="field">
                      <span>{t('tellerName')}</span>
                      <input value={tellerName} onChange={(event) => setTellerName(event.target.value)} required />
                    </label>

                    <label className="field">
                      <span>{t('languageSpoken')}</span>
                      <select value={language} onChange={(event) => setLanguage(event.target.value)}>
                        {LANGUAGES.map((lang) => (
                          <option key={lang.code} value={lang.code}>
                            {languageLabel(lang.code)}
                          </option>
                        ))}
                      </select>
                    </label>

                    <label className="field">
                      <span>{t('pageIsA')}</span>
                      <select value={category} onChange={(event) => setCategory(event.target.value)}>
                        {CATEGORIES.map((item) => (
                          <option key={item.id} value={item.id}>
                            {t(item.key)}
                          </option>
                        ))}
                      </select>
                    </label>

                    <label className="check">
                      <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
                      <span>{t('consent')}</span>
                    </label>

                    <button
                      type="button"
                      className="big-button"
                      disabled={!tellerName.trim() || !consent}
                      onClick={() => setRecordStep(2)}
                    >
                      {t('continueRecord')}
                    </button>
                  </>
                )}

                {(recordStep === 2 || (recordStep === 3 && fileSource === 'recording')) && (
                  <>
                    <p className="steps">{t('stepOf', { step: recordStep })}</p>
                    <h2>{recordStep === 2 ? t('recordVoice') : t('listenKeep')}</h2>
                    {recordStep === 2 && <p>{t('wordsGuide')}</p>}
                    <Recorder
                      language={language}
                      startLabel={t('startRecording')}
                      t={t}
                      onKeep={recordStep === 3 ? () => setRecordStep(4) : undefined}
                      onRecorded={(recorded) => {
                        clearUploadPreview()
                        setFile(recorded)
                        setFileSource('recording')
                      }}
                      onCleared={() => {
                        setFile(null)
                        setFileSource('upload')
                        setRecordStep(1)
                      }}
                      onStopped={() => setRecordStep(3)}
                      onRecordingChange={(recording) => {
                        setIsRecording(recording)
                        if (recording) setRecordStep(2)
                      }}
                    />
                    {recordStep === 2 && (
                      <label className="field upload-field">
                        <span>{t('orUpload')}</span>
                        <span className="upload-control">
                          <IconUpload />
                          {t('chooseFile')}
                        </span>
                        <input
                          type="file"
                          accept="audio/*,.m4a,.webm,.opus,.amr"
                          onChange={(event) => {
                            const next = event.target.files?.[0] ?? null
                            clearUploadPreview()
                            setFile(next)
                            setFileSource('upload')
                            if (next) {
                              setUploadPreview(makePreview(next))
                              setRecordStep(3)
                            }
                          }}
                          disabled={isRecording}
                        />
                      </label>
                    )}
                  </>
                )}

                {recordStep === 3 && fileSource === 'upload' && (
                  <>
                    <p className="steps">{t('stepOf', { step: 3 })}</p>
                    <h2>{t('listenUpload')}</h2>
                    {uploadPreview && (
                      <audio controls src={uploadPreview}>
                        {t('cannotPlay')}
                      </audio>
                    )}
                    {file && <p className="status">{t('readyCheck', { name: file.name })}</p>}
                    <div className="stack-actions">
                      <button type="button" className="big-button" onClick={() => setRecordStep(4)} disabled={!file}>
                        {t('recordingGood')}
                      </button>
                      <button
                        type="button"
                        className="big-button secondary"
                        onClick={() => {
                          clearUploadPreview()
                          setFile(null)
                          setRecordStep(2)
                        }}
                      >
                        {t('anotherFile')}
                      </button>
                    </div>
                  </>
                )}

                {recordStep === 4 && (
                  <>
                    <p className="steps">{t('stepOf', { step: 4 })}</p>
                    <h2>{t('savePageTitle')}</h2>
                    <p>
                      {tellerName} · {categoryLabel(category)} · {languageLabel(language)}
                    </p>
                    <p>{t('voiceKept')}</p>
                    <button type="button" className="big-button" onClick={saveRecording} disabled={!file || !consent}>
                      <IconSave />
                      {t('savePage')}
                    </button>
                    {error && (
                      <p className="error" role="alert">
                        {error}
                      </p>
                    )}
                  </>
                )}
              </>
            )}
          </section>
        )}

        {screen === 'book' && (
          <FamilyBook
            recordings={recordings}
            listError={listError}
            error={error}
            busy={busy}
            t={t}
            languageId={ui.id}
            onRecord={() => openRecord()}
            onRetry={(recording) => reprocess(recording, 'retry-transcription')}
            onReprocess={reprocess}
            onSaveTranscript={saveTranscript}
            onDelete={deleteRecording}
          />
        )}
      </main>

      <nav className="bottom-nav" aria-label="Main">
        {NAV.map(([id, key]) => (
          <button
            key={id}
            type="button"
            className={screen === id ? 'active' : ''}
            onClick={() => (id === 'record' ? openRecord() : setScreen(id))}
          >
            {t(key)}
          </button>
        ))}
      </nav>
    </div>
  )
}

export default App
