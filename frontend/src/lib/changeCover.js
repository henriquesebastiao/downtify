// Changing a song's or an album's cover by hand (downtify/web/routes/
// covers.py). Pure, so it's unit-testable.

/** The largest picture the server takes (cover_write.MAX_IMAGE_BYTES). */
export const MAX_COVER_BYTES = 15 * 1024 * 1024

const SOURCE_NAMES = {
  'youtube-music': 'YouTube Music',
  itunes: 'iTunes',
}

/** Where a picture to pick is from; `linkLabel` names a pasted address. */
export function coverSourceName(source, linkLabel) {
  return SOURCE_NAMES[source] ?? linkLabel
}

/** What the dialog is open for: one song. */
export function coverTargetForTrack(track) {
  return {
    files: [track.file],
    name: track.title,
    artist: track.albumArtist || track.artist || '',
    album: track.album || '',
    cover: track.cover || '',
    whole: false,
  }
}

/** What the dialog is open for: every song of an album. */
export function coverTargetForAlbum(album) {
  return {
    files: album.tracks.map((track) => track.file),
    name: album.title,
    artist: album.artist || '',
    album: album.title || '',
    cover: album.cover || '',
    whole: true,
  }
}

/** The search the dialog starts with: the album, or the song without one. */
export function coverQuery(target) {
  return [target.artist, target.album || target.name]
    .map((part) => String(part || '').trim())
    .filter(Boolean)
    .join(' ')
}

/** Why songs kept their cover, each reason once: 'Read-only file'. */
export function failureReasons(failed) {
  return [...new Set((failed || []).map((row) => row.error))]
    .filter(Boolean)
    .join('; ')
}
