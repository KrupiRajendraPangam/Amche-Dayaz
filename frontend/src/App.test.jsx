/**
 * Tests for the Stage 1 upload screen: layout, the 30-second check, and the transcript, loading and error states.
 * The network is faked with a stubbed fetch, and audio length is faked because jsdom cannot load audio.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from './App.jsx'

// Makes the browser's <audio> element report the given length.
function fakeAudioLength(seconds) {
  const realCreateElement = document.createElement.bind(document)
  vi.spyOn(document, 'createElement').mockImplementation((tag, options) => {
    if (tag !== 'audio') return realCreateElement(tag, options)
    const audio = { duration: seconds }
    // Loading starts when src is set, so fire the metadata callback right after that.
    Object.defineProperty(audio, 'src', {
      set() {
        queueMicrotask(() => audio.onloadedmetadata?.())
      },
    })
    return audio
  })
}

function chooseFile(name = 'story.wav') {
  const file = new File(['audio'], name, { type: 'audio/wav' })
  return userEvent.upload(screen.getByLabelText(/audio file/i), file)
}

function submitButton() {
  return screen.getByRole('button', { name: /show transcript|listening/i })
}

beforeEach(() => {
  URL.createObjectURL = vi.fn(() => 'blob:test-clip')
  URL.revokeObjectURL = vi.fn()
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('upload screen', () => {
  it('shows the title and keeps the button disabled until a file is chosen', () => {
    render(<App />)

    expect(screen.getByRole('heading', { name: 'आमचें दायज' })).toBeTruthy()
    expect(screen.getByText(/30 seconds or shorter/i)).toBeTruthy()
    expect(submitButton().disabled).toBe(true)
  })

  it('offers Konkani, Marathi and Hindi, with Konkani selected by default', () => {
    render(<App />)

    const select = screen.getByLabelText(/language spoken/i)
    expect(select.value).toBe('kok-IN')
    const codes = [...select.options].map((option) => option.value)
    expect(codes).toEqual(['kok-IN', 'mr-IN', 'hi-IN'])
  })

  it('enables the button once a short clip is chosen', async () => {
    fakeAudioLength(12)
    render(<App />)

    await chooseFile()

    await waitFor(() => expect(submitButton().disabled).toBe(false))
  })

  it('shows the transcript returned by the server', async () => {
    fakeAudioLength(4.2)
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ transcript: 'नमस्ते', language_code: 'kok-IN', duration_seconds: 4.2 }),
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)

    await chooseFile()
    await userEvent.click(submitButton())

    expect(await screen.findByText('नमस्ते')).toBeTruthy()
    expect(screen.getByText('kok-IN · 4.2 seconds')).toBeTruthy()

    const [url, options] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/recordings/transcribe-preview')
    expect(options.body.get('language_code')).toBe('kok-IN')
    expect(options.body.get('file')).toBeTruthy()
  })

  it('sends the language the user picked', async () => {
    fakeAudioLength(3)
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ transcript: 'नमस्कार', language_code: 'hi-IN', duration_seconds: 3 }),
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)

    await userEvent.selectOptions(screen.getByLabelText(/language spoken/i), 'hi-IN')
    await chooseFile()
    await userEvent.click(submitButton())

    await screen.findByText('नमस्कार')
    expect(fetchMock.mock.calls[0][1].body.get('language_code')).toBe('hi-IN')
  })

  it('refuses a clip longer than 30 seconds and never calls the server', async () => {
    fakeAudioLength(45)
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)

    await chooseFile('long-story.wav')

    expect((await screen.findByRole('alert')).textContent).toContain('This clip is 45 seconds long')
    expect(submitButton().disabled).toBe(true)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('shows a loading message while the server works', async () => {
    fakeAudioLength(4)
    vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
    render(<App />)

    await chooseFile()
    await userEvent.click(submitButton())

    expect(await screen.findByRole('status')).toBeTruthy()
    expect(submitButton().textContent).toBe('Listening…')
  })

  it('shows the server error message in plain language', async () => {
    fakeAudioLength(4)
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        json: async () => ({ detail: 'Sarvam credits have run out. Add credits and try again.' }),
      }),
    )
    render(<App />)

    await chooseFile()
    await userEvent.click(submitButton())

    expect((await screen.findByRole('alert')).textContent).toContain('credits have run out')
  })

  it('explains when the backend cannot be reached', async () => {
    fakeAudioLength(4)
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    render(<App />)

    await chooseFile()
    await userEvent.click(submitButton())

    expect((await screen.findByRole('alert')).textContent).toContain('Cannot reach the server')
  })

  it('still submits when the browser cannot read the audio length (the server checks it instead)', async () => {
    const realCreateElement = document.createElement.bind(document)
    vi.spyOn(document, 'createElement').mockImplementation((tag, options) => {
      if (tag !== 'audio') return realCreateElement(tag, options)
      const audio = { duration: NaN }
      Object.defineProperty(audio, 'src', {
        set() {
          queueMicrotask(() => audio.onerror?.())
        },
      })
      return audio
    })
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ transcript: 'ठीक', language_code: 'mr-IN', duration_seconds: 2 }),
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)

    await chooseFile()
    await userEvent.click(submitButton())

    expect(await screen.findByText('ठीक')).toBeTruthy()
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})
