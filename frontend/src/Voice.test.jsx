/**
 * Voice list, editor-only add, and no chat before the preview is accepted.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from './App.jsx'

function jsonResponse(body, ok = true, status = ok ? 200 : 400) {
  return {
    ok,
    status,
    json: async () => body,
    blob: async () => new Blob(['audio']),
  }
}

const editorSession = {
  token: 'editor-token',
  familyId: 'fam-1',
  familyName: 'Test family',
  memberId: 'mem-1',
  memberName: 'Aai',
  role: 'editor',
}

function familyResponse(role = 'editor') {
  return jsonResponse({
    family: { id: 'fam-1', name: 'Test family' },
    members: [{ id: 'mem-1', name: 'Aai', role }],
    me: { id: 'mem-1', name: 'Aai', role },
    invite_code_expires_at: null,
  })
}

beforeEach(() => {
  window.localStorage.setItem('aamche-dayaz-language', 'en-IN')
  window.localStorage.setItem('aamche-dayaz-family', JSON.stringify(editorSession))
  URL.createObjectURL = vi.fn(() => 'blob:voice')
  URL.revokeObjectURL = vi.fn()
  HTMLMediaElement.prototype.play = vi.fn(() => Promise.resolve())
})

afterEach(() => {
  cleanup()
  window.localStorage.clear()
  delete navigator.mediaDevices
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

async function openVoice() {
  render(<App />)
  await screen.findByRole('button', { name: 'Open the family book' })
  await userEvent.click(screen.getAllByRole('button', { name: 'Voice' })[0])
}

describe('Voice', () => {
  it('shows the empty line and Add a voice for an editor', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url) => {
        if (String(url) === '/api/family') return familyResponse()
        if (String(url) === '/api/recordings') return jsonResponse([])
        if (String(url) === '/api/voice-profiles') return jsonResponse([])
        return jsonResponse({})
      }),
    )
    await openVoice()

    expect(
      await screen.findByText('Add a recording, then speak or type. The reply comes in that cloned voice.'),
    ).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Add a voice' })).toBeTruthy()
  })

  it('asks how to give the voice and shows a passage to read', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url) => {
        if (String(url) === '/api/family') return familyResponse()
        if (String(url) === '/api/recordings') return jsonResponse([])
        if (String(url) === '/api/voice-profiles') return jsonResponse([])
        return jsonResponse({})
      }),
    )
    await openVoice()
    await userEvent.click(screen.getByRole('button', { name: 'Add a voice' }))

    const how = await screen.findByLabelText('How to give the voice')
    expect(how.value).toBe('upload')
    expect(screen.getByRole('button', { name: 'Create voice' })).toBeTruthy()
    await userEvent.selectOptions(how, 'record')
    expect(screen.getByText(/I am ready to talk with you/)).toBeTruthy()
    expect(screen.getByText(/at least 10 seconds/)).toBeTruthy()
    expect(screen.getByText(/stops at 2 minutes/)).toBeTruthy()
    expect(screen.getByLabelText('Who are they to you?')).toBeTruthy()
    expect(screen.getByLabelText(/Language of this voice/).value).toBe('en-IN')
    expect(screen.getByText(/Every conversation with this voice will be in it/)).toBeTruthy()
  })

  it('shows the relation under the name and lets an editor change it', async () => {
    const fetchMock = vi.fn(async (url, options) => {
      const path = String(url)
      if (path === '/api/family') return familyResponse()
      if (path === '/api/recordings') return jsonResponse([])
      if (path === '/api/voice-profiles') {
        return jsonResponse([
          {
            id: 'voice-1',
            name: 'Aaji',
            relation: 'mother',
            language_code: 'mr-IN',
            status: 'ready',
            created_at: null,
            message_count: 0,
          },
        ])
      }
      if (path === '/api/voice-profiles/voice-1' && options?.method === 'PATCH') {
        return jsonResponse({ id: 'voice-1', name: 'Aaji', relation: 'grandmother', status: 'ready' })
      }
      if (path === '/api/voice-profiles/voice-1' && !options?.method) {
        return jsonResponse({
          id: 'voice-1',
          name: 'Aaji',
          relation: 'mother',
          language_code: 'mr-IN',
          status: 'ready',
          messages: [],
        })
      }
      return jsonResponse({})
    })
    vi.stubGlobal('fetch', fetchMock)
    await openVoice()

    expect(await screen.findByText('mother')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /Aaji/ }))
    expect(await screen.findByRole('heading', { name: 'Aaji' })).toBeTruthy()
    expect(screen.getByText('mother')).toBeTruthy()

    const relation = screen.getByLabelText('Who are they to you?')
    await userEvent.clear(relation)
    await userEvent.type(relation, 'grandmother')
    await userEvent.click(screen.getByRole('button', { name: 'Save relation' }))

    expect(await screen.findByText('grandmother')).toBeTruthy()
    const patch = fetchMock.mock.calls.find((call) => call[1]?.method === 'PATCH')
    expect(patch[0]).toBe('/api/voice-profiles/voice-1')
    expect(JSON.parse(patch[1].body)).toEqual({ relation: 'grandmother' })
  })

  it('hides Add a voice for a listener', async () => {
    window.localStorage.setItem(
      'aamche-dayaz-family',
      JSON.stringify({ ...editorSession, role: 'listener', memberName: 'Kaki' }),
    )
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url) => {
        if (String(url) === '/api/family') return familyResponse('listener')
        if (String(url) === '/api/recordings') return jsonResponse([])
        if (String(url) === '/api/voice-profiles') return jsonResponse([])
        return jsonResponse({})
      }),
    )
    await openVoice()

    expect(await screen.findByText(/reply comes in that cloned voice/i)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Add a voice' })).toBeNull()
  })

  it('does not open the chat until the preview is accepted', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url, options) => {
        const path = String(url)
        if (path === '/api/family') return familyResponse()
        if (path === '/api/recordings') return jsonResponse([])
        if (path === '/api/voice-profiles') {
          return jsonResponse([
            { id: 'voice-1', name: 'Aaji', language_code: 'mr-IN', status: 'preview', created_at: null, message_count: 0 },
          ])
        }
        if (path === '/api/voice-profiles/voice-1' && !options?.method) {
          return jsonResponse({
            id: 'voice-1',
            name: 'Aaji',
            language_code: 'mr-IN',
            status: 'preview',
            messages: [],
          })
        }
        if (path === '/api/voice-profiles/voice-1/preview') return jsonResponse({})
        return jsonResponse({})
      }),
    )
    await openVoice()
    await userEvent.click(await screen.findByRole('button', { name: /Aaji/ }))

    expect(await screen.findByRole('button', { name: 'Sounds good — start talking' })).toBeTruthy()
    expect(screen.queryByLabelText('Message')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Send' })).toBeNull()
  })

  it('lets a ready voice be spoken to or typed to', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url, options) => {
        const path = String(url)
        if (path === '/api/family') return familyResponse()
        if (path === '/api/recordings') return jsonResponse([])
        if (path === '/api/voice-profiles') {
          return jsonResponse([
            { id: 'voice-1', name: 'Aaji', language_code: 'mr-IN', status: 'ready', created_at: null, message_count: 0 },
          ])
        }
        if (path === '/api/voice-profiles/voice-1' && !options?.method) {
          return jsonResponse({
            id: 'voice-1',
            name: 'Aaji',
            language_code: 'mr-IN',
            status: 'ready',
            messages: [],
          })
        }
        return jsonResponse({})
      }),
    )
    await openVoice()
    await userEvent.click(await screen.findByRole('button', { name: /Aaji/ }))

    expect(await screen.findByRole('button', { name: 'Speak' })).toBeTruthy()
    expect(screen.getByText('Press Start speaking, then talk. Press Stop when you finish.')).toBeTruthy()
    expect(screen.queryByLabelText('Message')).toBeNull()

    await userEvent.click(screen.getByRole('button', { name: 'Type' }))
    expect(screen.getByText('This conversation is in Marathi.')).toBeTruthy()
    expect(screen.getByLabelText('Message')).toBeTruthy()
    await userEvent.type(screen.getByLabelText('Message'), 'Hello')
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    const sent = fetch.mock.calls.find((call) => call[0] === '/api/voice-profiles/voice-1/messages')
    expect(JSON.parse(sent[1].body)).toEqual({ text: 'Hello' })
  })

  it('clears a spoken take once it is sent and keeps it when sending fails', async () => {
    class FakeMediaRecorder {
      static isTypeSupported() {
        return true
      }
      state = 'inactive'
      mimeType = 'audio/webm'
      start() {
        this.state = 'recording'
      }
      stop() {
        this.state = 'inactive'
        this.ondataavailable?.({ data: new Blob(['audio'], { type: 'audio/webm' }) })
        this.onstop?.()
      }
    }
    vi.stubGlobal('MediaRecorder', FakeMediaRecorder)
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: async () => ({ getTracks: () => [{ stop() {} }] }) },
    })
    const voice = { id: 'voice-1', name: 'Aaji', language_code: 'mr-IN', status: 'ready', messages: [] }
    let fail = true
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url) => {
        const path = String(url)
        if (path === '/api/family') return familyResponse()
        if (path === '/api/recordings') return jsonResponse([])
        if (path === '/api/voice-profiles') return jsonResponse([voice])
        if (path === '/api/voice-profiles/voice-1') return jsonResponse({ ...voice })
        if (path.endsWith('/messages/spoken')) {
          if (fail) return jsonResponse({ detail: 'Please speak a message.' }, false, 400)
          voice.messages = [{ id: 'm1', role: 'assistant', text: 'I am well.', audio_url: null }]
          return jsonResponse({})
        }
        return jsonResponse({})
      }),
    )
    await openVoice()
    await userEvent.click(await screen.findByRole('button', { name: /Aaji/ }))
    await userEvent.click(await screen.findByRole('button', { name: 'Start speaking' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Stop' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Send' }))

    expect(await screen.findByText('Please speak a message.')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: 'OK' }))

    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))

    expect(await screen.findByText('I am well.')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Start speaking' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Send' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Speak again' })).toBeNull()
    expect(document.querySelector('.recorder audio')).toBeNull()
  })

  it('does not play every reply when a conversation is opened', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url) => {
        const path = String(url)
        if (path === '/api/family') return familyResponse()
        if (path === '/api/recordings') return jsonResponse([])
        if (path === '/api/voice-profiles') {
          return jsonResponse([
            { id: 'voice-1', name: 'Aaji', language_code: 'mr-IN', status: 'ready', created_at: null, message_count: 4 },
          ])
        }
        if (path === '/api/voice-profiles/voice-1') {
          return jsonResponse({
            id: 'voice-1',
            name: 'Aaji',
            language_code: 'mr-IN',
            status: 'ready',
            messages: [
              { id: 'm1', role: 'user', text: 'Hello', audio_url: null },
              {
                id: 'm2',
                role: 'assistant',
                text: 'Hello. How are you?',
                audio_url: '/api/voice-profiles/voice-1/messages/m2/audio',
              },
              { id: 'm3', role: 'user', text: 'I am well', audio_url: null },
              {
                id: 'm4',
                role: 'assistant',
                text: 'Good.',
                audio_url: '/api/voice-profiles/voice-1/messages/m4/audio',
              },
            ],
          })
        }
        if (path.endsWith('/audio')) return jsonResponse({})
        return jsonResponse({})
      }),
    )
    await openVoice()
    await userEvent.click(await screen.findByRole('button', { name: /Aaji/ }))

    expect(await screen.findByText('Hello. How are you?')).toBeTruthy()
    const players = await screen.findAllByText('Loading the recording…')
    expect(players).toHaveLength(2)
    for (const player of players) {
      expect(player.closest('audio').autoplay).toBe(false)
    }
  })

  it('shows a Voice error in a popup', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url) => {
        if (String(url) === '/api/family') return familyResponse()
        if (String(url) === '/api/recordings') return jsonResponse([])
        if (String(url) === '/api/voice-profiles') {
          return jsonResponse({ detail: 'The voices could not be loaded.' }, false, 500)
        }
        return jsonResponse({})
      }),
    )
    await openVoice()

    expect(await screen.findByRole('alertdialog')).toBeTruthy()
    expect(screen.getByText('The voices could not be loaded.')).toBeTruthy()
    expect(screen.queryByRole('alert')).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'OK' }))
    expect(screen.queryByRole('alertdialog')).toBeNull()
  })
})
