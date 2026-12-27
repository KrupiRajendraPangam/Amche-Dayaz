/**
 * Tests for filling book pages by ruled lines and continuing at a paragraph.
 */
import { describe, expect, it } from 'vitest'
import { paginateText, splitParagraphs, wrapParagraph } from './bookPages.js'

const layout = {
  first: 3,
  firstLast: 2,
  next: 4,
  last: 2,
  englishFirst: 4,
  englishFirstLast: 2,
  charsPerLine: 12,
  width: 0,
  font: '',
}

describe('book pages', () => {
  it('keeps short paragraphs and starts a new paragraph on the next line', () => {
    expect(splitParagraphs('पहिली ओळ.\n\nदुसरी ओळ.')).toEqual(['पहिली ओळ.', 'दुसरी ओळ.'])
    const pages = paginateText('One two.\n\nThree four five six seven.', layout)
    const lines = pages.flatMap((page) => page.lines.map((line) => line.text))
    expect(lines[0]).toBe('One two.')
    expect(pages.some((page) => page.lines.some((line) => line.startsParagraph && line.text.startsWith('Three')))).toBe(true)
  })

  it('fills a continuation page and carries the next words forward', () => {
    const text = 'one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen'
    const pages = paginateText(text, layout)
    expect(pages.length).toBeGreaterThan(1)
    expect(pages[0].lines.length).toBe(layout.first)
    const firstWords = pages[0].text.split(' ')
    expect(pages[1].text.startsWith(text.split(' ').slice(firstWords.length).join(' ').split(' ')[0])).toBe(true)
    expect(pages.map((page) => page.text).join(' ')).toBe(text)
  })

  it('starts a new paragraph on the next page when only one line is left', () => {
    const pages = paginateText('alpha beta gamma delta epsilon zeta eta theta.\n\nnew paragraph continues here and further', {
      ...layout,
      first: 3,
      firstLast: 2,
      next: 4,
      last: 3,
      charsPerLine: 18,
    })
    const first = pages[0].lines
    expect(first.at(-1).text.includes('new')).toBe(false)
    expect(pages[1].lines[0].startsParagraph).toBe(true)
    expect(pages[1].lines[0].text.startsWith('new')).toBe(true)
  })

  it('wraps a long word group onto the next ruled line', () => {
    expect(wrapParagraph('one two three four', null, 9)).toEqual(['one two', 'three', 'four'])
  })

  it('keeps the page before the ending as full as it can', () => {
    const text = 'one two three four five six seven eight nine ten eleven twelve'
    const pages = paginateText(text, layout)
    expect(pages.length).toBeGreaterThan(1)
    expect(pages.at(-1).lines.length).toBeLessThanOrEqual(layout.last)
    expect(pages[0].lines.length).toBe(layout.first)
    expect(pages.map((page) => page.text).join(' ')).toBe(text)
  })
})
