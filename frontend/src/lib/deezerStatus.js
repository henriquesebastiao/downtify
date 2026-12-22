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

// Whether the notice offers to take the star ratings from YouTube Music:
// to an admin whose Navidrome stars still come from Deezer.
export function offerYouTubeRatings({ admin, loaded, settings }) {
  return Boolean(
    admin &&
    loaded &&
    settings?.navidrome?.enabled &&
    settings.navidrome_ratings?.source === 'deezer'
  )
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
