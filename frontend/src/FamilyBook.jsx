/**
 * Family Book: a cover, a choice of Rituals, Culture, Recipes, or Stories,
 * then page-turning transcripts. Long tellings continue on the next page.
 */
import { useEffect, useMemo, useRef, useState } from 'react'

const SECTIONS = [
  { id: 'ritual', label: 'Rituals' },
  { id: 'culture', label: 'Culture' },
  { id: 'recipe', label: 'Recipes' },
  { id: 'story', label: 'Stories' },
]

function sectionLabel(id) {
  return SECTIONS.find((item) => item.id === id)?.label || id
}

function formatDate(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

function splitText(text, limit) {
  const words = (text || '').trim().split(/\s+/).filter(Boolean)
  const chunks = []
  let current = ''
  words.forEach((word) => {
    const next = current ? `${current} ${word}` : word
    if (current && next.length > limit) {
      chunks.push(current)
      current = word
    } else {
      current = next
    }
  })
  if (current) chunks.push(current)
  return chunks.length ? chunks : ['']
}

function pageLimits(wide) {
  return wide ? { first: 230, next: 390, last: 170 } : { first: 88, next: 150, last: 64 }
}

function pagesForStory(story, wide, showEnglish) {
  const transcript = story.transcript || ''
  const body =
    showEnglish && story.english_translation ? `${transcript} English: ${story.english_translation}` : transcript
  const limits = pageLimits(wide)
  const pages = []
  let remaining = body.trim()
  let first = true
  while (remaining || pages.length === 0) {
    const chunks = splitText(remaining, first ? limits.first : limits.next)
    pages.push({ type: 'story', story, part: pages.length, parts: 1, text: chunks[0] || '' })
    remaining = chunks.slice(1).join(' ')
    first = false
    if (!remaining) break
  }

  const last = pages[pages.length - 1]
  if (last.text.length > limits.last) {
    const pieces = splitText(last.text, limits.last)
    last.text = pieces[0]
    pieces.slice(1).forEach((chunk) => {
      pages.push({ type: 'story', story, part: pages.length, parts: 1, text: chunk })
    })
  }

  pages.forEach((page, index) => {
    page.part = index
    page.parts = pages.length
  })
  return pages
}

function isWideScreen() {
  return Boolean(window.matchMedia?.('(min-width: 900px)').matches)
}

function prefersReducedMotion() {
  return Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)
}

function buildPages(recordings, section, wide, showEnglish) {
  if (!recordings.length) return [{ type: 'cover' }, { type: 'empty' }]
  if (!section) return [{ type: 'cover' }, { type: 'choose' }]
  const sectionStories = recordings.filter((item) => item.category === section)
  if (!sectionStories.length) return [{ type: 'section-empty', category: section }]
  const pages = []
  sectionStories.forEach((story) => {
    pagesForStory(story, wide, showEnglish).forEach((page) => pages.push(page))
  })
  pages.push({ type: 'section-end', category: section })
  return pages
}

function maxPage(count, wide) {
  if (!wide) return Math.max(0, count - 1)
  return count % 2 === 0 ? Math.max(0, count - 2) : Math.max(0, count - 1)
}

