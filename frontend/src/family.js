/**
 * Family session storage and API calls that send the family token.
 */
export const FAMILY_STORE = 'aamche-dayaz-family'
export const FAMILY_RETURN_STORE = 'aamche-dayaz-family-return'

let unauthorizedHandler = null

export function onUnauthorized(handler) {
  unauthorizedHandler = handler
}

export function readFamilySession() {
  try {
    const saved = JSON.parse(window.localStorage?.getItem(FAMILY_STORE) || 'null')
    return saved?.token ? saved : null
  } catch {
    return null
  }
}

export function saveFamilySession(session) {
  try {
    window.localStorage?.setItem(FAMILY_STORE, JSON.stringify(session))
  } catch {
    // The session still works for this visit if the browser cannot store it.
  }
}

export function clearFamilySession() {
  try {
    window.localStorage?.removeItem(FAMILY_STORE)
  } catch {
    // Nothing else to clear.
  }
}

export function readFamilyReturn() {
  try {
    const saved = JSON.parse(window.localStorage?.getItem(FAMILY_RETURN_STORE) || 'null')
    return saved?.token ? saved : null
  } catch {
    return null
  }
}

export function rememberFamilyReturn(session) {
  try {
    if (session?.token) window.localStorage?.setItem(FAMILY_RETURN_STORE, JSON.stringify(session))
  } catch {
    // Rejoining still works as a new member if the browser cannot store the earlier session.
  }
}

export function clearFamilyReturn() {
  try {
    window.localStorage?.removeItem(FAMILY_RETURN_STORE)
  } catch {
    // Nothing else to clear.
  }
}

export function sessionFromResponse(body) {
  return {
    token: body.token,
    familyId: body.family_id,
    familyName: body.family_name,
    memberId: body.member.id,
    memberName: body.member.name,
    role: body.member.role,
  }
}

export async function apiFetch(url, options = {}) {
  const session = readFamilySession()
  const headers = new Headers(options.headers || {})
  if (session?.token) headers.set('X-Family-Token', session.token)
  const response = await fetch(url, { ...options, headers })
  if (response.status === 401 && session) {
    clearFamilySession()
    unauthorizedHandler?.()
  }
  return response
}
