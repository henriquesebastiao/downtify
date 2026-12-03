// Dragging library songs onto a playlist (the sidebar, Library ->
// Playlists): what a drag carries and who takes it. Pure, so the rules
// are unit-testable without a browser; model/trackDrag.js wires them to
// the drag events.

/**
 * The drag's own type. Only a drag that has it is offered to the
 * playlists, and the lists that reorder by dragging (a playlist's
 * Reorder, Up next) leave a drag that has it alone.
 */
export const TRACK_DRAG_TYPE = 'application/x-downtify-tracks'

/** Library paths, without blanks, junk or repeats, in their order. */
export function cleanFiles(files) {
  if (!Array.isArray(files)) return []
  const seen = new Set()
  const out = []
  for (const file of files) {
    if (typeof file !== 'string' || !file || seen.has(file)) continue
    seen.add(file)
    out.push(file)
  }
  return out
}

/** What a drag of `files` carries under TRACK_DRAG_TYPE. */
export function encodeTrackDrag(files) {
  return JSON.stringify({ files: cleanFiles(files) })
}

/** The files a drag carries; [] for anything that isn't one of ours. */
export function decodeTrackDrag(text) {
  if (typeof text !== 'string' || !text) return []
  try {
    return cleanFiles(JSON.parse(text)?.files)
  } catch {
    return []
  }
}

/**
 * Whether a drag is songs from a track list. While it is still on the
 * way only the types can be read (the data comes with the drop).
 */
export function carriesTracks(dataTransfer) {
  const types = dataTransfer?.types
  if (!types) return false
  return Array.from(types).includes(TRACK_DRAG_TYPE)
}

/**
 * The songs a drag from `track`'s row takes: the whole selection, in
 * the list's order, when the row is part of it; otherwise that one song.
 * A song a playlist repeats goes once.
 */
export function draggedTracks(track, tracks = [], selected = null) {
  if (!track?.file) return []
  if (!selected?.has?.(track.file)) return [track]
  const seen = new Set()
  const out = []
  for (const item of tracks) {
    if (!item?.file || !selected.has(item.file) || seen.has(item.file)) continue
    seen.add(item.file)
    out.push(item)
  }
  return out.length ? out : [track]
}

/**
 * What dropping songs on `playlist` does: 'like' on the user's liked
 * songs, 'add' on a Library playlist they may add songs to (their own,
 * or shared with them as an editor), '' where the server would refuse
 * (an imported playlist, someone else's view-only one).
 */
export function dropKind(playlist) {
  if (!playlist) return ''
  if (playlist.liked) return playlist.mine === false ? '' : 'like'
  return playlist.canEditTracks ? 'add' : ''
}

/**
 * The message once songs went to `name`: how many were added and, when
 * some were there already (and skipped), how many.
 */
export function addedMessage(t, { added = 0, already = 0, name = '' } = {}) {
  if (added && already) {
    return t('playlists.addedSome', { count: added, already, name })
  }
  if (added) return t('playlists.added', { count: added, name })
  return t('playlists.alreadyIn', { name })
}

/** The label on the drag image: the song's title, or how many. */
export function dragLabel(t, tracks) {
  if (tracks.length === 1) return tracks[0].title || tracks[0].file
  return t('common.tracks', { count: tracks.length })
}
