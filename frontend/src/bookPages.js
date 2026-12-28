/**
 * Book pagination: keep cleaned paragraphs, fill the ruled lines on each page,
 * and continue the next page from the following word.
 */

export const FALLBACK_LAYOUT = {
  first: 5,
  firstLast: 3,
  next: 7,
  last: 3,
  englishFirst: 7,
  englishFirstLast: 3,
  charsPerLine: 42,
  width: 0,
  font: '',
}

export function splitParagraphs(text) {
  return String(text || '')
    .replace(/\r\n/g, '\n')
    .split(/\n+/)
    .map((paragraph) => paragraph.replace(/\s+/g, ' ').trim())
    .filter(Boolean)
}

export function wrapParagraph(paragraph, fitsLine, charsPerLine = FALLBACK_LAYOUT.charsPerLine) {
  const words = String(paragraph || '')
    .trim()
    .split(/\s+/)
    .filter(Boolean)
  const lines = []
  let current = ''
  const fits = (text) => (fitsLine ? fitsLine(text) : text.length <= charsPerLine)

  words.forEach((word) => {
    const next = current ? `${current} ${word}` : word
    if (current && !fits(next)) {
      lines.push(current)
      current = word
    } else {
      current = next
    }
  })
  if (current) lines.push(current)
  return lines
}

export function createLineFitter(width, font) {
  if (!width || typeof document === 'undefined') return null
  const canvas = document.createElement('canvas')
  const context = canvas.getContext?.('2d')
  if (!context) return null
  if (font) context.font = font
  const limit = Math.max(24, width - 4)
  return (text) => context.measureText(text).width <= limit
}

function wrappedParagraphs(text, layout) {
  const fitsLine = createLineFitter(layout.width, layout.font)
  return splitParagraphs(text).map((paragraph) => wrapParagraph(paragraph, fitsLine, layout.charsPerLine))
}

function remainingLines(paragraphs, paraIndex, lineIndex) {
  let total = 0
  for (let index = paraIndex; index < paragraphs.length; index += 1) {
    total += index === paraIndex ? paragraphs[index].length - lineIndex : paragraphs[index].length
  }
  return total
}

function takePage(paragraphs, cursor, capacity) {
  const lines = []
  let { paraIndex, lineIndex } = cursor

  while (paraIndex < paragraphs.length && lines.length < capacity) {
    const paragraph = paragraphs[paraIndex]
    const room = capacity - lines.length
    const leftInParagraph = paragraph.length - lineIndex

    // A new paragraph starts on the next page when only one line is left
    // and that paragraph would otherwise be split after its first line.
    if (lineIndex === 0 && lines.length > 0 && room < 2 && leftInParagraph > room) {
      break
    }

    const take = Math.min(room, leftInParagraph)
    for (let offset = 0; offset < take; offset += 1) {
      lines.push({
        text: paragraph[lineIndex],
        startsParagraph: lineIndex === 0,
      })
      lineIndex += 1
    }
    if (lineIndex >= paragraph.length) {
      paraIndex += 1
      lineIndex = 0
    }
  }

  return { lines, cursor: { paraIndex, lineIndex } }
}

function pageText(lines) {
  return lines.map((line) => line.text).join(' ')
}

export function paginateText(text, layout, options = {}) {
  const caps = { ...FALLBACK_LAYOUT, ...layout }
  const paragraphs = wrappedParagraphs(text, caps)
  const pages = []
  let cursor = { paraIndex: 0, lineIndex: 0 }
  const firstCapacity = options.english ? caps.englishFirst : caps.first
  const firstLastCapacity = options.english ? caps.englishFirstLast : caps.firstLast
  const endsHere = options.endsHere !== false

  const pushPage = (lines) => {
    pages.push({ lines, text: pageText(lines) })
  }

  if (!paragraphs.length) {
    pushPage([])
    return pages
  }

  const total = remainingLines(paragraphs, 0, 0)
  if (endsHere && total <= firstLastCapacity) {
    pushPage(takePage(paragraphs, cursor, firstLastCapacity).lines)
    return pages
  }

  let taken = takePage(paragraphs, cursor, firstCapacity)
  pushPage(taken.lines)
  cursor = taken.cursor

  while (cursor.paraIndex < paragraphs.length) {
    const left = remainingLines(paragraphs, cursor.paraIndex, cursor.lineIndex)
    if (endsHere && left <= caps.last) {
      pushPage(takePage(paragraphs, cursor, caps.last).lines)
      break
    }

    const before = cursor
    taken = takePage(paragraphs, cursor, caps.next)
    if (!taken.lines.length) {
      // The orphan rule can refuse a one-line start. Place that line so the book cannot stall.
      taken = takePage(paragraphs, cursor, Math.max(1, caps.next))
      if (!taken.lines.length) {
        const paragraph = paragraphs[cursor.paraIndex] || ['']
        taken = {
          lines: [{ text: paragraph[cursor.lineIndex] || '', startsParagraph: cursor.lineIndex === 0 }],
          cursor: {
            paraIndex: cursor.lineIndex + 1 >= paragraph.length ? cursor.paraIndex + 1 : cursor.paraIndex,
            lineIndex: cursor.lineIndex + 1 >= paragraph.length ? 0 : cursor.lineIndex + 1,
          },
        }
      }
    }
    pushPage(taken.lines)
    cursor = taken.cursor
    if (cursor.paraIndex === before.paraIndex && cursor.lineIndex === before.lineIndex) break
  }

  // The final page also holds the page actions, so it has fewer ruled lines.
  // Keep the page before it as full as that page allows, and move only the ending.
  if (endsHere && pages.length) {
    let guard = 0
    while (guard < 40) {
      guard += 1
      const lastIndex = pages.length - 1
      const lastCapacity = lastIndex === 0 ? firstLastCapacity : caps.last
      const last = pages[lastIndex]
      if (last.lines.length <= lastCapacity) break

      const earlierCapacity = lastIndex === 0 ? firstCapacity : caps.next
      let keep = last.lines.length > earlierCapacity
        ? earlierCapacity
        : last.lines.length - Math.min(caps.last, last.lines.length - 1)
      keep = Math.min(Math.max(1, keep), last.lines.length - 1)
      // Prefer a fuller earlier page when the ending still fits on the last page.
      if (last.lines.length <= earlierCapacity) {
        keep = Math.min(earlierCapacity, last.lines.length - 1)
        if (last.lines.length - keep > caps.last) keep = last.lines.length - caps.last
      }

      const kept = last.lines.slice(0, keep)
      const moved = last.lines.slice(keep)
      pages[lastIndex] = { lines: kept, text: pageText(kept) }
      pages.push({ lines: moved, text: pageText(moved) })
    }
  }

  return pages
}

