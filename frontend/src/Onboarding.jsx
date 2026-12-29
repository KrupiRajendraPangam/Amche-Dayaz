/**
 * First-run help, and the screens for creating or joining a family book.
 */
import { useEffect, useState } from 'react'
import { apiFetch, saveFamilySession, sessionFromResponse } from './family.js'

const RTL = new Set(['ur', 'ks', 'sd'])

function pageProps(languageId) {
  return { lang: languageId, dir: RTL.has(languageId) ? 'rtl' : 'ltr' }
}

function HelpIcon({ kind }) {
  const paths = {
    welcome: 'M6 4h9l3 3v13H6V4Zm2 4v2h8V8H8Zm0 4v2h8v-2H8Zm0 4v2h5v-2H8Z',
    start: 'M4 6h7v12H4V6Zm9 0h7v12h-7V6Zm-7 2v8h3V8H6Zm9 0v8h3V8h-3Z',
    record: 'M12 14a3 3 0 0 0 3-3V6a3 3 0 1 0-6 0v5a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-3.08A7 7 0 0 0 19 11h-2Z',
    voice: 'M12 3a4 4 0 0 0-4 4v5a4 4 0 0 0 8 0V7a4 4 0 0 0-4-4Zm-7 9a7 7 0 0 0 6 6.92V21h2v-2.08A7 7 0 0 0 19 12h-2a5 5 0 0 1-10 0H5Zm3 8h8v2H8v-2Z',
    ask: 'M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9l-4 3v-3H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Zm2 4v2h10V8H7Zm0 4v2h7v-2H7Z',
    invite: 'M8 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm8 0a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM3 19a5 5 0 0 1 10 0H3Zm8 0a5 5 0 0 1 10 0h-10Z',
  }
  return (
    <svg className="onboarding-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path fill="currentColor" d={paths[kind]} />
    </svg>
  )
}

export function HowToStart({ t, languageId, onCreate, onJoin, onLink, onBack, onPage, startPage = 0 }) {
  const pages = [
    { kind: 'welcome', title: t('howToStart'), body: t('voiceFirst') },
    { kind: 'start', title: t('helpStartTitle'), body: t('helpStartBody') },
    { kind: 'record', title: t('helpRecordTitle'), body: t('helpRecordBody') },
    { kind: 'ask', title: t('helpAskTitle'), body: t('helpAskBody') },
    { kind: 'voice', title: t('helpVoiceTitle'), body: t('helpVoiceBody') },
    { kind: 'invite', title: t('helpInviteTitle'), body: t('helpInviteBody') },
  ]
  const [page, setPage] = useState(startPage)
  const current = pages[page]
  const last = page === pages.length - 1

  useEffect(() => {
    onPage?.(page)
  }, [page])

  function goBack() {
    if (page > 0) setPage(page - 1)
    else onBack?.()
  }

  return (
    <section className="onboarding onboarding-pager" {...pageProps(languageId)}>
      <p className="onboarding-progress">{t('helpProgress', { step: page + 1, total: pages.length })}</p>
      <div className="onboarding-dots" aria-hidden="true">
        {pages.map((item, index) => (
          <span key={item.kind} className={index === page ? 'onboarding-dot active' : 'onboarding-dot'} />
        ))}
      </div>
      <div className="onboarding-visual">
        <span className="onboarding-number">{page + 1}</span>
        <HelpIcon kind={current.kind} />
      </div>
      <h1>{current.title}</h1>
      <p className="onboarding-lead">{current.body}</p>
      {last && (
        <>
          <p>{t('helpOriginal')}</p>
          <p>{t('helpLanguage')}</p>
        </>
      )}
      <div className="stack-actions onboarding-nav">
        {last && !onBack && (
          <>
            <button type="button" className="big-button" onClick={onCreate}>
              {t('createFamily')}
            </button>
            <button type="button" className="big-button secondary" onClick={onJoin}>
              {t('joinFamily')}
            </button>
            <button type="button" className="big-button secondary" onClick={onLink}>
              {t('haveBook')}
            </button>
          </>
        )}
        {!last && (
          <button type="button" className="big-button" onClick={() => setPage(page + 1)}>
            {t('helpNext')}
          </button>
        )}
        {(page > 0 || onBack) && (
          <button type="button" className="big-button secondary" onClick={goBack}>
            {t('back')}
          </button>
        )}
      </div>
    </section>
  )
}

async function readFailure(response, t) {
  if (response.status === 429) return t('tooManyJoins')
  const data = await response.json().catch(() => ({}))
  if (response.status === 404) return t('codeFailed')
  return data.detail || t('tryAgain')
}

