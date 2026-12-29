/**
 * Main UI for आमचें दायज (Our Heritage): choose a language, then record or
 * upload a family story, save it, and read or edit the transcript.
 */
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import Recorder from './Recorder.jsx'
import FamilyBook from './FamilyBook.jsx'
import Landing from './Landing.jsx'
import AskChat from './AskChat.jsx'
import FamilySettings from './FamilySettings.jsx'
import Voice from './Voice.jsx'
import { CreateFamily, HowToStart, JoinFamily, LinkDevice } from './Onboarding.jsx'
import { IconHelp, IconLanguage, IconSave, IconSettings, IconUpload } from './icons.jsx'
import {
  apiFetch,
  clearFamilySession,
  onUnauthorized,
  readFamilySession,
  saveFamilySession,
} from './family.js'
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
  ['voice', 'voice'],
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

/** The part of a screen the browser Back button should return to. Help page changes stay on the same step. */
function historyPlace(view) {
  return [view.screen, view.helpFromHome, view.onboarding, view.changingLanguage].join('|')
}

function sameHistoryView(left, right) {
  return (
    left &&
    right &&
    historyPlace(left) === historyPlace(right) &&
    left.helpStartPage === right.helpStartPage
  )
}

function App() {
  const [recordings, setRecordings] = useState([])
  const [listError, setListError] = useState('')
  const [screen, setCurrentScreen] = useState('home')
  const [uiLanguage, setUiLanguage] = useState(readSavedLanguage)
  const [draftLanguage, setDraftLanguage] = useState('')
  const [changingLanguage, setChangingLanguage] = useState(false)
  const [recordStep, setRecordStep] = useState(1)
  const [uploadPreview, setUploadPreview] = useState('')
  const [askMode, setAskMode] = useState('type')
  const [typedQuestion, setTypedQuestion] = useState('')
  const [askedQuestion, setAskedQuestion] = useState('')
  const [askNote, setAskNote] = useState('')
  const [questionFile, setQuestionFile] = useState(null)
  const [chatOpen, setChatOpen] = useState(false)
  const [chatHintOpen, setChatHintOpen] = useState(true)
  const [answer, setAnswer] = useState(null)
  const [showAnswerEnglish, setShowAnswerEnglish] = useState(false)
  const [questions, setQuestions] = useState([])
  const [questionsReady, setQuestionsReady] = useState(false)
  const [pendingQuestion, setPendingQuestion] = useState(null)
  const [bookFocusId, setBookFocusId] = useState('')
  const [bookHighlight, setBookHighlight] = useState(null)
  const [family, setFamily] = useState(readFamilySession)
  const [onboarding, setOnboarding] = useState('help')
  const [helpFromHome, setHelpFromHome] = useState(false)
  const [helpStartPage, setHelpStartPage] = useState(0)
  const canEdit = family?.role === 'editor'
  const historyView = { screen, helpFromHome, onboarding, helpStartPage, changingLanguage }

  function setScreen(next) {
    if (next !== 'book') {
      setBookFocusId('')
      setBookHighlight(null)
    }
    setCurrentScreen(next)
  }
  const headerRef = useRef(null)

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
      const response = await apiFetch('/api/recordings')
      if (!response.ok) throw new Error(await readError(response))
      setRecordings(await response.json())
    } catch (err) {
      setListError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    }
  }

  useEffect(() => {
    if (!family) return
    if (screen === 'home' || screen === 'book') loadRecordings()
    if (screen === 'questions') loadQuestions()
  }, [screen, family])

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
      const response = await apiFetch('/api/questions')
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
      const response = await apiFetch(request.url, request.options)
      if (!response.ok) throw new Error(await readError(response))
      const result = await response.json()
      setAnswer(result)
      setShowAnswerEnglish(false)
      setChatOpen(true)
      setChatHintOpen(false)
    } catch (err) {
      setAskNote(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setStatus('idle')
    }
  }

  function openChat() {
    setChatOpen(true)
    setChatHintOpen(false)
  }

  function closeChat() {
    setChatOpen(false)
  }

  function askAgain() {
    setAnswer(null)
    setAskMode('type')
    setAskNote('')
    setTypedQuestion('')
    setAskedQuestion('')
    setQuestionFile(null)
    setShowAnswerEnglish(false)
  }

  function findTypedQuestion(question = typedQuestion) {
    const text = String(question || '').trim()
    if (!text) {
      setAskNote(t('writeFirst'))
      return
    }
    setTypedQuestion(text)
    setAskedQuestion(text)
    setChatOpen(true)
    setChatHintOpen(false)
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
    setAskedQuestion(t('spokenQuestion'))
    const body = new FormData()
    body.append('file', questionFile)
    body.append('language_code', uiLanguage)
    findAnswer({ url: '/api/ask/spoken', options: { method: 'POST', body } })
  }

  async function deleteRecording(recording) {
    setStatus('saving')
    setError('')
    try {
      const response = await apiFetch(`/api/recordings/${recording.id}`, { method: 'DELETE' })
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
      const response = await apiFetch('/api/recordings', {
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
      const response = await apiFetch(`/api/recordings/${recording.id}`, {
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
      const response = await apiFetch(`/api/recordings/${recording.id}/${action}`, {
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

  useEffect(() => {
    function showHistoryView(event) {
      const view = event.state
      if (!view?.aamcheView) return
      setCurrentScreen(view.screen || 'home')
      setHelpFromHome(Boolean(view.helpFromHome))
      setOnboarding(view.onboarding || 'help')
      setHelpStartPage(view.helpStartPage || 0)
      setChangingLanguage(Boolean(view.changingLanguage))
      if (view.changingLanguage) setDraftLanguage('')
      setBookFocusId('')
      setBookHighlight(null)
    }
    window.addEventListener('popstate', showHistoryView)
    return () => window.removeEventListener('popstate', showHistoryView)
  }, [])

  useEffect(() => {
    const view = { ...historyView, aamcheView: true }
    const current = window.history.state
    if (sameHistoryView(current, view)) return
    // The first screen replaces the empty entry. Later screen changes add one, so Back can return.
    // Turning a help page only updates the current entry.
    if (!current?.aamcheView || historyPlace(current) === historyPlace(view)) {
      window.history.replaceState(view, '')
      return
    }
    window.history.pushState(view, '')
  }, [screen, helpFromHome, onboarding, helpStartPage, changingLanguage])

  useEffect(() => {
    onUnauthorized(() => {
      setFamily(null)
      setOnboarding('help')
      setHelpFromHome(false)
      setHelpStartPage(0)
      setRecordings([])
      setQuestions([])
      setAnswer(null)
      setChatOpen(false)
      setScreen('home')
    })
    return () => onUnauthorized(null)
  }, [])

  useEffect(() => {
    if (!family) return undefined
    let cancelled = false
    apiFetch('/api/family')
      .then(async (response) => {
        if (!response.ok || cancelled) return
        const body = await response.json()
        const next = {
          ...family,
          familyName: body.family.name,
          memberName: body.me.name,
          role: body.me.role,
        }
        saveFamilySession(next)
        setFamily(next)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [family?.token])

  function enterFamily(session) {
    setFamily(session)
    setHelpFromHome(false)
    setOnboarding('help')
    setHelpStartPage(0)
    setScreen('home')
  }

  /** Tell the server first, then forget the session here and go back to the help page. */
  async function endSession(url) {
    const response = await apiFetch(url, { method: 'DELETE' })
    // A rejected token has already cleared the session in apiFetch.
    if (response.status === 401) return
    if (!response.ok) throw new Error(await readError(response))
    clearFamilySession()
    setFamily(null)
    setOnboarding('help')
    setHelpFromHome(false)
    setHelpStartPage(0)
    setRecordings([])
    setQuestions([])
    setAnswer(null)
    setChatOpen(false)
    setScreen('home')
  }

  useLayoutEffect(() => {
    const header = headerRef.current
    if (!header) return undefined
    const apply = () => {
      document.documentElement.style.setProperty(
        '--app-header-height',
        `${Math.ceil(header.getBoundingClientRect().height)}px`,
      )
    }
    apply()
    if (typeof ResizeObserver === 'undefined') return undefined
    const observer = new ResizeObserver(apply)
    observer.observe(header)
    return () => observer.disconnect()
  }, [uiLanguage, changingLanguage, screen])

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

  if (!family || helpFromHome) {
    return (
      <div className="app-shell">
        <header className="app-header" ref={headerRef}>
          <div className="brand-lockup">
            <img src="/logo-512.png" alt="" />
            <div className="brand">
              <h1 lang={ui.id}>{t('appName')}</h1>
              <p className="brand-tagline" lang={ui.id}>{t('tagline')}</p>
            </div>
          </div>
          <button
            type="button"
            className="change-language"
            onClick={() => {
              setDraftLanguage('')
              setChangingLanguage(true)
            }}
          >
            <IconLanguage />
            <span className="header-label">{t('changeLanguage')}</span>
          </button>
        </header>
        <main className="screen screen-plain">
          {onboarding === 'create' && !helpFromHome && (
            <CreateFamily
              t={t}
              languageId={ui.id}
              onCreated={enterFamily}
              onBack={() => window.history.back()}
            />
          )}
          {onboarding === 'join' && !helpFromHome && (
            <JoinFamily
              t={t}
              languageId={ui.id}
              onJoined={enterFamily}
              onBack={() => window.history.back()}
            />
          )}
          {onboarding === 'link' && !helpFromHome && (
            <LinkDevice
              t={t}
              languageId={ui.id}
              onLinked={enterFamily}
              onBack={() => window.history.back()}
            />
          )}
          {(helpFromHome || onboarding === 'help') && (
            <HowToStart
              t={t}
              languageId={ui.id}
              startPage={helpStartPage}
              onPage={setHelpStartPage}
              onCreate={() => {
                setHelpStartPage(4)
                setOnboarding('create')
              }}
              onJoin={() => {
                setHelpStartPage(4)
                setOnboarding('join')
              }}
              onLink={() => {
                setHelpStartPage(4)
                setOnboarding('link')
              }}
              onBack={helpFromHome ? () => window.history.back() : undefined}
            />
          )}
        </main>
      </div>
    )
  }

  const navItems = canEdit ? NAV : NAV.filter(([id]) => id !== 'record')

  return (
    <div className="app-shell">
      <header className="app-header" ref={headerRef}>
        <div className="brand-lockup">
          <img src="/logo-512.png" alt="" />
          <div className="brand">
            <h1 lang={ui.id}>{t('appName')}</h1>
            <p className="brand-tagline" lang={ui.id}>{t('tagline')}</p>
          </div>
        </div>
        <div className="header-tools">
          <button
            type="button"
            className="header-link"
            onClick={() => {
              setDraftLanguage('')
              setChangingLanguage(true)
            }}
          >
            <IconLanguage />
            <span className="header-label">{t('changeLanguage')}</span>
          </button>
          <button
            type="button"
            className="header-link"
            onClick={() => {
              setHelpStartPage(0)
              setHelpFromHome(true)
            }}
          >
            <IconHelp />
            <span className="header-label">{t('howItWorks')}</span>
          </button>
          <button type="button" className="header-link" onClick={() => setScreen('settings')}>
            <IconSettings />
            <span className="header-label">{t('familySettings')}</span>
          </button>
        </div>
        <nav className="desk-nav" aria-label="Main">
          {navItems.map(([id, key]) => (
            <button
              key={id}
              type="button"
              className={screen === id ? 'active' : ''}
              onClick={() => {
                setBookFocusId('')
                if (id === 'record') openRecord()
                else setScreen(id)
              }}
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
              {canEdit && (
                <button type="button" className="big-button" onClick={() => openRecord()}>
                  {t('recordNew')}
                </button>
              )}
            </div>
            <section className="home-voice card">
              <h2>{t('homeVoiceTitle')}</h2>
              <p>{t('homeVoiceHelp')}</p>
              <button type="button" className="big-button secondary" onClick={() => setScreen('voice')}>
                {t('openVoice')}
              </button>
            </section>
            {listError && (
              <p className="error" role="alert">
                {listError}
              </p>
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
                  {canEdit && (
                    <button type="button" className="big-button" onClick={() => openRecord(question)}>
                      {t('recordAnswer')}
                    </button>
                  )}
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

        {screen === 'settings' && (
          <FamilySettings
            t={t}
            session={family}
            onSession={(next) => {
              saveFamilySession(next)
              setFamily(next)
            }}
            onSignOut={() => endSession('/api/family/me/device')}
            onClose={() => window.history.back()}
          />
        )}

        {screen === 'voice' && <Voice t={t} canEdit={canEdit} languageCode={uiLanguage} />}

        {screen === 'book' && (
          <FamilyBook
            recordings={recordings}
            listError={listError}
            error={error}
            busy={busy}
            t={t}
            languageId={ui.id}
            focusRecordingId={bookFocusId}
            onFocused={() => {
              setBookFocusId('')
              setBookHighlight(null)
            }}
            focusHighlight={bookHighlight}
            canEdit={canEdit}
            onRecord={() => openRecord()}
            onRetry={(recording) => reprocess(recording, 'retry-transcription')}
            onReprocess={reprocess}
            onSaveTranscript={saveTranscript}
            onDelete={deleteRecording}
          />
        )}
      </main>

      <AskChat
        open={chatOpen}
        hintOpen={chatHintOpen}
        t={t}
        languageName={languageLabel(uiLanguage)}
        languageCode={uiLanguage}
        askMode={askMode}
        typedQuestion={typedQuestion}
        askedQuestion={askedQuestion}
        askNote={askNote}
        answer={answer}
        showEnglish={showAnswerEnglish}
        busy={busy}
        categoryLabel={categoryLabel}
        onOpen={openChat}
        onClose={closeChat}
        onDismissHint={() => setChatHintOpen(false)}
        onAskMode={(mode) => {
          setAskMode(mode)
          setAskNote('')
          if (mode === 'speak') setQuestionFile(null)
        }}
        onTypedChange={setTypedQuestion}
        onTypedSubmit={findTypedQuestion}
        onSpokenReady={setQuestionFile}
        onSpokenClear={() => setQuestionFile(null)}
        onSpokenSubmit={findSpokenQuestion}
        onToggleEnglish={() => setShowAnswerEnglish((open) => !open)}
        onOpenBook={() => {
          setChatOpen(false)
          setBookFocusId(answer?.recording?.id || '')
          setBookHighlight(
            answer?.matched_chunk ? { ...answer.matched_chunk, recordingId: answer.recording.id } : null,
          )
          setScreen('book')
        }}
        canRecord={canEdit}
        onRecordAnswer={() => {
          setChatOpen(false)
          openRecord(answer?.saved_question)
        }}
        onSeeWaiting={() => {
          setChatOpen(false)
          setScreen('questions')
        }}
        onAskAgain={askAgain}
      />

      <nav className="bottom-nav" aria-label="Main">
        {navItems.map(([id, key]) => (
          <button
            key={id}
            type="button"
            className={screen === id ? 'active' : ''}
            onClick={() => {
              setBookFocusId('')
              if (id === 'record') openRecord()
              else setScreen(id)
            }}
          >
            {t(key)}
          </button>
        ))}
      </nav>
    </div>
  )
}

export default App
