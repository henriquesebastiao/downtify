// What put a queue job there (#394, item 8). The server keeps it on the
// song as `queued_by` ({kind, name?, url?}); Monitor's songs say it with
// `watch` instead (see lib/queueWatches.js).

/** Kinds the queue can name; a newer server's other kinds show nothing. */
const KINDS = new Set([
  'song',
  'playlist',
  'album',
  'csv',
  'doctor',
  'backup',
  'replace',
  'low_bitrate',
  'app',
])

/** Kinds whose line names the playlist, album or file. */
const NAMED = new Set(['playlist', 'album', 'csv'])

/** The `queued_by` of a song or a server job, or null. */
export function originOf(songOrJob) {
  const origin = songOrJob?.queued_by ?? songOrJob?.song?.queued_by
  if (!origin || typeof origin !== 'object') return null
  return KINDS.has(origin.kind) ? origin : null
}

/**
 * `{ key, params, url }` for the line under a queue row: `key` is under
 * `queue.queuedBy.` in the locale files, `url` the playlist or album to
 * open (only `https://` ones), or null when there is nothing to say.
 */
export function describeOrigin(origin) {
  if (!origin || !KINDS.has(origin.kind)) return null
  const name = String(origin.name || '').trim()
  const named = NAMED.has(origin.kind) && name
  const url = String(origin.url || '')
  return {
    key: named
      ? origin.kind
      : NAMED.has(origin.kind)
        ? `${origin.kind}Any`
        : origin.kind,
    params: named ? { name } : {},
    url: url.startsWith('https://') ? url : '',
  }
}
