/**
 * Tests for how the Ask chat shows a matched passage.
 */
import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import AskChat from './AskChat.jsx'
import { translate } from './i18n.js'

const recording = {
  id: 'rec-1',
  teller_name: 'Aai',
  language_code: 'kok-IN',
  category: 'recipe',
  title: 'Tilgul',
  transcript: 'The whole saved story.',
  english_translation: 'English version',
  audio_url: '/api/recordings/rec-1/audio',
}

function renderAnswer(extra = {}) {
  return render(
    <AskChat
      open
      t={(key, vars) => translate('en', key, vars)}
      categoryLabel={() => 'Recipe'}
      answer={{ status: 'answered', question: 'How?', recording, ...extra }}
    />,
  )
}

afterEach(cleanup)

describe('AskChat answer', () => {
  it('shows the matched passage with its surrounding words', () => {
    const { container } = renderAnswer({
      matched_chunk: {
        chunk_index: 1,
        text: 'Roast the sesame.',
        context_before: 'Wash the seeds.',
        context_after: 'Add the syrup.',
        char_start: 20,
        char_end: 37,
      },
    })

    expect(screen.getByText('What was said')).toBeTruthy()
    expect(screen.getByText('Roast the sesame.')).toBeTruthy()
    expect(screen.getByText(/Wash the seeds\./)).toBeTruthy()
    expect(screen.getByText(/Add the syrup\./)).toBeTruthy()
    expect(screen.queryByText('The whole saved story.')).toBeNull()
    expect(container.querySelector('audio')).toBeTruthy()
    expect(screen.getByRole('button', { name: /show english/i })).toBeTruthy()
    expect(screen.getByRole('button', { name: /open this page in the book/i })).toBeTruthy()
  })

  it('shows the refined answer and keeps the reference in a dropdown', () => {
    const { container } = renderAnswer({
      refined_answer: 'You roast the sesame.',
      matched_chunk: { chunk_index: 0, text: 'Roast the sesame.', char_start: 0, char_end: 17 },
    })

    expect(screen.getByText('You roast the sesame.')).toBeTruthy()
    expect(container.querySelector('audio')).toBeTruthy()
    expect(screen.queryByText('Roast the sesame.')).toBeNull()

    const toggle = screen.getByRole('button', { name: /show reference/i })
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(toggle)
    expect(toggle.getAttribute('aria-expanded')).toBe('true')
    expect(screen.getByText('Roast the sesame.')).toBeTruthy()
    expect(screen.getByRole('button', { name: /open this page in the book/i })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: /hide reference/i }))
    expect(screen.queryByText('Roast the sesame.')).toBeNull()
  })

  it('shows the full transcript when no passage was matched', () => {
    renderAnswer()

    expect(screen.getByText('The whole saved story.')).toBeTruthy()
    expect(screen.queryByText('What was said')).toBeNull()
  })
})
