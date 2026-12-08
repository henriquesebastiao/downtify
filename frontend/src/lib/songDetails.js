// Song details (#394, item 3): what Downtify saved about one library file
// (GET /api/library/song-details) and how it matches in Navidrome (GET
// /api/library/song-details/navidrome) - see downtify/library/
// song_details.py. Pure, so it's tested without the dialog.

const MATCH_METHODS = ['path', 'tags', 'title_artist', 'title']
const SAVED_BY = ['content_key', 'filename', 'spotify_id']
export const CANDIDATE_CHECKS = ['path', 'title', 'artist', 'length']

const SPOTIFY_TRACK_ID = /^[A-Za-z0-9]{22}$/

/** The i18n key saying how Navidrome's song was matched to the file. */
export function matchMethodKey(method) {
  return MATCH_METHODS.includes(method)
    ? `songDetails.method.${method}`
    : 'songDetails.method.any'
}

/** The i18n key saying what found the saved Navidrome id. */
export function savedByKey(how) {
  return SAVED_BY.includes(how)
    ? `songDetails.savedBy.${how}`
    : 'songDetails.savedBy.earlier'
}

/** The Spotify page of a track id, or '' for anything else. */
export function spotifyTrackUrl(id) {
  return SPOTIFY_TRACK_ID.test(id || '')
    ? `https://open.spotify.com/track/${id}`
    : ''
}

/** "MP3 · 320 kbps · 44.1 kHz" from the file's tags; '' when unknown. */
export function formatLine(tags) {
  const parts = []
  if (tags?.codec) parts.push(String(tags.codec).toUpperCase())
  const kbps = Math.round((Number(tags?.bitrate) || 0) / 1000)
  if (kbps > 0) parts.push(`${kbps} kbps`)
  const khz = (Number(tags?.sample_rate) || 0) / 1000
  if (khz > 0) parts.push(`${Number(khz.toFixed(1))} kHz`)
  return parts.join(' · ')
}

/** `[{ key, ok }]` for one song Navidrome offered, in a fixed order;
 * a check it didn't run (no path or length to compare) is left out. */
export function candidateChecks(candidate) {
  const checks = candidate?.checks || {}
  return CANDIDATE_CHECKS.filter((key) => typeof checks[key] === 'boolean').map(
    (key) => ({ key, ok: checks[key] })
  )
}

/**
 * One line for the Navidrome check: `matched` (and the saved id, if any,
 * is the same song), `moved` (matched, but not the song saved before),
 * `savedGone` (the saved id isn't in Navidrome and nothing matches),
 * `noResults` (no search found anything) or `noMatch`.
 */
export function navidromeVerdict(check) {
  const matched = check?.match?.matched
  const saved = check?.saved
  if (matched) {
    if (saved?.id && saved.id !== matched.id) return 'moved'
    return 'matched'
  }
  if (saved?.id && !saved.found) return 'savedGone'
  const found = (check?.match?.queries || []).some((q) => q.found > 0)
  return found ? 'noMatch' : 'noResults'
}
