/**
 * Family members, roles, a new invite code, and leaving the family.
 */
import { useEffect, useState } from 'react'
import { apiFetch } from './family.js'

export default function FamilySettings({ t, session, onSession, onLeave, onClose }) {
  const [family, setFamily] = useState(null)
  const [familyName, setFamilyName] = useState(session.familyName || '')
  const [memberName, setMemberName] = useState(session.memberName || '')
  const [error, setError] = useState('')
  const [inviteCode, setInviteCode] = useState('')
  const [busy, setBusy] = useState(false)
  const editor = session.role === 'editor'

  async function load() {
    setError('')
    try {
      const response = await apiFetch('/api/family')
      if (!response.ok) throw new Error(t('tryAgain'))
      const body = await response.json()
      setFamily(body)
      setFamilyName(body.family.name)
      setMemberName(body.me.name)
      if (body.me && (body.me.role !== session.role || body.me.name !== session.memberName || body.family.name !== session.familyName)) {
        onSession({ ...session, role: body.me.role, memberName: body.me.name, familyName: body.family.name })
      }
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    }
  }

  useEffect(() => {
    load()
  }, [])

  async function saveNames(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      if (editor && familyName.trim() !== session.familyName) {
        const renamed = await apiFetch('/api/family', {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: familyName }),
        })
        if (!renamed.ok) {
          const data = await renamed.json().catch(() => ({}))
          throw new Error(data.detail || t('tryAgain'))
        }
      }
      if (memberName.trim() !== session.memberName) {
        const renamed = await apiFetch(`/api/family/members/${session.memberId}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: memberName }),
        })
        if (!renamed.ok) {
          const data = await renamed.json().catch(() => ({}))
          throw new Error(data.detail || t('tryAgain'))
        }
      }
      await load()
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setBusy(false)
    }
  }

  async function changeRole(member, role) {
    const response = await apiFetch(`/api/family/members/${member.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ role }),
    })
    if (!response.ok) {
      const data = await response.json().catch(() => ({}))
      setError(data.detail || t('tryAgain'))
      return
    }
    await load()
  }

  async function removeMember(member) {
    const response = await apiFetch(`/api/family/members/${member.id}`, { method: 'DELETE' })
    if (!response.ok) {
      const data = await response.json().catch(() => ({}))
      setError(data.detail || t('tryAgain'))
      return
    }
    await load()
  }

  async function makeCode() {
    const response = await apiFetch('/api/family/invite-code/rotate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({}),
    })
    if (!response.ok) {
      const data = await response.json().catch(() => ({}))
      setError(data.detail || t('tryAgain'))
      return
    }
    const body = await response.json()
    setInviteCode(body.invite_code)
  }

  async function leave() {
    setBusy(true)
    setError('')
    try {
      await onLeave()
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? t('cannotReach') : err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="family-settings card">
      <h2>{t('familySettings')}</h2>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <form className="stack-actions" onSubmit={saveNames}>
        <label className="field">
          <span>{t('familyName')}</span>
          <input
            value={familyName}
            onChange={(event) => setFamilyName(event.target.value)}
            disabled={!editor}
            required
          />
        </label>
        <label className="field">
          <span>{t('yourName')}</span>
          <input value={memberName} onChange={(event) => setMemberName(event.target.value)} required />
        </label>
        <button type="submit" className="big-button" disabled={busy || !familyName.trim() || !memberName.trim()}>
          {t('saveSettings')}
        </button>
      </form>
      <ul className="member-list">
        {(family?.members || []).map((member) => (
          <li key={member.id}>
            <span>
              {member.name} · {member.role === 'editor' ? t('editor') : t('listener')}
            </span>
            {editor && member.id !== session.memberId && (
              <span className="member-actions">
                {member.role === 'listener' && (
                  <button type="button" className="choice" onClick={() => changeRole(member, 'editor')}>
                    {t('makeEditor')}
                  </button>
                )}
                <button type="button" className="choice" onClick={() => removeMember(member)}>
                  {t('removeMember')}
                </button>
              </span>
            )}
          </li>
        ))}
      </ul>
      {editor && (
        <div className="stack-actions">
          <button type="button" className="big-button secondary" onClick={makeCode}>
            {t('makeNewCode')}
          </button>
          {inviteCode && <p className="invite-code">{inviteCode}</p>}
        </div>
      )}
      <div className="stack-actions">
        <button type="button" className="big-button" onClick={leave} disabled={busy}>
          {t('leaveFamily')}
        </button>
        <button type="button" className="big-button secondary" onClick={onClose}>
          {t('back')}
        </button>
      </div>
    </section>
  )
}
