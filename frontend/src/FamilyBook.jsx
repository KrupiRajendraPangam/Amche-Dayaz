/**
 * Family Book: a cover, a choice of Rituals, Culture, Recipes, or Stories,
 * then page-turning transcripts. Long tellings continue on the next page.
 */
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { FALLBACK_LAYOUT, highlightWords, markHighlight, measureStoryLayout, paginateText } from './bookPages.js'
import RecordingAudio from './RecordingAudio.jsx'

const SECTIONS = [
  { id: 'ritual', key: 'rituals' },
  { id: 'culture', key: 'cultures' },
  { id: 'recipe', key: 'recipes' },
  { id: 'story', key: 'stories' },
]

function sectionLabel(id, t) {
  return t(SECTIONS.find((item) => item.id === id)?.key || id)
}

function formatDate(value, languageId) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  try {
    return date.toLocaleDateString(languageId === 'od' ? 'or' : languageId, {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
    })
  } catch {
    return date.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
  }
}

let pageTurnContext = null

function playPageTurnSound() {
  if (prefersReducedMotion()) return
  const AudioCtx = window.AudioContext || window.webkitAudioContext
  if (!AudioCtx) return
  try {
    if (!pageTurnContext) pageTurnContext = new AudioCtx()
    const ctx = pageTurnContext
    if (ctx.state === 'suspended') ctx.resume()

    const duration = 0.32
    const sampleCount = Math.floor(ctx.sampleRate * duration)
    const buffer = ctx.createBuffer(1, sampleCount, ctx.sampleRate)
    const data = buffer.getChannelData(0)
    for (let i = 0; i < sampleCount; i += 1) {
      const t = i / sampleCount
      const flick = t < 0.12 ? 1 - t / 0.12 : 0
      const rustle = Math.sin(Math.PI * t) ** 1.35
      data[i] = (Math.random() * 2 - 1) * (flick * 0.55 + rustle * 0.7)
    }

    const source = ctx.createBufferSource()
    source.buffer = buffer
    const band = ctx.createBiquadFilter()
    band.type = 'bandpass'
    band.frequency.value = 1650 + Math.random() * 500
    band.Q.value = 0.65
    const high = ctx.createBiquadFilter()
    high.type = 'highpass'
    high.frequency.value = 650
    const gain = ctx.createGain()
    const now = ctx.currentTime
    gain.gain.setValueAtTime(0.0001, now)
    gain.gain.exponentialRampToValueAtTime(0.16, now + 0.018)
    gain.gain.exponentialRampToValueAtTime(0.0001, now + duration)
    source.connect(band)
    band.connect(high)
    high.connect(gain)
    gain.connect(ctx.destination)
    source.start()
  } catch {
    // Page turning still works if the browser cannot play a sound.
  }
}

