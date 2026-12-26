/**
 * Main UI for आमचें दायज (Our Heritage): record or upload a family story, save it,
 * and read or edit the transcript and English translation.
 */
import { useEffect, useState } from 'react'
import Recorder from './Recorder.jsx'
import FamilyBook from './FamilyBook.jsx'
import { IconSave, IconUpload } from './icons.jsx'
import './App.css'

const LANGUAGES = [
  { code: 'kok-IN', label: 'कोंकणी (Konkani)' },
  { code: 'mr-IN', label: 'मराठी (Marathi)' },
  { code: 'hi-IN', label: 'हिंदी (Hindi)' },
]

const APP_NAMES = {
  kok: 'आमचें दायज',
  mr: 'आमचा वारसा',
  hi: 'हमारी विरासत',
  en: 'Our Heritage',
}

const CATEGORIES = [
  { id: 'ritual', label: 'Ritual' },
  { id: 'culture', label: 'Culture' },
  { id: 'recipe', label: 'Recipe' },
  { id: 'story', label: 'Story' },
]

const EXAMPLE_QUESTIONS = [
  'How do we make the Christmas kuswar?',
  'What do we do on the morning of the feast?',
  'Who keeps the family songs?',
  'What was it like back then, when you were young, Grandma?',
  'Why do we celebrate Ganesh Chaturthi?',
]

function languageLabel(code) {
  return LANGUAGES.find((language) => language.code === code)?.label || code
}

function makePreview(file) {
  try {
    return URL.createObjectURL(file)
  } catch {
    return ''
  }
}

function categoryLabel(id) {
  return CATEGORIES.find((item) => item.id === id)?.label || id
}

async function readError(response) {
  const data = await response.json().catch(() => ({}))
  return data.detail || data.error || 'Something went wrong. Please try again.'
}

