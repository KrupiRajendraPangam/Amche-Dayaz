/**
 * Main UI for आमचें दायज (Our Heritage): upload a short audio clip and view its transcript.
 */
import { useState } from 'react'
import './App.css'

const MAX_SECONDS = 30

const LANGUAGES = [
  { code: 'kok-IN', label: 'कोंकणी (Konkani)' },
  { code: 'mr-IN', label: 'मराठी (Marathi)' },
  { code: 'hi-IN', label: 'हिंदी (Hindi)' },
]

function readDuration(file) {
  return new Promise((resolve) => {
    const audio = document.createElement('audio')
    const url = URL.createObjectURL(file)
    audio.preload = 'metadata'
    audio.onloadedmetadata = () => {
      URL.revokeObjectURL(url)
      resolve(Number.isFinite(audio.duration) ? audio.duration : null)
    }
    audio.onerror = () => {
      URL.revokeObjectURL(url)
      resolve(null)
    }
    audio.src = url
  })
}

function App() {
  const [file, setFile] = useState(null)
  const [language, setLanguage] = useState('kok-IN')
  const [status, setStatus] = useState('idle')
  const [error, setError] = useState('')
  const [longSeconds, setLongSeconds] = useState(null)
  const [result, setResult] = useState(null)

  async function handleFileChange(event) {
    const chosen = event.target.files?.[0] ?? null
    setResult(null)
    setError('')
    setLongSeconds(null)
    setFile(chosen)
    if (!chosen) return

    const seconds = await readDuration(chosen)
    if (seconds !== null && seconds > MAX_SECONDS) {
      setLongSeconds(Math.round(seconds))
    }
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (!file || longSeconds !== null) return

    setStatus('loading')
    setError('')
    setResult(null)

    const body = new FormData()
    body.append('file', file)
    body.append('language_code', language)

    try {
      const response = await fetch('/api/recordings/transcribe-preview', { method: 'POST', body })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) {
        throw new Error(data.detail || data.error || 'Something went wrong. Please try again.')
      }
      setResult(data)
    } catch (err) {
      setError(err.message === 'Failed to fetch' ? 'Cannot reach the server. Is the backend running?' : err.message)
    } finally {
      setStatus('idle')
    }
  }

  const loading = status === 'loading'

  return (
    <main className="app">
      <header className="app-header">
        <h1>आमचें दायज</h1>
        <p className="subtitle">Our Heritage</p>
      </header>

      <form className="card" onSubmit={handleSubmit}>
        <h2>Try a short clip</h2>
        <p className="hint">Clips must be {MAX_SECONDS} seconds or shorter for now. Longer stories are coming soon.</p>

        <label className="field">
          <span>Language spoken</span>
          <select value={language} onChange={(e) => setLanguage(e.target.value)} disabled={loading}>
            {LANGUAGES.map((lang) => (
              <option key={lang.code} value={lang.code}>
                {lang.label}
              </option>
            ))}
          </select>
        </label>

        <label className="field">
          <span>Audio file</span>
          <input type="file" accept="audio/*,.m4a,.webm,.opus,.amr" onChange={handleFileChange} disabled={loading} />
        </label>

        {longSeconds !== null && (
          <p className="error" role="alert">
            This clip is {longSeconds} seconds long. For now, please choose a clip of {MAX_SECONDS} seconds or less.
          </p>
        )}

        <button type="submit" className="big-button" disabled={!file || loading || longSeconds !== null}>
          {loading ? 'Listening…' : 'Show transcript'}
        </button>

        {loading && (
          <p className="status" role="status">
            Sending the clip to Sarvam. This usually takes a few seconds.
          </p>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </form>

      {result && (
        <section className="card result" aria-live="polite">
          <h2>Transcript</h2>
          <p className="transcript" lang={result.language_code?.split('-')[0] || undefined}>
            {result.transcript || '(No speech was detected.)'}
          </p>
          <p className="meta">
            {result.language_code} · {result.duration_seconds} seconds
          </p>
        </section>
      )}
    </main>
  )
}

export default App