function pagesForStory(story, showEnglish, layout, highlight) {
  const caps = layout || FALLBACK_LAYOUT
  const withEnglish = Boolean(showEnglish && story.english_translation)
  let spoken = paginateText(story.transcript || '', caps, { endsHere: !withEnglish })
  const range = highlight?.recordingId === story.id ? highlightWords(story.transcript, highlight) : null
  if (range) spoken = markHighlight(spoken, range)
  const pages = spoken.map((page) => ({
    type: 'story',
    story,
    text: page.text,
    lines: page.lines,
  }))
  if (withEnglish) {
    paginateText(story.english_translation, caps, { english: true, endsHere: true }).forEach((page) => {
      pages.push({
        type: 'story',
        story,
        text: page.text,
        lines: page.lines,
        english: true,
      })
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

function buildPages(recordings, section, showEnglish, layouts, highlight) {
  if (!recordings.length) return [{ type: 'cover' }, { type: 'empty' }]
  if (!section) return [{ type: 'cover' }, { type: 'choose' }]
  const sectionStories = recordings.filter((item) => item.category === section)
  if (!sectionStories.length) return [{ type: 'section-empty', category: section }]
  const pages = []
  sectionStories.forEach((story) => {
    pagesForStory(story, showEnglish, layouts?.[story.id], highlight).forEach((page) => pages.push(page))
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
  onDelete,
  t = (key, vars) => key,
  languageId = 'en',
  focusRecordingId = '',
  onFocused,
  focusHighlight = null,
  canEdit = true,
}) {
  const [highlight, setHighlight] = useState(focusHighlight)
  const [wide, setWide] = useState(isWideScreen)
  const [section, setSection] = useState('')
  const [page, setPage] = useState(0)
  const [showEnglish, setShowEnglish] = useState(false)
  const [flip, setFlip] = useState(null)
  const [flipTo, setFlipTo] = useState(null)
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [layouts, setLayouts] = useState({})
  const flipToken = useRef(0)
  const touchX = useRef(null)
  const spreadRef = useRef(null)
  const measureRef = useRef(null)
  const layoutKey = useRef('')

  const pages = useMemo(
    () => buildPages(recordings, section, showEnglish, layouts, highlight),
    [recordings, section, showEnglish, layouts, highlight],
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
    if (!focusRecordingId) return
    const story = recordings.find((item) => item.id === focusRecordingId)
    if (!story) return
    setSection(story.category)
    setShowEnglish(false)
    setEditing(false)
    setConfirmDelete(false)
    setHighlight(focusHighlight)
  }, [focusRecordingId, focusHighlight, recordings])

  useEffect(() => {
    if (!focusRecordingId || !section) return
    const marked = pages.findIndex(
      (item) => item.story?.id === focusRecordingId && item.lines?.some((line) => line.highlight),
    )
    const index =
      marked >= 0
        ? marked
        : pages.findIndex((item) => item.story?.id === focusRecordingId && item.part === 0 && !item.english)
    if (index < 0) return
    setPage(wide ? index - (index % 2) : index)
  }, [focusRecordingId, section, pages, wide])

  useLayoutEffect(() => {
    const spread = spreadRef.current
    const probe = measureRef.current
    if (!spread || !probe || !section) return undefined

    const measure = () => {
      const pageWidth = wide ? spread.clientWidth / 2 : spread.clientWidth
      const pageHeight = spread.clientHeight
      if (pageWidth < 40 || pageHeight < 40) return
      probe.style.width = `${pageWidth}px`
      probe.style.height = `${pageHeight}px`

      const next = {}
      recordings
        .filter((story) => story.category === section)
        .forEach((story) => {
          const layout = measureStoryLayout(probe, story, {
            section: sectionLabel(story.category, t),
            continued: t('continued', { section: sectionLabel(story.category, t) }),
            english: t('english'),
            englishContinued: t('englishContinued'),
            toldBy: t('toldBy', { name: story.teller_name }),
            date: story.created_at ? formatDate(story.created_at, languageId) : '',
          })
          if (layout) next[story.id] = layout
        })

      const key = JSON.stringify(next)
      if (key !== layoutKey.current) {
        layoutKey.current = key
        setLayouts(next)
      }
    }

    let cancelled = false
    const run = () => {
      if (!cancelled) measure()
    }
    run()
    const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(run) : null
    observer?.observe(spread)
    window.addEventListener('resize', run)
    document.fonts?.ready?.then(run)
    return () => {
      cancelled = true
      observer?.disconnect()
      window.removeEventListener('resize', run)
    }
  }, [recordings, section, wide, languageId])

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
    onFocused?.()
    if (direction === 'prev' && section && safePage === 0) {
      playPageTurnSound()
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
    playPageTurnSound()
    const reduce = prefersReducedMotion()
    if (reduce) {
      setPage(nextPage)
      return
    }
    const token = flipToken.current + 1
    flipToken.current = token
    setFlip(direction)
    setFlipTo(nextPage)
    window.setTimeout(() => finishTurn(token, nextPage), 720)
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
        <article className="book-page paper-page">
          <div className="page-body">
            <h2>{t('endBook')}</h2>
            <p>{t('turnBackRead')}</p>
          </div>
          <p className="page-foot">{t('pageOf', { page: pageNumber, count })}</p>
        </article>
      )
    }

    if (item.type === 'cover') {
      return (
        <article className="book-page paper-page cover-page">
          <div className="page-body">
            <img src="/logo-512.png" alt="" />
            <h2>आमचें दायज</h2>
            <p>{t('tagline')}</p>
            <p>{t('turnThenChoose')}</p>
            <p className="muted">{t('sectionList')}</p>
          </div>
          <p className="page-foot">{t('pageOf', { page: pageNumber, count })}</p>
        </article>
      )
    }

    if (item.type === 'choose') {
      return (
        <article className="book-page paper-page">
          <div className="page-body">
            <h2>{t('whatRead')}</h2>
            <p>{t('choosePart')}</p>
            <div className="category-list">
              {SECTIONS.map((entry) => (
                <button key={entry.id} type="button" className="choice" onClick={() => choose(entry.id)}>
                  {t(entry.key)}
                </button>
              ))}
            </div>
          </div>
          <p className="page-foot">{t('pageOf', { page: pageNumber, count })}</p>
        </article>
      )
    }

    if (item.type === 'empty') {
      return (
        <article className="book-page paper-page">
          <div className="page-body">
            <h2>{t('noPagesBook')}</h2>
            <p>{t('firstPageHelp')}</p>
            <button type="button" className="big-button" onClick={onRecord}>
              {t('recordFirst')}
            </button>
          </div>
          <p className="page-foot">{t('pageOf', { page: pageNumber, count })}</p>
        </article>
      )
    }

    if (item.type === 'section-empty') {
      return (
        <article className="book-page paper-page">
          <div className="page-body">
            <h2>{sectionLabel(item.category, t)}</h2>
            <p>{t('nothingHere')}</p>
            <button type="button" className="big-button" onClick={onRecord}>
              {t('recordNew')}
            </button>
            <button type="button" className="big-button secondary" onClick={chooseAgain}>
              {t('chooseAnother')}
            </button>
          </div>
          <p className="page-foot">{sectionLabel(item.category, t)}</p>
        </article>
      )
    }

    if (item.type === 'section-end') {
      return (
        <article className="book-page paper-page">
          <div className="page-body">
            <h2>{t('endSection', { section: sectionLabel(item.category, t) })}</h2>
            <p>{t('endSectionHelp')}</p>
            <button type="button" className="big-button" onClick={chooseAgain}>
              {t('chooseAnother')}
            </button>
          </div>
          <p className="page-foot">{t('pageOf', { page: pageNumber, count })}</p>
        </article>
      )
    }

    const story = item.story
    const lastPart = item.part === item.parts - 1
    const lang = item.english ? 'en' : story.language_code?.split('-')[0] || 'kok'
    const firstEnglish = item.english && !pages.find((page) => page.story?.id === story.id && page.english && page.part < item.part)

    return (
      <article className={`book-page paper-page story-page${pageNumber % 2 === 0 ? ' right-page' : ''}`}>
        <div className="page-body">
          {item.english ? (
            <p className={firstEnglish ? 'kicker' : 'continued'}>{firstEnglish ? t('english') : t('englishContinued')}</p>
          ) : item.part > 0 ? (
            <p className="continued">{t('continued', { section: sectionLabel(story.category, t) })}</p>
          ) : (
            <>
              <p className="kicker">{sectionLabel(story.category, t)}</p>
              {story.title ? (
                <>
                  <h2>{story.title}</h2>
                  <p className="muted">{t('toldBy', { name: story.teller_name })}</p>
                </>
              ) : (
                <h2>{t('toldBy', { name: story.teller_name })}</h2>
              )}
              {story.created_at && <p className="muted">{formatDate(story.created_at, languageId)}</p>}
            </>
          )}

          <RecordingAudio src={story.audio_url} t={t} />

          {story.transcript_status === 'pending' && (
            <p className="status" role="status">
              {t('writingWords')}
            </p>
          )}

          {story.transcript_status === 'failed' && (
            <div>
              <p className="error" role="alert">
                {t('wordsNotReady')}
              </p>
              {canEdit && (
                <button type="button" className="big-button" onClick={() => onRetry(story)} disabled={busy}>
                  {t('retryTranscript')}
                </button>
              )}
            </div>
          )}

          {editing && lastPart ? (
            <div>
              <label className="field">
                <span>{t('transcript')}</span>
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
                {t('saveTranscript')}
              </button>
            </div>
          ) : (
            item.text && (
              <div className="lined-writing">
                {(item.lines?.length ? item.lines : [{ text: item.text, startsParagraph: true }]).map((line, index) => (
                  <p
                    key={`${item.story.id}-${item.part}-${index}`}
                    className={`story-line${line.startsParagraph ? ' para-start' : ''}`}
                    lang={lang}
                  >
                    {line.highlight ? (
                      <>
                        {line.highlight.before && `${line.highlight.before} `}
                        <mark className="story-highlight">{line.highlight.marked}</mark>
                        {line.highlight.after && ` ${line.highlight.after}`}
                      </>
                    ) : (
                      line.text
                    )}
                  </p>
                ))}
              </div>
            )
          )}

          {!lastPart && item.text && <p className="muted">{t('keepReading')}</p>}

          {story.english_translation && !editing && (
            <button
              type="button"
              className="big-button secondary"
              onClick={() => {
                onFocused?.()
                const nextEnglish = !showEnglish
                const nextPages = buildPages(recordings, section, nextEnglish, layouts)
                setShowEnglish(nextEnglish)
                const target = nextEnglish
                  ? nextPages.findIndex((page) => page.story?.id === story.id && page.english)
                  : nextPages.findIndex((page) => page.story?.id === story.id && page.part === 0)
                setPage(target < 0 ? 0 : wide ? target - (target % 2) : target)
              }}
            >
              {showEnglish ? t('hideEnglish') : t('showEnglish')}
            </button>
          )}

          {canEdit && lastPart && story.transcript && !editing && (
            <div className="stack-actions">
              <button
                type="button"
                className="choice"
                onClick={() => {
                  setEditing(true)
                  setDraft(story.transcript)
                }}
              >
                {t('changePage')}
              </button>
              <button type="button" className="choice" onClick={() => onReprocess(story)} disabled={busy}>
                {t('reprocess')}
              </button>
              {!confirmDelete ? (
                <button type="button" className="choice" onClick={() => setConfirmDelete(true)}>
                  {t('removePage')}
                </button>
              ) : (
                <div className="stack-actions">
                  <p>{t('removeConfirm')}</p>
                  <button
                    type="button"
                    className="big-button"
                    disabled={busy}
                    onClick={async () => {
                      await onDelete(story)
                      setConfirmDelete(false)
                    }}
                  >
                    {t('remove')}
                  </button>
                  <button type="button" className="big-button secondary" onClick={() => setConfirmDelete(false)}>
                    {t('keepPage')}
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
        <p className="page-foot">{t('pageOf', { page: pageNumber, count })}</p>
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
        {section ? t('readingSection', { section: sectionLabel(section, t) }) : t('openThenChoose')}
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
        <div className="page-stack left" aria-hidden="true" />
        <div className="page-stack" aria-hidden="true" />
        <div className={`book-spread ${wide ? 'wide' : ''}`} ref={spreadRef}>
          {renderPage(spreadLeft, (flip && wide && flip === 'prev' ? flipTo : shown) + 1)}
          {wide && renderPage(spreadRight, Math.min((flip && wide && flip === 'prev' ? flipTo : shown) + 2, count))}
        </div>
        <div className="book-measure" ref={measureRef} aria-hidden="true">
          <article className="book-page paper-page story-page">
            <div className="page-body">
              <p className="kicker" data-measure="kicker">Stories</p>
              <p className="continued" data-measure="continued">Stories · continued</p>
              <h2 data-measure="title">Heading</h2>
              <p className="muted" data-measure="told-by">Told by</p>
              <p className="muted" data-measure="date">Date</p>
              <div className="measure-audio" />
              <div className="lined-writing">
                <p className="story-line">आ</p>
              </div>
              <p className="muted" data-measure="keep-reading">Turn the page to keep reading.</p>
              <button type="button" className="big-button secondary" data-measure="show-english" tabIndex={-1}>
                Show English
              </button>
              <div className="stack-actions" data-measure="actions">
                <button type="button" className="choice" tabIndex={-1}>Change this page</button>
                <button type="button" className="choice" tabIndex={-1}>Reprocess audio</button>
                <button type="button" className="choice" tabIndex={-1}>Remove this page</button>
              </div>
            </div>
            <p className="page-foot">Page 1 of 1</p>
          </article>
        </div>
        {flip && (
          <div className={`flip-leaf ${flip}`}>
            {renderPage(leafPage, leafNumber)}
            <div className="flip-shade" aria-hidden="true" />
          </div>
        )}
        <button type="button" className="page-corner prev" onClick={() => turn('prev')} disabled={atStart} aria-label={t('turnBack')}>
          <span>{t('back')}</span>
        </button>
        <button type="button" className="page-corner next" onClick={() => turn('next')} disabled={atEnd} aria-label={t('turnPage')}>
          <span>{t('turn')}</span>
        </button>
      </div>
      <div className="page-turn-row">
        <button type="button" className="page-btn" onClick={() => turn('prev')} disabled={atStart}>
          {t('turnBack')}
        </button>
        <button type="button" className="page-btn" onClick={() => turn('next')} disabled={atEnd}>
          {t('turnPage')}
        </button>
      </div>
    </section>
  )
}
