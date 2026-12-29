/**
 * Tests for playing a saved recording through a signed link.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import RecordingAudio from './RecordingAudio.jsx'
import { translate } from './i18n.js'

const SRC = '/api/recordings/rec-1/audio'
const t = (key, vars) => translate('en', key, vars)
let links

beforeEach(() => {
  links = 0
  window.localStorage.setItem('aamche-dayaz-family', JSON.stringify({ token: 'editor-token' }))
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => {
      links += 1
      return { ok: true, status: 200, json: async () => ({ url: `${SRC}?t=signed-${links}` }) }
    }),
  )
})

afterEach(() => {
  cleanup()
  window.localStorage.clear()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

async function findAudio(container, signed) {
  await waitFor(() => expect(container.querySelector('audio')?.getAttribute('src')).toBe(`${SRC}?t=${signed}`))
  return container.querySelector('audio')
}

describe('RecordingAudio', () => {
  it('streams from the signed link without downloading the audio first', async () => {
    const { container } = render(<RecordingAudio src={SRC} t={t} />)

    await findAudio(container, 'signed-1')
    expect(fetch).toHaveBeenCalledTimes(1)
    const [url, options] = fetch.mock.calls[0]
    expect(url).toBe('/api/recordings/rec-1/audio-link')
    expect(options.headers.get('X-Family-Token')).toBe('editor-token')
  })

  it('asks for a new link when an old one stops working', async () => {
    const now = vi.spyOn(Date, 'now').mockReturnValue(1_000_000)
    const { container } = render(<RecordingAudio src={SRC} t={t} />)
    const audio = await findAudio(container, 'signed-1')

    now.mockReturnValue(1_000_000 + 4 * 60 * 60 * 1000)
    fireEvent.error(audio)

    await findAudio(container, 'signed-2')
  })

  it('says the recording cannot play when a fresh link fails', async () => {
    const { container } = render(<RecordingAudio src={SRC} t={t} />)
    fireEvent.error(await findAudio(container, 'signed-1'))

    expect(screen.getByText(/cannot play this recording/i)).toBeTruthy()
    expect(fetch).toHaveBeenCalledTimes(1)
  })
})
