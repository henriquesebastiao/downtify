// The id this tab goes by on the server (its socket, its playback reports).
// It survives a reload, so the other devices keep seeing one player and not
// the old one beside the new. While the page lives the id is out of
// sessionStorage: a duplicated tab, which starts with a copy of it, finds
// none there and gets its own.
import { v4 as uuidv4 } from 'uuid'

export const TAB_ID_KEY = 'downtify-tab-id'

function storage() {
  try {
    return globalThis.sessionStorage || null
  } catch {
    return null
  }
}

/** This tab's id: the one it had before the reload, else a new one. */
export function takeTabId(target = globalThis.window) {
  let id = ''
  const forget = () => {
    try {
      storage()?.removeItem(TAB_ID_KEY)
    } catch {
      // No storage: a reload just gets a new id.
    }
  }
  try {
    id = storage()?.getItem(TAB_ID_KEY) || ''
  } catch {
    // Same.
  }
  forget()
  id ||= uuidv4()
  target?.addEventListener?.('pagehide', () => {
    try {
      storage()?.setItem(TAB_ID_KEY, id)
    } catch {
      // Same.
    }
  })
  // Back from the back/forward cache: the page lives again.
  target?.addEventListener?.('pageshow', (event) => {
    if (event.persisted) forget()
  })
  return id
}
