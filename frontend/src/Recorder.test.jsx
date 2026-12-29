/**
 * Tests for recorder controls: start, stop, cancel, preview, record again, and discard.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import Recorder from './Recorder.jsx'

class FakeMediaRecorder {
  constructor() {
    this.state = 'inactive'
    this.mimeType = 'audio/webm'
    this.ondataavailable = null
    this.onstop = null
  }

  start() {
    this.state = 'recording'
  }

  stop() {
    this.state = 'inactive'
    this.ondataavailable?.({ data: new Blob(['audio'], { type: 'audio/webm' }) })
    this.onstop?.()
  }
}

beforeEach(() => {
  vi.stubGlobal('MediaRecorder', FakeMediaRecorder)
  MediaRecorder.isTypeSupported = () => true
  vi.stubGlobal('navigator', {
    mediaDevices: {
      getUserMedia: vi.fn(async () => ({
        getTracks: () => [{ stop: vi.fn() }],
      })),
    },
  })
  vi.stubGlobal(
    'WebSocket',
    class {
      constructor() {
        this.readyState = 1
        queueMicrotask(() => this.onopen?.())
      }
      send() {}
      addEventListener(type, listener) {
        if (type === 'close') this.onclose = listener
      }
      close() {
        this.readyState = 3
        this.onclose?.()
      }
    },
  )
  vi.stubGlobal(
    'AudioContext',
    class {
      sampleRate = 48000
      state = 'running'
      audioWorklet = { addModule: vi.fn(async () => {}) }
      createMediaStreamSource() {
        return { connect() {}, disconnect() {} }
      }
      createGain() {
        return { gain: { value: 0 }, connect() {}, disconnect() {} }
      }
      async close() {
        this.state = 'closed'
      }
    },
  )
  vi.stubGlobal(
    'AudioWorkletNode',
    class {
      constructor() {
        this.port = { onmessage: null }
      }
      connect() {}
      disconnect() {}
    },
  )
  URL.createObjectURL = vi.fn(() => 'blob:preview')
  URL.revokeObjectURL = vi.fn()
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('recorder controls', () => {
  it('shows stop and cancel while recording, then preview actions after stop', async () => {
    const onRecorded = vi.fn()
    render(<Recorder language="kok-IN" onRecorded={onRecorded} onCleared={vi.fn()} />)

    await userEvent.click(screen.getByRole('button', { name: /record with microphone/i }))
    expect(await screen.findByRole('button', { name: /^stop$/i })).toBeTruthy()
    expect(screen.getByRole('button', { name: /cancel/i })).toBeTruthy()

    await userEvent.click(screen.getByRole('button', { name: /^stop$/i }))
    expect(await screen.findByRole('button', { name: /record again/i })).toBeTruthy()
    expect(screen.getByRole('button', { name: /discard/i })).toBeTruthy()
    await waitFor(() => expect(onRecorded).toHaveBeenCalled())
  })

  it('asks for a tick to send or a cross to speak again', async () => {
    const onKeep = vi.fn()
    render(
      <Recorder
        language="en-IN"
        confirmReview
        onRecorded={vi.fn()}
        onCleared={vi.fn()}
        onKeep={onKeep}
        startLabel="Start speaking"
      />,
    )

    expect(screen.getByText('Press Start speaking, then talk. Press Stop when you finish.')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /start speaking/i }))
    expect(await screen.findByText('You are speaking. Press Stop when you finish.')).toBeTruthy()
    expect(screen.queryByText(/live transcript preview/i)).toBeNull()

    await userEvent.click(screen.getByRole('button', { name: /^stop$/i }))
    expect(await screen.findByText(/press the tick to send it, or the cross to speak again/i)).toBeTruthy()
    expect(screen.queryByRole('button', { name: /this recording is good/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /discard/i })).toBeNull()

    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(onKeep).toHaveBeenCalled()

    await userEvent.click(screen.getByRole('button', { name: 'Speak again' }))
    expect(await screen.findByRole('button', { name: /^stop$/i })).toBeTruthy()
  })

  it('shows a microphone error in a popup', async () => {
    navigator.mediaDevices.getUserMedia = vi.fn(async () => {
      throw new Error('blocked')
    })
    render(<Recorder language="en-IN" onRecorded={vi.fn()} onCleared={vi.fn()} />)

    await userEvent.click(screen.getByRole('button', { name: /record with microphone/i }))
    expect(await screen.findByRole('alertdialog')).toBeTruthy()
    expect(screen.getByText(/microphone access was blocked/i)).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: 'OK' }))
    expect(screen.queryByRole('alertdialog')).toBeNull()
  })

  it('clears the take when discard is pressed', async () => {
    const onCleared = vi.fn()
    render(<Recorder language="kok-IN" onRecorded={vi.fn()} onCleared={onCleared} />)

    await userEvent.click(screen.getByRole('button', { name: /record with microphone/i }))
    await userEvent.click(await screen.findByRole('button', { name: /^stop$/i }))
    await userEvent.click(await screen.findByRole('button', { name: /discard/i }))

    expect(screen.getByRole('button', { name: /record with microphone/i })).toBeTruthy()
    expect(onCleared).toHaveBeenCalled()
  })
})
