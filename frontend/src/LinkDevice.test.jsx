/**
 * Tests for linking another device to the same person, and signing devices out.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from './App.jsx'

const STORE = 'aamche-dayaz-family'
const me = { id: 'mem-1', name: 'Krupi', role: 'editor' }
let deviceCount
let replies

function jsonResponse(body, status = 200) {
  return { ok: status < 400, status, json: async () => body }
}

function signIn() {
  window.localStorage.setItem(
    STORE,
    JSON.stringify({
      token: 'laptop-token',
      familyId: 'fam-1',
      familyName: 'Pangam',
      memberId: 'mem-1',
      memberName: 'Krupi',
      role: 'editor',
    }),
  )
}

function callTo(url) {
  return fetch.mock.calls.find(([called]) => String(called) === url)
}

async function openSettings() {
  render(<App />)
  await screen.findByRole('button', { name: /record a new page/i })
  await userEvent.click(screen.getByRole('button', { name: /^settings$/i }))
  await screen.findByText(/krupi · editor/i)
}

async function openLinkScreen() {
  render(<App />)
  for (let step = 0; step < 5; step += 1) {
    await userEvent.click(screen.getByRole('button', { name: /^next$/i }))
  }
  await userEvent.click(screen.getByRole('button', { name: /already use this book on another device/i }))
}

beforeEach(() => {
  deviceCount = 1
  replies = {}
  window.localStorage.setItem('aamche-dayaz-language', 'en-IN')
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url, options) => {
      const reply = replies[`${options?.method || 'GET'} ${url}`]
      if (reply) return reply()
      if (String(url) === '/api/family') {
        return jsonResponse({
          family: { id: 'fam-1', name: 'Pangam' },
          members: [me],
          me,
          device_count: deviceCount,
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

describe('linking another device', () => {
  it('signs a new device in as the same person', async () => {
    replies['POST /api/families/link'] = () =>
      jsonResponse({ family_id: 'fam-1', family_name: 'Pangam', invite_code: null, member: me, token: 'phone-token' })
    await openLinkScreen()

    expect(screen.queryByLabelText(/your name/i)).toBeNull()
    await userEvent.type(screen.getByLabelText(/link code/i), 'k7mp4xq9')
    await userEvent.click(screen.getByRole('button', { name: /link another device/i }))

    expect(await screen.findByRole('button', { name: /record a new page/i })).toBeTruthy()
    expect(JSON.parse(callTo('/api/families/link')[1].body)).toEqual({ link_code: 'K7MP4XQ9' })
    const saved = JSON.parse(window.localStorage.getItem(STORE))
    expect(saved).toMatchObject({ token: 'phone-token', memberId: 'mem-1', role: 'editor' })
  })

  it('explains a code that does not work and goes back to the choices', async () => {
    replies['POST /api/families/link'] = () => jsonResponse({ detail: 'no' }, 404)
    await openLinkScreen()
    await userEvent.type(screen.getByLabelText(/link code/i), 'zzzzzzzz')
    await userEvent.click(screen.getByRole('button', { name: /link another device/i }))

    expect((await screen.findByRole('alert')).textContent).toMatch(/code did not work/i)
    expect(window.localStorage.getItem(STORE)).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: /^back$/i }))
    expect(screen.getByRole('button', { name: /join with a code/i })).toBeTruthy()
  })

  it('shows a link code and a warning in Settings', async () => {
    signIn()
    replies['POST /api/family/me/link-code'] = () => jsonResponse({ link_code: 'K7MP4XQ9' })
    await openSettings()
    await userEvent.click(screen.getByRole('button', { name: /link another device/i }))

    expect(await screen.findByText('K7MP4XQ9')).toBeTruthy()
    expect(screen.getByText(/do not share it/i)).toBeTruthy()
    expect(callTo('/api/family/me/link-code')[1].headers.get('X-Family-Token')).toBe('laptop-token')
  })

  it('hides the sign-out buttons when this is the only device', async () => {
    signIn()
    await openSettings()

    expect(screen.queryByRole('button', { name: /sign out on this device/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /sign out my other devices/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /^leave$/i })).toBeNull()
  })

  it('signs out this device without leaving the family', async () => {
    signIn()
    deviceCount = 2
    await openSettings()
    await userEvent.click(screen.getByRole('button', { name: /sign out on this device/i }))

    expect(await screen.findByRole('heading', { name: /how to get started/i })).toBeTruthy()
    expect(callTo('/api/family/me/device')[1].method).toBe('DELETE')
    expect(callTo('/api/family/me')).toBeUndefined()
    expect(window.localStorage.getItem(STORE)).toBeNull()
  })

  it('signs out the other devices and stays signed in here', async () => {
    signIn()
    deviceCount = 2
    replies['POST /api/family/me/link-code'] = () => jsonResponse({ link_code: 'K7MP4XQ9' })
    replies['DELETE /api/family/me/other-devices'] = () => {
      deviceCount = 1
      return jsonResponse({ status: 'signed_out' })
    }
    await openSettings()
    await userEvent.click(screen.getByRole('button', { name: /link another device/i }))
    await screen.findByText('K7MP4XQ9')
    await userEvent.click(screen.getByRole('button', { name: /sign out my other devices/i }))

    await vi.waitFor(() => {
      expect(screen.queryByRole('button', { name: /sign out my other devices/i })).toBeNull()
    })
    expect(screen.queryByText('K7MP4XQ9')).toBeNull()
    expect(JSON.parse(window.localStorage.getItem(STORE)).token).toBe('laptop-token')
  })
})
