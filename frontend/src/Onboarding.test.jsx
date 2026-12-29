/**
 * Tests for the first-run help page, creating or joining a family, and returning visitors.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from './App.jsx'

function jsonResponse(body, ok = true, status = ok ? 200 : 400) {
  return { ok, status, json: async () => body, blob: async () => new Blob(['audio']) }
}

beforeEach(() => {
  window.localStorage.setItem('aamche-dayaz-language', 'en-IN')
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url) => {
      if (String(url) === '/api/family') {
        return jsonResponse({
          family: { id: 'fam-1', name: 'Pangam' },
          members: [{ id: 'mem-1', name: 'Aai', role: 'editor' }],
          me: { id: 'mem-1', name: 'Aai', role: 'editor' },
        })
      }
      if (String(url) === '/api/recordings') return jsonResponse([])
      return jsonResponse({})
    }),
  )
})

afterEach(() => {
  cleanup()
  window.localStorage.clear()
  vi.unstubAllGlobals()
})

async function finishHelp() {
  for (let step = 0; step < 5; step += 1) {
    await userEvent.click(screen.getByRole('button', { name: /^next$/i }))
  }
}

describe('family onboarding', () => {
  it('shows how to get started after the language is chosen', async () => {
    render(<App />)

    expect(screen.getByRole('heading', { name: /how to get started/i })).toBeTruthy()
    expect(screen.getByText(/voice-first family book/i)).toBeTruthy()
    expect(screen.getByText(/step 1 of 6/i)).toBeTruthy()
    expect(screen.queryByRole('heading', { name: /start your family book/i })).toBeNull()

    await userEvent.click(screen.getByRole('button', { name: /^next$/i }))
    expect(screen.getByRole('heading', { name: /start your family book/i })).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /^next$/i }))
    expect(screen.getByRole('heading', { name: /record a page/i })).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /^next$/i }))
    expect(screen.getByRole('heading', { name: /ask a question/i })).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /^next$/i }))
    expect(screen.getByRole('heading', { name: /talk with a voice/i })).toBeTruthy()
    expect(screen.getByText(/separate from the family book/i)).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /^next$/i }))
    expect(screen.getByRole('heading', { name: /invite the family/i })).toBeTruthy()

    await userEvent.click(screen.getByRole('button', { name: /create your family book/i }))
    expect(screen.getByLabelText(/family name/i)).toBeTruthy()

    await userEvent.click(screen.getByRole('button', { name: /^back$/i }))
    expect(screen.getByRole('heading', { name: /invite the family/i })).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /join with a code/i }))
    expect(screen.getByLabelText(/invite code/i)).toBeTruthy()
    expect(screen.getByText(/start as a listener/i)).toBeTruthy()
  })

  it('opens home when a family token is already stored', async () => {
    window.localStorage.setItem(
      'aamche-dayaz-family',
      JSON.stringify({
        token: 'editor-token',
        familyId: 'fam-1',
        familyName: 'Pangam',
        memberId: 'mem-1',
        memberName: 'Aai',
        role: 'editor',
      }),
    )
    render(<App />)

    expect(await screen.findByRole('button', { name: /record a new page/i })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Open Voice' })).toBeTruthy()
    expect(screen.getByText(/cloned voice made from a family recording/i)).toBeTruthy()
    expect(screen.queryByRole('heading', { name: /how to get started/i })).toBeNull()
    expect(screen.queryByText('Pangam')).toBeNull()
  })

  it('reopens the help page from the header', async () => {
    window.localStorage.setItem(
      'aamche-dayaz-family',
      JSON.stringify({
        token: 'editor-token',
        familyId: 'fam-1',
        familyName: 'Pangam',
        memberId: 'mem-1',
        memberName: 'Aai',
        role: 'editor',
      }),
    )
    render(<App />)
    await screen.findByRole('button', { name: /record a new page/i })
    await userEvent.click(screen.getByRole('button', { name: /how it works/i }))

    expect(screen.getByRole('heading', { name: /how to get started/i })).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /^back$/i }))
    expect(await screen.findByRole('button', { name: /record a new page/i })).toBeTruthy()
  })

  it('returns from a header page when the browser Back button is used', async () => {
    window.localStorage.setItem(
      'aamche-dayaz-family',
      JSON.stringify({
        token: 'editor-token',
        familyId: 'fam-1',
        familyName: 'Pangam',
        memberId: 'mem-1',
        memberName: 'Aai',
        role: 'editor',
      }),
    )
    render(<App />)
    await screen.findByRole('button', { name: /record a new page/i })

    await userEvent.click(screen.getByRole('button', { name: /how it works/i }))
    expect(screen.getByRole('heading', { name: /how to get started/i })).toBeTruthy()
    window.history.back()
    expect(await screen.findByRole('button', { name: /record a new page/i })).toBeTruthy()

    await userEvent.click(screen.getByRole('button', { name: /^settings$/i }))
    expect(await screen.findByRole('heading', { name: /^settings$/i })).toBeTruthy()
    window.history.back()
    expect(await screen.findByRole('button', { name: /record a new page/i })).toBeTruthy()

    await userEvent.click(screen.getByRole('button', { name: /change language/i }))
    expect(screen.getByRole('heading', { name: /which language do you want to use/i })).toBeTruthy()
    window.history.back()
    expect(await screen.findByRole('button', { name: /record a new page/i })).toBeTruthy()
    expect(window.localStorage.getItem('aamche-dayaz-language')).toBe('en-IN')
  })

  it('hides recording controls for a listener', async () => {
    window.localStorage.setItem(
      'aamche-dayaz-family',
      JSON.stringify({
        token: 'listener-token',
        familyId: 'fam-1',
        familyName: 'Pangam',
        memberId: 'mem-2',
        memberName: 'Kaki',
        role: 'listener',
      }),
    )
    fetch.mockImplementation(async (url) => {
      if (String(url) === '/api/family') {
        return jsonResponse({
          family: { id: 'fam-1', name: 'Pangam' },
          members: [
            { id: 'mem-1', name: 'Aai', role: 'editor' },
            { id: 'mem-2', name: 'Kaki', role: 'listener' },
          ],
          me: { id: 'mem-2', name: 'Kaki', role: 'listener' },
        })
      }
      if (String(url) === '/api/recordings') return jsonResponse([])
      return jsonResponse({})
    })
    render(<App />)

    expect(await screen.findByRole('button', { name: 'Open the family book' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: /record a new page/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /^record$/i })).toBeNull()
  })

  it('stores the token after joining a family and sends it on later calls', async () => {
    fetch.mockImplementation(async (url, options) => {
      if (String(url) === '/api/families/join' && options?.method === 'POST') {
        return jsonResponse({
          family_id: 'fam-1',
          family_name: 'Pangam',
          invite_code: null,
          member: { id: 'mem-2', name: 'Kaki', role: 'listener' },
          token: 'join-token',
        })
      }
      if (String(url) === '/api/family') {
        return jsonResponse({
          family: { id: 'fam-1', name: 'Pangam' },
          members: [{ id: 'mem-2', name: 'Kaki', role: 'listener' }],
          me: { id: 'mem-2', name: 'Kaki', role: 'listener' },
        })
      }
      if (String(url) === '/api/recordings') return jsonResponse([])
      return jsonResponse({})
    })
    render(<App />)
    await finishHelp()
    await userEvent.click(screen.getByRole('button', { name: /join with a code/i }))
    await userEvent.type(screen.getByLabelText(/invite code/i), 'abc234')
    await userEvent.type(screen.getByLabelText(/your name/i), 'Kaki')
    await userEvent.click(screen.getByRole('button', { name: /join with a code/i }))

    expect(await screen.findByRole('button', { name: 'Open the family book' })).toBeTruthy()
    expect(JSON.parse(window.localStorage.getItem('aamche-dayaz-family')).token).toBe('join-token')
    const listCall = fetch.mock.calls.find(([url]) => String(url) === '/api/recordings')
    expect(listCall[1].headers.get('X-Family-Token')).toBe('join-token')
    expect(screen.queryByRole('button', { name: /record a new page/i })).toBeNull()
  })

  it('stores the token after creating a family and sends it on later calls', async () => {
    fetch.mockImplementation(async (url, options) => {
      if (String(url) === '/api/families' && options?.method === 'POST') {
        return jsonResponse(
          {
            family_id: 'fam-1',
            family_name: 'Pangam',
            invite_code: 'ABC234',
            member: { id: 'mem-1', name: 'Aai', role: 'editor' },
            token: 'new-token',
          },
          true,
          201,
        )
      }
      if (String(url) === '/api/family') {
        return jsonResponse({
          family: { id: 'fam-1', name: 'Pangam' },
          members: [{ id: 'mem-1', name: 'Aai', role: 'editor' }],
          me: { id: 'mem-1', name: 'Aai', role: 'editor' },
        })
      }
      if (String(url) === '/api/recordings') return jsonResponse([])
      return jsonResponse({})
    })
    render(<App />)
    await finishHelp()
    await userEvent.click(screen.getByRole('button', { name: /create your family book/i }))
    await userEvent.type(screen.getByLabelText(/family name/i), 'Pangam')
    await userEvent.type(screen.getByLabelText(/your name/i), 'Aai')
    await userEvent.click(screen.getByRole('button', { name: /create your family book/i }))

    expect(await screen.findByText('ABC234')).toBeTruthy()
    expect(screen.getByRole('link', { name: /share on whatsapp/i }).href).toContain('https://wa.me/?text=')
    await userEvent.click(screen.getByRole('button', { name: /go to the book/i }))

    expect(await screen.findByRole('button', { name: /record a new page/i })).toBeTruthy()
    expect(JSON.parse(window.localStorage.getItem('aamche-dayaz-family')).token).toBe('new-token')
    const listCall = fetch.mock.calls.find(([url]) => String(url) === '/api/recordings')
    expect(listCall[1].headers.get('X-Family-Token')).toBe('new-token')
  })

  it('shows the new invite code after claiming a book with no members', async () => {
    fetch.mockImplementation(async (url, options) => {
      if (String(url) === '/api/families/join' && options?.method === 'POST') {
        return jsonResponse({
          family_id: 'fam-1',
          family_name: 'Our family',
          invite_code: 'NEW234',
          member: { id: 'mem-1', name: 'Aai', role: 'editor' },
          token: 'claim-token',
        })
      }
      if (String(url) === '/api/family') {
        return jsonResponse({
          family: { id: 'fam-1', name: 'Our family' },
          members: [{ id: 'mem-1', name: 'Aai', role: 'editor' }],
          me: { id: 'mem-1', name: 'Aai', role: 'editor' },
        })
      }
      if (String(url) === '/api/recordings') return jsonResponse([])
      return jsonResponse({})
    })
    render(<App />)
    await finishHelp()
    await userEvent.click(screen.getByRole('button', { name: /join with a code/i }))
    await userEvent.type(screen.getByLabelText(/invite code/i), 'abc234')
    await userEvent.type(screen.getByLabelText(/your name/i), 'Aai')
    await userEvent.click(screen.getByRole('button', { name: /join with a code/i }))

    expect(await screen.findByText('NEW234')).toBeTruthy()
    expect(decodeURIComponent(screen.getByRole('link', { name: /share on whatsapp/i }).href)).toContain('NEW234')
    await userEvent.click(screen.getByRole('button', { name: /go to the book/i }))
    expect(await screen.findByRole('button', { name: /record a new page/i })).toBeTruthy()
    expect(JSON.parse(window.localStorage.getItem('aamche-dayaz-family')).token).toBe('claim-token')
  })

  it('does not offer Leave in settings', async () => {
    window.localStorage.setItem(
      'aamche-dayaz-family',
      JSON.stringify({
        token: 'editor-token',
        familyId: 'fam-1',
        familyName: 'Pangam',
        memberId: 'mem-1',
        memberName: 'Aai',
        role: 'editor',
      }),
    )
    render(<App />)
    await screen.findByRole('button', { name: /record a new page/i })
    await userEvent.click(screen.getByRole('button', { name: /^settings$/i }))

    expect(await screen.findByRole('heading', { name: /^settings$/i })).toBeTruthy()
    expect(screen.queryByRole('button', { name: /^leave$/i })).toBeNull()
    expect(screen.getByRole('button', { name: /^back$/i })).toBeTruthy()
  })

  it('returns to the help page when the family token is rejected', async () => {
    window.localStorage.setItem(
      'aamche-dayaz-family',
      JSON.stringify({
        token: 'old-token',
        familyId: 'fam-1',
        familyName: 'Pangam',
        memberId: 'mem-1',
        memberName: 'Aai',
        role: 'editor',
      }),
    )
    fetch.mockImplementation(async (url) => {
      if (String(url) === '/api/family' || String(url) === '/api/recordings') {
        return jsonResponse({ detail: 'Please open your family book again.' }, false, 401)
      }
      return jsonResponse({})
    })
    render(<App />)

    expect(await screen.findByRole('heading', { name: /how to get started/i })).toBeTruthy()
    expect(window.localStorage.getItem('aamche-dayaz-family')).toBeNull()
  })
})
