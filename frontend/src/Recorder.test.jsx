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
      close() {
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
