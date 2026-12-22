// AcoustID (identify songs by their sound): what the settings and the
// Library upgrade say about it. Pure, so it is unit-testable.

/** A `GET /api/acoustid` payload with every field present. */
export function normalizeAcoustid(payload) {
  const data = payload || {}
  return {
    enabled: Boolean(data.enabled),
    keySet: Boolean(data.key_set),
    keyHint: String(data.key_hint || ''),
    userKeySet: Boolean(data.user_key_set),
    userKeyHint: String(data.user_key_hint || ''),
    userKeyRequired: Boolean(data.user_key_required),
    fingerprinter: String(data.fingerprinter || ''),
    ready: Boolean(data.ready),
  }
}

/**
 * Why identifying by sound can't run yet, as an i18n key under
 * `upgrade.` (`''` when it can): turned off, no key, no user key once
 * AcoustID requires one, or no fingerprint tool on the server.
 */
export function acoustidBlocker(status) {
  if (!status.enabled) return 'acoustidOff'
  if (!status.keySet) return 'acoustidNoKey'
  if (status.userKeyRequired && !status.userKeySet) return 'acoustidNoUserKey'
  if (!status.fingerprinter) return 'acoustidNoTool'
  return ''
}

/** What makes fingerprints on the server, as an i18n key under `settings.`. */
export function fingerprinterKey(status) {
  if (status.fingerprinter === 'fpcalc') return 'acoustidToolFpcalc'
  if (status.fingerprinter === 'ffmpeg') return 'acoustidToolFfmpeg'
  return 'acoustidToolMissing'
}

/** A key as AcoustID issues them: letters, digits, `-` and `_`. */
export function looksLikeKey(value) {
  return /^[A-Za-z0-9_-]{4,64}$/.test(String(value || '').trim())
}

/**
 * What a `POST /api/acoustid/test` answer says, as `{ key }` (an i18n key
 * under `settings.`) or `{ text }` (the server's own words). A refused key
 * gets its own message, which says where the right one is.
 */
export function keyTestMessage(result) {
  if (result?.ok) return { key: 'acoustidKeyWorks' }
  if (result?.reason === 'invalid_key') return { key: 'acoustidKeyRefused' }
  if (result?.reason === 'invalid_user_key')
    return { key: 'acoustidUserKeyRefused' }
  if (result?.reason === 'user_key_required')
    return { key: 'acoustidUserKeyMissing' }
  return { text: String(result?.detail || '') }
}