function App() {
  const [recordings, setRecordings] = useState([])
  const [listError, setListError] = useState('')
  const [screen, setScreen] = useState('home')
  const [recordStep, setRecordStep] = useState(1)
  const [uploadPreview, setUploadPreview] = useState('')
  const [nameLanguage, setNameLanguage] = useState('kok')
  const [showTranslatedName, setShowTranslatedName] = useState(false)
  const [askMode, setAskMode] = useState('')
  const [typedQuestion, setTypedQuestion] = useState('')
  const [askNote, setAskNote] = useState('')

  const [file, setFile] = useState(null)
  const [fileSource, setFileSource] = useState('upload')
  const [tellerName, setTellerName] = useState('')
  const [language, setLanguage] = useState('kok-IN')
  const [category, setCategory] = useState('story')
  const [consent, setConsent] = useState(false)
  const [isRecording, setIsRecording] = useState(false)

  const [status, setStatus] = useState('idle')
  const [error, setError] = useState('')
  async function loadRecordings() {
    setListError('')
    try {
      const response = await fetch('/api/recordings')
      if (!response.ok) throw new Error(await readError(response))
      setRecordings(await response.json())
    } catch (err) {
      setListError(err.message === 'Failed to fetch' ? 'Cannot reach the server. Is the backend running?' : err.message)
    }
  }

  useEffect(() => {
    if (screen === 'home' || screen === 'book') loadRecordings()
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

  function openRecord() {
    resetRecordFlow()
    setScreen('record')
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

    try {
      const response = await fetch('/api/recordings', {
        method: 'POST',
        body,
      })
      if (!response.ok) throw new Error(await readError(response))
      resetRecordFlow()
      await loadRecordings()
      setScreen('book')
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? 'Cannot reach the server. Is the backend running?' : err.message)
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
      setError(err.message === 'Failed to fetch' ? 'Cannot reach the server. Is the backend running?' : err.message)
    } finally {
      setStatus('idle')
    }
  }

  async function retry(recording) {
    await reprocess(recording, 'retry-transcription')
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
      setError(err.message === 'Failed to fetch' ? 'Cannot reach the server. Is the backend running?' : err.message)
    } finally {
      setStatus('idle')
    }
  }

  const busy = status === 'saving'
  const showingOtherName = showTranslatedName && nameLanguage !== 'kok'
  const appName = showingOtherName ? APP_NAMES[nameLanguage] : APP_NAMES.kok

  return (
    <div className="app-shell">
      <header className="app-header">
        <img src="/logo-512.png" alt="" />
        <div className="brand">
          <h1 lang={showingOtherName ? nameLanguage : 'kok'}>{appName}</h1>
          <p>Keep what is fading, for the next generation</p>
        </div>
        <div className="lang-tools">
          <button
            type="button"
            aria-label="Show the name in the other language"
            onClick={() => setShowTranslatedName((open) => !open)}
          >
            ⇄
          </button>
          <select
            aria-label="Language for the app name"
            value={nameLanguage}
            onChange={(event) => {
              const next = event.target.value
              setNameLanguage(next)
              setShowTranslatedName(next !== 'kok')
            }}
          >
            <option value="kok">कोंकणी</option>
            <option value="mr">मराठी</option>
            <option value="hi">हिंदी</option>
            <option value="en">English</option>
          </select>
        </div>
        <nav className="desk-nav" aria-label="Main">
          {[
            ['home', 'Home'],
            ['book', 'Book'],
            ['record', 'Record'],
            ['questions', 'Questions'],
          ].map(([id, label]) => (
            <button
              key={id}
              type="button"
              className={screen === id ? 'active' : ''}
              onClick={() => (id === 'record' ? openRecord() : setScreen(id))}
            >
              {label}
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
                  <h2>आमचें दायज</h2>
                  <p>Each page is one recording: the original voice, and the words that were spoken.</p>
                  <p className="muted">
                    {recordings.length === 0
                      ? 'No pages yet. Record the first page.'
                      : `${recordings.length} recording${recordings.length === 1 ? '' : 's'} inside. Open the book, then choose Rituals, Culture, Recipes, or Stories.`}
                  </p>
                  <button type="button" className="big-button secondary" onClick={() => setScreen('book')}>
                    Open the family book
                  </button>
                </div>
                <div className="page-block" aria-hidden="true" />
              </div>
            <button type="button" className="big-button" onClick={openRecord}>
              Record a new page
            </button>
            </div>
            <section className="card ask-card">
              <h2>Ask the family book</h2>
              <p>Ask a question. The book finds the elder's recording and plays it.</p>
              <button
                type="button"
                className="big-button"
                onClick={() => {
                  setAskMode('speak')
                  setAskNote('Finding the elder\'s recording for a question needs backend work before this can be used.')
                }}
              >
                Speak a question
              </button>
              <button
                type="button"
                className="big-button secondary"
                onClick={() => {
                  setAskMode('type')
                  setAskNote('')
                }}
              >
                Type a question
              </button>
              {askMode === 'type' && (
                <>
                  <label className="field">
                    <span>Your question</span>
                    <input
                      value={typedQuestion}
                      onChange={(event) => setTypedQuestion(event.target.value)}
                      placeholder="How do we make the Christmas kuswar?"
                    />
                  </label>
                  <button
                    type="button"
                    className="big-button"
                    onClick={() => setAskNote('Finding the elder\'s recording for a question needs backend work before this can be used.')}
                  >
                    Find the recording
                  </button>
                </>
              )}
              <h3>Or tap an example</h3>
              {EXAMPLE_QUESTIONS.map((question) => (
                <button
                  key={question}
                  type="button"
                  className="choice"
                  onClick={() => {
                    setTypedQuestion(question)
                    setAskMode('type')
                    setAskNote('Finding the elder\'s recording for a question needs backend work before this can be used.')
                  }}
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

        {screen === 'questions' && (
          <section className="card">
            <h2>Questions waiting for an answer</h2>
            <p>This screen needs backend work before it can be used.</p>
          </section>
        )}

        {screen === 'record' && (
          <section className="record-screen card">
            {busy ? (
              <>
                <p className="steps">Saving</p>
                <h2>Putting this recording in the book</h2>
                <p role="status">Saving the recording and writing the words. A longer story can take a few minutes.</p>
              </>
            ) : (
              <>
                {recordStep === 1 && (
                  <>
                    <p className="steps">Step 1 of 4 · Add a new page</p>
                    <h2>Who is speaking?</h2>
                    <p>Name, language, and the kind of page.</p>

                    <label className="field">
                      <span>Teller's name</span>
                      <input value={tellerName} onChange={(event) => setTellerName(event.target.value)} required />
                    </label>

                    <label className="field">
                      <span>Language spoken</span>
                      <select value={language} onChange={(event) => setLanguage(event.target.value)}>
                        {LANGUAGES.map((lang) => (
                          <option key={lang.code} value={lang.code}>
                            {lang.label}
                          </option>
                        ))}
                      </select>
                    </label>

                    <label className="field">
                      <span>This page is a</span>
                      <select value={category} onChange={(event) => setCategory(event.target.value)}>
                        {CATEGORIES.map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.label}
                          </option>
                        ))}
                      </select>
                    </label>

                    <label className="check">
                      <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
                      <span>The teller has agreed to be recorded</span>
                    </label>

                    <button
                      type="button"
                      className="big-button"
                      disabled={!tellerName.trim() || !consent}
                      onClick={() => setRecordStep(2)}
                    >
                      Continue to record
                    </button>
                  </>
                )}

                {(recordStep === 2 || (recordStep === 3 && fileSource === 'recording')) && (
                  <>
                    <p className="steps">Step {recordStep} of 4 · Add a new page</p>
                    <h2>{recordStep === 2 ? 'Record their voice' : 'Listen, then keep or record again'}</h2>
                    {recordStep === 2 && <p>The words below are only a guide. The saved page uses the recording.</p>}
                    <Recorder
                      language={language}
                      startLabel="Start recording"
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
                        <span>Or upload an audio file</span>
                        <span className="upload-control">
                          <IconUpload />
                          Choose audio file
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
                    <p className="steps">Step 3 of 4 · Add a new page</p>
                    <h2>Listen, then keep or choose another file</h2>
                    {uploadPreview && (
                      <audio controls src={uploadPreview}>
                        Your browser cannot play this recording.
                      </audio>
                    )}
                    {file && <p className="status">Ready to check: {file.name}</p>}
                    <div className="stack-actions">
                      <button type="button" className="big-button" onClick={() => setRecordStep(4)} disabled={!file}>
                        This recording is good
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
                        Choose another file
                      </button>
                    </div>
                  </>
                )}

                {recordStep === 4 && (
                  <>
                    <p className="steps">Step 4 of 4 · Add a new page</p>
                    <h2>Save this page in the book</h2>
                    <p>
                      {tellerName} · {categoryLabel(category)} · {languageLabel(language)}
                    </p>
                    <p>The original voice is kept. The words on the page are written from that recording.</p>
                    <button type="button" className="big-button" onClick={saveRecording} disabled={!file || !consent}>
                      <IconSave />
                      Save this page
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
            onRecord={openRecord}
            onRetry={retry}
            onReprocess={reprocess}
            onSaveTranscript={saveTranscript}
          />
        )}
      </main>

      <nav className="bottom-nav" aria-label="Main">
        {[
          ['home', 'Home'],
          ['book', 'Book'],
          ['record', 'Record'],
          ['questions', 'Questions'],
        ].map(([id, label]) => (
          <button
            key={id}
            type="button"
            className={screen === id ? 'active' : ''}
            onClick={() => (id === 'record' ? openRecord() : setScreen(id))}
          >
            {label}
          </button>
        ))}
      </nav>
    </div>
  )
}

export default App
