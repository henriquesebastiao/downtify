// Complete album (issue #724): what the dialog shows for a library album's
// editions, from `GET /api/library/albums/complete` - see
// downtify/library/album_completion.py. The server sends the editions best
// pick first, each track marked `owned` when the library has it on this
// album, and already tagged as the library album's (album, album artist,
// year), so a download joins it instead of starting a second album. A track
// the album has at its place in another version (another length) is not
// `owned`: it carries `other_version` ({ library_file, duration }), is
// counted apart and is left unticked - replacing that file's audio is the
// way to the album's own version.
import { formatDuration } from './format'
import { normalizeTrack } from './library'

/** A track's key in the dialog: its place in the edition. */
export function trackKey(track, index) {
  return `${index}:${track?.song_id || track?.url || track?.name || ''}`
}

/** Whether the album has `track` in another version, not as listed. */
function inOtherVersion(track) {
  return Boolean(!track?.owned && track?.other_version?.library_file)
}

/**
 * `{ owned, total, missing, otherVersion }` tracks of an edition:
 * `otherVersion` those the album has in another version, `missing` the
 * rest of what it lacks.
 */
export function editionCounts(candidate) {
  const tracks = candidate?.tracks || []
  const owned = tracks.filter((track) => track.owned).length
  const otherVersion = tracks.filter(inOtherVersion).length
  return {
    owned,
    total: tracks.length,
    missing: tracks.length - owned - otherVersion,
    otherVersion,
  }
}

/**
 * The keys of the tracks the library doesn't have: ticked at first. Not
 * one the album has in another version - downloaded, it would sit next to
 * that file.
 */
export function missingKeys(candidate) {
  const keys = new Set()
  ;(candidate?.tracks || []).forEach((track, index) => {
    if (!track.owned && !inOtherVersion(track)) keys.add(trackKey(track, index))
  })
  return keys
}

/**
 * What a track the album has in another version says under its title:
 * the length of the library's file against the listed one. `''` for any
 * other track.
 */
export function otherVersionNote(track, t) {
  if (!inOtherVersion(track)) return ''
  return t('completeAlbum.otherVersion', {
    have: formatDuration(Number(track.other_version.duration)),
    listed: formatDuration(Number(track.duration)),
  })
}

/**
 * The library file that holds `track` in another version, as the track
 * object the Replace audio dialog works on; `null` when there is none.
 */
export function otherVersionTrack(track) {
  if (!inOtherVersion(track)) return null
  return normalizeTrack({
    file: track.other_version.library_file,
    title: track.name,
    artist: (track.artists || []).join('; '),
    artists: track.artists,
    album: track.album_name,
    album_artist: track.album_artist,
    compilation: track.compilation,
    track_number: track.track_number,
    duration: track.other_version.duration,
  })
}

/**
 * Which state the dialog is in: `loading`, `error`, `notFound` (no
 * catalogue lists the album), `complete` (the edition has nothing the
 * library lacks) or `missing` (also when all it lacks is there in another
 * version).
 */
export function completionState({ loading, error, result, candidate }) {
  if (loading || (!error && !result)) return 'loading'
  if (error) return 'error'
  if (!candidate) return 'notFound'
  const counts = editionCounts(candidate)
  return counts.owned < counts.total ? 'missing' : 'complete'
}

/**
 * The songs to queue for the ticked `selected` keys, in the edition's
 * order: the server's tracks as they are (already the album's), minus the
 * dialog's own fields. A track the library has is never sent.
 */
export function completionSongs(candidate, selected) {
  const songs = []
  ;(candidate?.tracks || []).forEach((track, index) => {
    if (track.owned || !selected?.has(trackKey(track, index))) return
    const song = { ...track, downtify_track_order: index }
    delete song.owned
    delete song.library_file
    delete song.other_version
    songs.push(song)
  })
  return songs
}

/** The edition picker's options: title, year and track count. */
export function editionOptions(candidates, t) {
  return (candidates || []).map((candidate, index) => ({
    value: index,
    label: [
      candidate.title,
      candidate.year,
      t('common.tracks', { count: candidate.track_count || 0 }),
    ]
      .filter(Boolean)
      .join(' · '),
  }))
}
