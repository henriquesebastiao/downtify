// Deezer closed its keyless public API (January 2027, see
// downtify/metadata/deezer_access.py): what the notice at the top of
// every page shows, from GET /api/deezer/status.

const HIDDEN_KEY = 'downtify:deezerNoticeHidden'

// The notice for a status, or null: shown while Deezer is closed,
// unless this closing (its `since`) was hidden in this browser tab.
export function deezerNotice(status, hiddenSince = '') {
  if (!status?.closed) return null
  const since = status.since || ''
  if (hiddenSince && hiddenSince === since) return null
  return { since, nextTry: status.next_try || '' }
}

export function hiddenSince(storage = globalThis.sessionStorage) {
  try {
    return storage?.getItem(HIDDEN_KEY) || ''
  } catch {
    return ''
  }
}

export function hideNotice(since, storage = globalThis.sessionStorage) {
  try {
    storage?.setItem(HIDDEN_KEY, since || '')
  } catch {
    // Private mode without storage: it stays hidden until a reload.
  }
}

/**
 * A failed request for a Deezer link, once Deezer has closed its public
 * API (the server answers 410, see downtify/web/app.py): the same message
 * in the page's language, wherever the link was opened.
 */
export function sayLinksClosed(error, t) {
  const answer = error?.response
  if (answer?.status === 410 && answer.data?.detail) {
    answer.data.detail = t('deezerClosed.links')
  }
}