export default function FamilyBook({
  recordings,
  listError,
  error,
  busy,
  onRecord,
  onRetry,
  onReprocess,
  onSaveTranscript,
}) {
  const [wide, setWide] = useState(isWideScreen)
  const [section, setSection] = useState('')
  const [page, setPage] = useState(0)
  const [showEnglish, setShowEnglish] = useState(false)
  const [flip, setFlip] = useState(null)
  const [flipTo, setFlipTo] = useState(null)
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const flipToken = useRef(0)
  const touchX = useRef(null)

  const pages = useMemo(
    () => buildPages(recordings, section, wide, showEnglish),
    [recordings, section, wide, showEnglish],
  )
  const count = pages.length
  const safePage = Math.min(page, Math.max(0, count - 1))
  const shown = flip && !wide ? flipTo : safePage
  const step = wide ? 2 : 1
  const atStart = Boolean(flip) || (!section && safePage === 0)
  const atEnd = Boolean(flip) || safePage >= maxPage(count, wide)

  useEffect(() => {
    const media = window.matchMedia?.('(min-width: 900px)')
    if (!media) return undefined
    const update = () => setWide(media.matches)
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [])

  useEffect(() => {
    if (wide) setPage((current) => current - (current % 2))
  }, [wide])

  useEffect(() => {
    function onKey(event) {
      if (event.key === 'ArrowRight') turn('next')
      if (event.key === 'ArrowLeft') turn('prev')
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  function finishTurn(token, nextPage) {
    if (token !== flipToken.current) return
    setPage(nextPage)
    setFlip(null)
    setFlipTo(null)
  }

  function turn(direction) {
    if (flip) return
    if (direction === 'prev' && section && safePage === 0) {
      setSection('')
      setShowEnglish(false)
      setEditing(false)
      setPage(wide ? 0 : 1)
      return
    }
    const nextPage =
      direction === 'next' ? Math.min(maxPage(count, wide), safePage + step) : Math.max(0, safePage - step)
    if (nextPage === safePage) return
    const currentId = pages[safePage]?.story?.id
    const nextIds = [pages[nextPage]?.story?.id]
    if (wide) nextIds.push(pages[nextPage + 1]?.story?.id)
    if (!nextIds.includes(currentId)) setShowEnglish(false)
    setEditing(false)
    const reduce = prefersReducedMotion()
    if (reduce) {
      setPage(nextPage)
      return
    }
    const token = flipToken.current + 1
    flipToken.current = token
    setFlip(direction)
    setFlipTo(nextPage)
    window.setTimeout(() => finishTurn(token, nextPage), 650)
  }

  function choose(nextSection) {
    setSection(nextSection)
    setPage(0)
    setShowEnglish(false)
    setEditing(false)
  }

  function chooseAgain() {
    setSection('')
    setShowEnglish(false)
    setEditing(false)
    setPage(wide ? 0 : 1)
  }

  function renderPage(item, pageNumber) {
    if (!item) {
      return (
        <article className="book-page">
          <div className="page-body">
            <h2>End of the book</h2>
            <p>Turn back to read another page.</p>
          </div>
          <p className="page-foot">Page {pageNumber} of {count}</p>
        </article>
      )
    }

    if (item.type === 'cover') {
      return (
        <article className="book-page cover-page">
          <div className="page-body">
            <img src="/logo-512.png" alt="" />
            <h2>आमचें दायज</h2>
            <p>Keep what is fading, for the next generation</p>
            <p>Turn the page, then choose what you want to read.</p>
            <p className="muted">Rituals, Culture, Recipes, Stories</p>
          </div>
          <p className="page-foot">Page {pageNumber} of {count}</p>
        </article>
      )
    }

    if (item.type === 'choose') {
      return (
        <article className="book-page">
          <div className="page-body">
            <h2>What do you want to read?</h2>
            <p>Choose one part of the family book.</p>
            <div className="category-list">
              {SECTIONS.map((entry) => (
                <button key={entry.id} type="button" className="choice" onClick={() => choose(entry.id)}>
                  {entry.label}
                </button>
              ))}
            </div>
          </div>
          <p className="page-foot">Page {pageNumber} of {count}</p>
        </article>
      )
    }

    if (item.type === 'empty') {
      return (
        <article className="book-page">
          <div className="page-body">
            <h2>No pages yet</h2>
            <p>Record a story, ritual, recipe, or family custom. It will become the first page.</p>
            <button type="button" className="big-button" onClick={onRecord}>
              Record the first page
            </button>
          </div>
          <p className="page-foot">Page {pageNumber} of {count}</p>
        </article>
      )
    }

    if (item.type === 'section-empty') {
      return (
        <article className="book-page">
          <div className="page-body">
            <h2>{sectionLabel(item.category)}</h2>
            <p>Nothing has been recorded here yet.</p>
            <button type="button" className="big-button" onClick={onRecord}>
              Record a new page
            </button>
            <button type="button" className="big-button secondary" onClick={chooseAgain}>
              Choose another part
            </button>
          </div>
          <p className="page-foot">{sectionLabel(item.category)}</p>
        </article>
      )
    }

    if (item.type === 'section-end') {
      return (
        <article className="book-page">
          <div className="page-body">
            <h2>End of {sectionLabel(item.category)}</h2>
            <p>Turn back to read again, or choose another part of the book.</p>
            <button type="button" className="big-button" onClick={chooseAgain}>
              Choose another part
            </button>
          </div>
          <p className="page-foot">Page {pageNumber} of {count}</p>
        </article>
      )
    }

    const story = item.story
    const lastPart = item.part === item.parts - 1
    const lang = story.language_code?.split('-')[0] || 'kok'

    return (
      <article className={`book-page${pageNumber % 2 === 0 ? ' right-page' : ''}`}>
        <div className="page-body">
          {item.part > 0 ? (
            <p className="continued">{sectionLabel(story.category)} · continued</p>
          ) : (
            <>
              <p className="kicker">{sectionLabel(story.category)}</p>
              <h2>Told by {story.teller_name}</h2>
              {story.created_at && <p className="muted">{formatDate(story.created_at)}</p>}
            </>
          )}

          <audio controls src={story.audio_url} preload="metadata">
            Your browser cannot play this recording.
          </audio>

          {story.transcript_status === 'pending' && (
            <p className="status" role="status">
              The words are still being written from this recording.
            </p>
          )}

          {story.transcript_status === 'failed' && (
            <div>
              <p className="error" role="alert">
                The audio is saved, but the words are not ready yet.
              </p>
              <button type="button" className="big-button" onClick={() => onRetry(story)} disabled={busy}>
                Retry transcript
              </button>
            </div>
          )}

          {editing && lastPart ? (
            <div>
              <label className="field">
                <span>Transcript</span>
                <textarea rows="5" value={draft} onChange={(event) => setDraft(event.target.value)} />
              </label>
              <button
                type="button"
                className="big-button"
                disabled={busy}
                onClick={async () => {
                  await onSaveTranscript(story, draft)
                  setEditing(false)
                }}
              >
                Save transcript
              </button>
            </div>
          ) : (
            item.text && (
              <p className="transcript" lang={showEnglish && lastPart ? undefined : lang}>
                {item.text}
              </p>
            )
          )}

          {!lastPart && item.text && <p className="muted">Turn the page to keep reading.</p>}

          {lastPart && story.transcript && !editing && (
            <div className="stack-actions">
              {story.english_translation && (
                <button
                  type="button"
                  className="big-button secondary"
                  onClick={() => {
                    const nextEnglish = !showEnglish
                    const nextPages = buildPages(recordings, section, wide, nextEnglish)
                    const start = nextPages.findIndex((item) => item.story?.id === story.id && item.part === 0)
                    setShowEnglish(nextEnglish)
                    setPage(start < 0 ? 0 : wide ? start - (start % 2) : start)
                  }}
                >
                  {showEnglish ? 'Hide English' : 'Show English'}
                </button>
              )}
              <button
                type="button"
                className="choice"
                onClick={() => {
                  setEditing(true)
                  setDraft(story.transcript)
                }}
              >
                Change this page
              </button>
              <button type="button" className="choice" onClick={() => onReprocess(story)} disabled={busy}>
                Reprocess audio
              </button>
            </div>
          )}
        </div>
        <p className="page-foot">Page {pageNumber} of {count}</p>
      </article>
    )
  }

  const left = pages[shown]
  const right = wide ? pages[shown + 1] : null
  const leafPage = flip === 'next' ? pages[wide ? safePage + 1 : safePage] : pages[safePage]
  const leafNumber = flip === 'next' && wide ? safePage + 2 : safePage + 1

  let spreadLeft = left
  let spreadRight = right
  if (flip && wide && flip === 'next') {
    spreadLeft = pages[safePage]
    spreadRight = pages[flipTo + 1]
  } else if (flip && wide && flip === 'prev') {
    spreadLeft = pages[flipTo]
    spreadRight = pages[safePage + 1]
  }

  return (
    <section className="book-shell">
      <p className="book-help">
        {section
          ? `Reading ${sectionLabel(section)}. Turn the page to keep reading.`
          : 'Open the book, then choose Rituals, Culture, Recipes, or Stories.'}
      </p>
      {listError && (
        <p className="error" role="alert">
          {listError}
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div
        className="real-book"
        onTouchStart={(event) => {
          touchX.current = event.changedTouches[0].clientX
        }}
        onTouchEnd={(event) => {
          if (touchX.current == null) return
          const delta = event.changedTouches[0].clientX - touchX.current
          touchX.current = null
          if (delta < -40) turn('next')
          if (delta > 40) turn('prev')
        }}
      >
        <div className="page-stack" aria-hidden="true" />
        <div className={`book-spread ${wide ? 'wide' : ''}`}>
          {renderPage(spreadLeft, (flip && wide && flip === 'prev' ? flipTo : shown) + 1)}
          {wide && renderPage(spreadRight, Math.min((flip && wide && flip === 'prev' ? flipTo : shown) + 2, count))}
        </div>
        {flip && <div className={`flip-leaf ${flip}`}>{renderPage(leafPage, leafNumber)}</div>}
        <button type="button" className="page-corner prev" onClick={() => turn('prev')} disabled={atStart} aria-label="Turn back">
          <span>Back</span>
        </button>
        <button type="button" className="page-corner next" onClick={() => turn('next')} disabled={atEnd} aria-label="Turn the page">
          <span>Turn</span>
        </button>
      </div>
      <div className="page-turn-row">
        <button type="button" className="page-btn" onClick={() => turn('prev')} disabled={atStart}>
          Turn back
        </button>
        <button type="button" className="page-btn" onClick={() => turn('next')} disabled={atEnd}>
          Turn the page
        </button>
      </div>
    </section>
  )
}
