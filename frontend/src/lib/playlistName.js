// How a playlist's name on its service relates to the name the library
// lists it under. Pure, so it's unit-testable.

/**
 * A playlist name as it ends up on disk. Mirrors `m3u.sanitize_playlist_name`
 * in the backend: characters that are illegal in file names go, whitespace
 * collapses, and leading/trailing dots and spaces are trimmed.
 */
export function sanitizePlaylistName(name) {
  const cleaned = String(name || '')
    .replace(/[\\/:*?"<>|\x00-\x1f]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^\.+|\.+$/g, '')
    .trim()
  return cleaned || 'playlist'
}

/**
 * What two playlist names are compared by: a download batch keeps the
 * name the playlist has on Spotify ("Adele: Albums") while its M3U, and
 * so the Library, uses the sanitized one ("Adele Albums").
 */
export function playlistNameKey(name) {
  return sanitizePlaylistName(name).toLowerCase()
}