function countWords(text) {
  return String(text || '').split(/\s+/).filter(Boolean).length
}

// Backend offsets count Unicode code points.
export function highlightWords(transcript, highlight) {
  if (!transcript || !highlight?.text) return null
  const chars = Array.from(transcript)
  const { char_start: start, char_end: end } = highlight
  if (chars.slice(start, end).join('') !== highlight.text) return null
  const first = countWords(chars.slice(0, start).join(''))
  return { first, last: first + countWords(highlight.text) }
}

export function markHighlight(pages, range) {
  let word = 0
  return pages.map((page) => ({
    ...page,
    lines: page.lines.map((line) => {
      const words = line.text.split(' ')
      const from = Math.max(range.first - word, 0)
      const to = Math.min(range.last - word, words.length)
      word += words.length
      if (from >= to) return line
      return {
        ...line,
        highlight: {
          before: words.slice(0, from).join(' '),
          marked: words.slice(from, to).join(' '),
          after: words.slice(to).join(' '),
        },
      }
    }),
  }))
}

function readFont(element) {
  if (!element) return ''
  const style = getComputedStyle(element)
  return `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`
}

function lineCapacity(lined) {
  if (!lined) return 0
  const style = getComputedStyle(lined)
  const rule = parseFloat(style.getPropertyValue('--rule-size')) * parseFloat(getComputedStyle(document.documentElement).fontSize)
  const rulePx = Number.isFinite(rule) && rule > 0 ? rule : parseFloat(style.lineHeight) || 0
  const padding = parseFloat(style.paddingTop) + parseFloat(style.paddingBottom)
  const inner = lined.clientHeight - padding
  if (!rulePx || inner <= 0) return 0
  return Math.max(1, Math.floor(inner / rulePx))
}

function setShown(element, shown) {
  if (element) element.hidden = !shown
}

export function measureStoryLayout(probe, story, labels) {
  if (!probe || !story) return null
  const lined = probe.querySelector('.lined-writing')
  const sample = probe.querySelector('.story-line')
  if (!lined || lined.clientHeight < 8 || lined.clientWidth < 8) return null

  const title = probe.querySelector('[data-measure="title"]')
  const toldBy = probe.querySelector('[data-measure="told-by"]')
  const date = probe.querySelector('[data-measure="date"]')
  const kicker = probe.querySelector('[data-measure="kicker"]')
  const continued = probe.querySelector('[data-measure="continued"]')
  const keepReading = probe.querySelector('[data-measure="keep-reading"]')
  const showEnglish = probe.querySelector('[data-measure="show-english"]')
  const actions = probe.querySelector('[data-measure="actions"]')

  if (title) title.textContent = story.title || labels.toldBy
  if (toldBy) toldBy.textContent = labels.toldBy
  if (date) date.textContent = labels.date || ''
  if (kicker) kicker.textContent = labels.section
  if (continued) continued.textContent = labels.continued
  if (sample) sample.textContent = 'आ'

  const width = lined.clientWidth - parseFloat(getComputedStyle(lined).paddingLeft) - parseFloat(getComputedStyle(lined).paddingRight)
  const font = readFont(sample || lined)
  const charsPerLine = Math.max(12, Math.floor(width / 11))

  const read = (kind, last, english) => {
    const first = kind === 'first'
    setShown(kicker, first && !english)
    setShown(title, first && !english)
    setShown(continued, !first || english)
    if (continued && english) continued.textContent = first ? labels.english : labels.englishContinued
    if (continued && !english) continued.textContent = labels.continued
    setShown(keepReading, !last)
    setShown(showEnglish, Boolean(story.english_translation))
    setShown(actions, last)
    if (date) date.hidden = !(first && !english && labels.date)
    if (toldBy) toldBy.hidden = !(first && !english && story.title)
    if (title && first && !english) title.textContent = story.title || labels.toldBy
    return lineCapacity(lined)
  }

  const layout = {
    first: read('first', false, false),
    firstLast: read('first', true, false),
    next: read('next', false, false),
    last: read('next', true, false),
    englishFirst: read('first', false, true),
    englishFirstLast: read('first', true, true),
    charsPerLine,
    width,
    font,
  }

  if (!layout.first || !layout.next || !layout.last) return null
  return layout
}
