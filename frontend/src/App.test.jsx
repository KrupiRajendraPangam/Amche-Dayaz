/**
 * Tests for the Stage 2 story screen: recording form, saved list, filters, and transcript editing.
 * The network is faked with a stubbed fetch.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from './App.jsx'

const savedStory = {
  id: 'rec-1',
  teller_name: 'Aai',
  language_code: 'kok-IN',
  category: 'story',
  title: 'Fox story',
  transcript: 'नमस्कार',
  english_translation: 'Hello',
  transcript_status: 'ready',
  duration_seconds: 4.2,
  audio_url: '/api/recordings/rec-1/audio',
}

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

function familyResponse() {
  return jsonResponse({
    family: { id: 'fam-1', name: 'Test family' },
    members: [{ id: 'mem-1', name: 'Aai', role: 'editor' }],
    me: { id: 'mem-1', name: 'Aai', role: 'editor' },
    invite_code_expires_at: null,
  })
}

async function openBookSection(name) {
  await userEvent.click(screen.getAllByRole('button', { name: 'Book' })[0])
  await screen.findAllByText(/open the book, then choose|turn the page, then choose what you want to read|no pages yet/i)
  if (!screen.queryByRole('button', { name })) {
    const turns = screen.getAllByRole('button', { name: 'Turn the page' })
    await userEvent.click(turns[turns.length - 1])
  }
  await userEvent.click(await screen.findByRole('button', { name }))
}

beforeEach(() => {
  window.localStorage.setItem('aamche-dayaz-language', 'en-IN')
  window.localStorage.setItem('aamche-dayaz-family', JSON.stringify(editorSession))
  URL.createObjectURL = vi.fn(() => 'blob:audio')
  URL.revokeObjectURL = vi.fn()
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url) => {
      if (String(url) === '/api/family') return familyResponse()
      if (String(url).startsWith('/api/recordings') && !String(url).includes('/audio')) {
        return jsonResponse([])
      }
      return jsonResponse({})
    }),
  )
})

afterEach(() => {
  cleanup()
  window.localStorage.clear()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('story screen', () => {
  it('asks for a language before the book opens', async () => {
    window.localStorage.removeItem('aamche-dayaz-language')
    window.localStorage.removeItem('aamche-dayaz-family')
    render(<App />)

    expect(screen.getByRole('heading', { name: /which language do you want to use/i })).toBeTruthy()
    expect(screen.getByText('Our Heritage')).toBeTruthy()
    expect(screen.getByText(/preserve what is fading, for the next generation/i)).toBeTruthy()
    expect(screen.getByText(/record family rituals, recipes, and stories/i)).toBeTruthy()
    expect(screen.getByRole('button', { name: /^continue$/i }).disabled).toBe(true)
    expect(screen.getByRole('option', { name: /कोंकणी/ })).toBeTruthy()
    expect(screen.getByRole('option', { name: /தமிழ்/ })).toBeTruthy()
    await userEvent.click(screen.getByRole('option', { name: /मराठी/ }))
    expect(screen.getByRole('heading', { name: /तुम्हाला कोणती भाषा वापरायची आहे/ })).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /पुढे जा/ }))

    expect(await screen.findByRole('heading', { name: /सुरुवात कशी करावी/ })).toBeTruthy()
    expect(window.localStorage.getItem('aamche-dayaz-language')).toBe('mr-IN')
  })

  it('shows the title and a record button', async () => {
    render(<App />)

    expect(screen.getByRole('heading', { level: 1, name: 'Our Heritage' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'आमचें दायज' })).toBeTruthy()
    expect(screen.getAllByText(/preserve what is fading, for the next generation/i).length).toBeGreaterThan(0)
    expect(screen.getByRole('button', { name: /record a new page/i })).toBeTruthy()
    expect(screen.getByRole('button', { name: /ask any question you want/i })).toBeTruthy()
    expect(screen.queryByRole('heading', { name: /ask any question to get a quick answer/i })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: /open the family book chat/i }))
    expect(screen.getByRole('heading', { name: /ask any question to get a quick answer/i })).toBeTruthy()
    expect(screen.queryByRole('heading', { name: /family chat/i })).toBeNull()
    expect(screen.queryByLabelText(/language of the question/i)).toBeNull()
    expect(screen.getByText(/language of the question: English \(English\)/i)).toBeTruthy()
    expect(screen.getByRole('button', { name: /speak a question/i })).toBeTruthy()
    expect(screen.queryByRole('button', { name: /christmas kuswar/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /morning of the feast/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /family songs/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /when you were young, grandma/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /ganesh chaturthi/i })).toBeNull()
    expect(screen.queryByText(/or tap an example/i)).toBeNull()
    expect(screen.queryByRole('button', { name: /how is a wedding celebrated in our family/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /what food do we cook for a festival/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /which story did you hear when you were a child/i })).toBeNull()
    expect(await screen.findByText(/no pages yet/i)).toBeTruthy()
  })

  it('opens the first record step with a consent checkbox and no passcode field', async () => {
    render(<App />)
    await userEvent.click(screen.getByRole('button', { name: /record a new page/i }))

    expect(screen.getByText(/step 1 of 4/i)).toBeTruthy()
    expect(screen.getByLabelText(/teller's name/i)).toBeTruthy()
    expect(screen.getByLabelText(/language spoken/i).value).toBe('en-IN')
    expect(screen.getByLabelText(/this page is a/i)).toBeTruthy()
    expect(screen.queryByLabelText(/edit passcode/i)).toBeNull()
    expect(screen.getByLabelText(/teller has agreed/i)).toBeTruthy()
    expect(screen.getByRole('button', { name: /continue to record/i }).disabled).toBe(true)
  })

  it('lists a saved story with its transcript and English translation', async () => {
    fetch.mockImplementation(async (url) => {
      if (String(url) === '/api/family') return familyResponse()
      if (String(url) === '/api/recordings') return jsonResponse([savedStory])
      return jsonResponse({})
    })
    render(<App />)
    await openBookSection('Stories')

    expect(await screen.findByRole('heading', { name: 'Fox story' })).toBeTruthy()
    expect(screen.getByText('Told by Aai')).toBeTruthy()
    expect(screen.getByText('नमस्कार')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /show english/i }))
    expect(screen.getByText(/Hello/)).toBeTruthy()
  })

  it('shows an empty part when that category has no recordings', async () => {
    fetch.mockImplementation(async (url) => {
      if (String(url) === '/api/family') return familyResponse()
      if (String(url) === '/api/recordings') return jsonResponse([savedStory])
      return jsonResponse({})
    })
    render(<App />)
    await openBookSection('Recipes')

    expect(await screen.findByText(/nothing has been recorded here yet/i)).toBeTruthy()
  })

  it('saves an uploaded story after consent, without a passcode', async () => {
    fetch.mockImplementation(async (url, options) => {
      if (String(url) === '/api/family') return familyResponse()
      if (options?.method === 'POST' && String(url) === '/api/recordings') return jsonResponse(savedStory)
      if (String(url) === '/api/recordings') return jsonResponse([savedStory])
      return jsonResponse([])
    })
    render(<App />)
    await userEvent.click(screen.getByRole('button', { name: /record a new page/i }))
    await userEvent.type(screen.getByLabelText(/teller's name/i), 'Aai')
    await userEvent.click(screen.getByLabelText(/teller has agreed/i))
    await userEvent.click(screen.getByRole('button', { name: /continue to record/i }))

    const file = new File(['audio'], 'story.wav', { type: 'audio/wav' })
    await userEvent.upload(screen.getByLabelText(/upload an audio file/i), file)
    await userEvent.click(screen.getByRole('button', { name: /this recording is good/i }))
    await userEvent.click(screen.getByRole('button', { name: /save this page/i }))

    expect(await screen.findByText(/turn the page, then choose what you want to read/i)).toBeTruthy()
    const saveCall = fetch.mock.calls.find(([url, options]) => options?.method === 'POST' && String(url) === '/api/recordings')
    expect(saveCall[1].headers.get('X-Family-Token')).toBe('editor-token')
    expect(saveCall[1].body.get('consent_given')).toBe('true')
    expect(saveCall[1].body.get('teller_name')).toBe('Aai')
    expect(saveCall[1].body.get('source')).toBe('upload')
  })

  it('reprocesses a saved story from the original audio', async () => {
    fetch.mockImplementation(async (url, options) => {
      if (String(url) === '/api/family') return familyResponse()
      if (options?.method === 'POST' && String(url) === '/api/recordings/rec-1/reprocess') {
        return jsonResponse({ ...savedStory, transcript: 'पूर्ण गोष्ट', english_translation: 'Full story' })
      }
      if (String(url) === '/api/recordings') {
        const reprocessed = fetch.mock.calls.some(
          ([called, callOptions]) => callOptions?.method === 'POST' && String(called) === '/api/recordings/rec-1/reprocess',
        )
        return jsonResponse([
          reprocessed ? { ...savedStory, transcript: 'पूर्ण गोष्ट', english_translation: 'Full story' } : savedStory,
        ])
      }
      return jsonResponse({})
    })
    render(<App />)
    await openBookSection('Stories')

    expect(await screen.findByText('नमस्कार')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /reprocess audio/i }))

    expect(await screen.findByText('पूर्ण गोष्ट')).toBeTruthy()
  })

  it('finds a saved recording for a typed question', async () => {
    fetch.mockImplementation(async (url) => {
      if (String(url) === '/api/family') return familyResponse()
      if (String(url) === '/api/ask') {
        return jsonResponse({
          status: 'answered',
          question: 'What did Aai say?',
          recording: savedStory,
        })
      }
      if (String(url) === '/api/recordings') return jsonResponse([savedStory])
      return jsonResponse({})
    })
    render(<App />)
    await userEvent.click(screen.getByRole('button', { name: /open the family book chat/i }))
    await userEvent.click(screen.getByRole('button', { name: /type a question/i }))
    await userEvent.type(screen.getByLabelText(/your question/i), 'What did Aai say?')
    await userEvent.click(screen.getByRole('button', { name: /find the recording/i }))

    const askCall = fetch.mock.calls.find(([url]) => String(url) === '/api/ask')
    expect(JSON.parse(askCall[1].body).language_code).toBe('en-IN')
    expect(await screen.findByText(/this recording answers the question/i)).toBeTruthy()
    expect(screen.getByText('नमस्कार')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /show english/i }))
    expect(screen.getByText('Hello')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /open this page in the book/i }))
    expect(await screen.findByRole('heading', { name: 'Fox story' })).toBeTruthy()
  })

  it('opens the book on the highlighted reference passage', async () => {
    const intro = 'The fox walked through the forest for many days. '.repeat(12).trim()
    const passage = 'Then the fox found the river.'
    const story = { ...savedStory, transcript: `${intro}\n\n${passage}` }
    fetch.mockImplementation(async (url) => {
      if (String(url) === '/api/family') return familyResponse()
      if (String(url) === '/api/ask') {
        return jsonResponse({
          status: 'answered',
          question: 'What did the fox find?',
          recording: story,
          refined_answer: 'The fox found a river.',
          matched_chunk: {
            chunk_index: 1,
            text: passage,
            char_start: intro.length + 2,
            char_end: story.transcript.length,
          },
        })
      }
      if (String(url) === '/api/recordings') return jsonResponse([story])
      return jsonResponse({})
    })
    const { container } = render(<App />)
    await userEvent.click(screen.getByRole('button', { name: /open the family book chat/i }))
    await userEvent.click(screen.getByRole('button', { name: /type a question/i }))
    await userEvent.type(screen.getByLabelText(/your question/i), 'What did the fox find?')
    await userEvent.click(screen.getByRole('button', { name: /find the recording/i }))

    expect(await screen.findByText('The fox found a river.')).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /show reference/i }))
    await userEvent.click(screen.getByRole('button', { name: /open this page in the book/i }))

    expect((await screen.findByText(passage)).tagName).toBe('MARK')
    expect(container.querySelectorAll('mark.story-highlight')).toHaveLength(1)

    const [home, book] = container.querySelectorAll('.desk-nav button')
    await userEvent.click(home)
    await userEvent.click(book)
    expect(container.querySelector('.cover-page')).toBeTruthy()
    expect(container.querySelector('mark.story-highlight')).toBeNull()
  })

  it('keeps a question that has not been told yet', async () => {
    fetch.mockImplementation(async (url) => {
      if (String(url) === '/api/family') return familyResponse()
      if (String(url) === '/api/ask') {
        return jsonResponse({
          status: 'not_told_yet',
          question: 'What was it like back then, when you were young, Grandma?',
          saved_question: { id: 'q-1', question_text: 'What was it like back then, when you were young, Grandma?' },
        })
      }
      if (String(url) === '/api/questions') {
        return jsonResponse([{ id: 'q-1', question_text: 'What was it like back then, when you were young, Grandma?' }])
      }
      return jsonResponse([])
    })
    render(<App />)
    await userEvent.click(screen.getByRole('button', { name: /open the family book chat/i }))
    await userEvent.click(screen.getByRole('button', { name: /type a question/i }))
    await userEvent.type(screen.getByLabelText(/your question/i), 'What was it like back then, when you were young, Grandma?')
    await userEvent.click(screen.getByRole('button', { name: /find the recording/i }))

    expect(await screen.findByText(/not told yet/i)).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /see waiting questions/i }))
    expect(await screen.findByText('What was it like back then, when you were young, Grandma?')).toBeTruthy()
    expect(screen.getByRole('button', { name: /record the answer/i })).toBeTruthy()
  })

  it('asks before removing a saved page', async () => {
    fetch.mockImplementation(async (url, options) => {
      if (String(url) === '/api/family') return familyResponse()
      if (options?.method === 'DELETE' && String(url) === '/api/recordings/rec-1') return jsonResponse({ status: 'deleted' })
      if (String(url) === '/api/recordings') {
        const removed = fetch.mock.calls.some(([, callOptions]) => callOptions?.method === 'DELETE')
        return jsonResponse(removed ? [] : [savedStory])
      }
      return jsonResponse({})
    })
    render(<App />)
    await openBookSection('Stories')
    await userEvent.click(await screen.findByRole('button', { name: /remove this page/i }))
    expect(screen.getByText(/the original recording will be removed/i)).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: 'Remove' }))
    expect(await screen.findByText(/no pages yet/i)).toBeTruthy()
  })

  it('shows the server error when saving fails', async () => {
    fetch.mockImplementation(async (url, options) => {
      if (String(url) === '/api/family') return familyResponse()
      if (options?.method === 'POST') {
        return jsonResponse({ detail: 'Please confirm that the teller has agreed to this recording.' }, false)
      }
      return jsonResponse([])
    })
    render(<App />)
    await userEvent.click(screen.getByRole('button', { name: /record a new page/i }))
    await userEvent.type(screen.getByLabelText(/teller's name/i), 'Aai')
    await userEvent.click(screen.getByLabelText(/teller has agreed/i))
    await userEvent.click(screen.getByRole('button', { name: /continue to record/i }))

    const file = new File(['audio'], 'story.wav', { type: 'audio/wav' })
    await userEvent.upload(screen.getByLabelText(/upload an audio file/i), file)
    await userEvent.click(screen.getByRole('button', { name: /this recording is good/i }))
    await userEvent.click(screen.getByRole('button', { name: /save this page/i }))

    expect((await screen.findByRole('alert')).textContent).toContain('agreed')
  })
})