/** Show a new invite code once, straight after creating or claiming a book. */
function NewInviteCode({ t, languageId, family, onDone }) {
  const [copied, setCopied] = useState(false)
  const share = t('shareCode', { code: family.invite_code, family: family.family_name })
  return (
    <section className="onboarding" {...pageProps(languageId)}>
      <h1>{t('yourInviteCode')}</h1>
      <p>{t('shareThisCode')}</p>
      <p className="invite-code">{family.invite_code}</p>
      <div className="stack-actions">
        <button
          type="button"
          className="big-button secondary"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(family.invite_code)
              setCopied(true)
            } catch {
              setCopied(false)
            }
          }}
        >
          {copied ? t('copied') : t('copyCode')}
        </button>
        <a className="big-button secondary" href={`https://wa.me/?text=${encodeURIComponent(share)}`}>
          {t('shareWhatsApp')}
        </a>
        <button type="button" className="big-button" onClick={() => onDone(sessionFromResponse(family))}>
          {t('goHome')}
        </button>
      </div>
    </section>
  )
}

export function CreateFamily({ t, languageId, onCreated, onBack }) {
  const [familyName, setFamilyName] = useState('')
  const [memberName, setMemberName] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState(null)

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const response = await apiFetch('/api/families', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: familyName, member_name: memberName }),
      })
      if (!response.ok) throw new Error(await readFailure(response, t))
      const body = await response.json()
      saveFamilySession(sessionFromResponse(body))
      setCreated(body)
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setBusy(false)
    }
  }

  if (created) return <NewInviteCode t={t} languageId={languageId} family={created} onDone={onCreated} />

  return (
    <section className="onboarding" {...pageProps(languageId)}>
      <h1>{t('createFamily')}</h1>
      <form className="stack-actions" onSubmit={submit}>
        <label className="field">
          <span>{t('familyName')}</span>
          <input value={familyName} onChange={(event) => setFamilyName(event.target.value)} required />
        </label>
        <label className="field">
          <span>{t('yourName')}</span>
          <input value={memberName} onChange={(event) => setMemberName(event.target.value)} required />
        </label>
        <button type="submit" className="big-button" disabled={busy || !familyName.trim() || !memberName.trim()}>
          {t('createFamily')}
        </button>
        <button type="button" className="big-button secondary" onClick={onBack}>
          {t('back')}
        </button>
      </form>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}

/** Sign this browser in as someone who already uses the book on another device. */
export function LinkDevice({ t, languageId, onLinked, onBack }) {
  const [linkCode, setLinkCode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const response = await apiFetch('/api/families/link', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ link_code: linkCode }),
      })
      if (!response.ok) throw new Error(await readFailure(response, t))
      const session = sessionFromResponse(await response.json())
      saveFamilySession(session)
      onLinked(session)
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="onboarding" {...pageProps(languageId)}>
      <h1>{t('linkPhone')}</h1>
      <p>{t('linkDeviceHelp')}</p>
      <form className="stack-actions" onSubmit={submit}>
        <label className="field">
          <span>{t('linkCode')}</span>
          <input
            value={linkCode}
            onChange={(event) => setLinkCode(event.target.value.toUpperCase())}
            autoCapitalize="characters"
            autoComplete="off"
            maxLength={20}
            required
          />
        </label>
        <button type="submit" className="big-button" disabled={busy || !linkCode.trim()}>
          {t('linkPhone')}
        </button>
        <button type="button" className="big-button secondary" onClick={onBack}>
          {t('back')}
        </button>
      </form>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}

export function JoinFamily({ t, languageId, onJoined, onBack }) {
  const [inviteCode, setInviteCode] = useState('')
  const [memberName, setMemberName] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [claimed, setClaimed] = useState(null)

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const response = await apiFetch('/api/families/join', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ invite_code: inviteCode, member_name: memberName, role: 'listener' }),
      })
      if (!response.ok) throw new Error(await readFailure(response, t))
      const body = await response.json()
      const session = sessionFromResponse(body)
      saveFamilySession(session)
      // Only the first person in an empty book gets a code back, because theirs was just replaced.
      if (body.invite_code) setClaimed(body)
      else onJoined(session)
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setBusy(false)
    }
  }

  if (claimed) return <NewInviteCode t={t} languageId={languageId} family={claimed} onDone={onJoined} />

  return (
    <section className="onboarding" {...pageProps(languageId)}>
      <h1>{t('joinFamily')}</h1>
      <p>{t('joinAsListener')}</p>
      <form className="stack-actions" onSubmit={submit}>
        <label className="field">
          <span>{t('inviteCode')}</span>
          <input
            value={inviteCode}
            onChange={(event) => setInviteCode(event.target.value.toUpperCase())}
            autoCapitalize="characters"
            required
          />
        </label>
        <label className="field">
          <span>{t('yourName')}</span>
          <input value={memberName} onChange={(event) => setMemberName(event.target.value)} required />
        </label>
        <button type="submit" className="big-button" disabled={busy || !inviteCode.trim() || !memberName.trim()}>
          {t('joinFamily')}
        </button>
        <button type="button" className="big-button secondary" onClick={onBack}>
          {t('back')}
        </button>
      </form>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}
