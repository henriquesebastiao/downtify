// Complete album (issue #724): what the dialog shows for a library album's
// editions, from `GET /api/library/albums/complete` - see
// downtify/library/album_completion.py. The server sends the editions best
// pick first, each track marked `owned` when the library has it on this
// album, and already tagged as the library album's (album, album artist,
// year), so a download joins it instead of starting a second album.

/** A track's key in the dialog: its place in the edition. */
export function trackKey(track, index) {
  return `${index}:${track?.song_id || track?.url || track?.name || ''}`
}

/** `{ owned, total, missing }` tracks of an edition. */
export function editionCounts(candidate) {
  const tracks = candidate?.tracks || []
  const owned = tracks.filter((track) => track.owned).length
  return { owned, total: tracks.length, missing: tracks.length - owned }
}

/** The keys of the tracks the library doesn't have: ticked at first. */
export function missingKeys(candidate) {
  const keys = new Set()
  ;(candidate?.tracks || []).forEach((track, index) => {
    if (!track.owned) keys.add(trackKey(track, index))
  })
  return keys
}

/**
 * Which state the dialog is in: `loading`, `error`, `notFound` (no
 * catalogue lists the album), `complete` (the edition has nothing the
 * library lacks) or `missing`.
 */
export function completionState({ loading, error, result, candidate }) {
  if (loading || (!error && !result)) return 'loading'
  if (error) return 'error'
  if (!candidate) return 'notFound'
  return editionCounts(candidate).missing ? 'missing' : 'complete'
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
