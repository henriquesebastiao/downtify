// HTTP + WebSocket client for the Downtify backend.
import axios from 'axios'
import config from '/src/config.js'

import { v4 as uuidv4 } from 'uuid'

import { restoreParams } from '/src/lib/backups'
import { coverURL, fileURL, saveName } from '/src/lib/paths'
import { seedSeenVersion } from '/src/lib/whatsNew'
import { storedDeviceName } from '/src/lib/deviceName'

const API = axios.create({
  baseURL: `${config.PROTOCOL}//${config.BACKEND}:${config.PORT}${config.BASEURL}`,
})

const sessionID = uuidv4()

// ── Sign-in: a 401 anywhere means this browser has to sign in; a 403
// that something needs an admin is worth telling the user ─────────────
const unauthorizedListeners = new Set()
const forbiddenListeners = new Set()
API.interceptors.response.use(
  (response) => response,
  (error) => {
    const url = String(error?.config?.url || '')
    const status = error?.response?.status
    if (status === 401 && !url.startsWith('/api/auth/')) {
      for (const fn of unauthorizedListeners) fn()
    }
    if (
      status === 403 &&
      error?.response?.data?.detail === 'This needs an admin' &&
      !error?.config?.quiet
    ) {
      for (const fn of forbiddenListeners) fn()
    }
    return Promise.reject(error)
  }
)

/** Called when a request is refused for lack of sign-in. */
function onUnauthorized(fn) {
  unauthorizedListeners.add(fn)
  return () => unauthorizedListeners.delete(fn)
}

/** Called when a signed-in user's request needs an admin. */
function onForbidden(fn) {
  forbiddenListeners.add(fn)
  return () => forbiddenListeners.delete(fn)
}

// "What's new" starts from the version this browser last ran, before
// getVersion() overwrites it (lib/whatsNew.js).
try {
  seedSeenVersion(localStorage)
} catch {
  // No storage: the dialog just never shows.
}
// The running version, once known ('0.0.0' when it couldn't be read).
const versionReady = getVersion()

// ── WebSocket: progress events, reconnecting with backoff ────────────
const listeners = new Set()
const errorListeners = new Set()
const openListeners = new Set()
let socket = null
let retryDelay = 1000

function socketURL() {
  const port = config.PORT !== '' ? `:${config.PORT}` : ''
  return `${config.WS_PROTOCOL}//${config.BACKEND}${port}${config.BASEURL}/api/ws?client_id=${sessionID}`
}

function connect() {
  if (typeof WebSocket === 'undefined') return
  socket = new WebSocket(socketURL())
  socket.onopen = () => {
    retryDelay = 1000
    for (const fn of openListeners) fn()
  }
  socket.onmessage = (event) => {
    let data
    try {
      data = JSON.parse(event.data)
    } catch {
      return
    }
    for (const fn of listeners) fn(data, event)
  }
  socket.onerror = (event) => {
    for (const fn of errorListeners) fn(event)
  }
  socket.onclose = () => {
    // A restarted backend (container update) comes back on its own.
    setTimeout(connect, retryDelay)
    retryDelay = Math.min(retryDelay * 2, 30000)
  }
}

connect()

/** Subscribe to progress events; returns an unsubscribe function. */
function onMessage(fn) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

/** Run `fn` each time the socket (re)connects; returns an unsubscribe. */
function onOpen(fn) {
  openListeners.add(fn)
  return () => openListeners.delete(fn)
}

/** Send a JSON message on the open socket; false when it isn't open. */
function send(message) {
  if (!socket || socket.readyState !== 1) return false
  try {
    socket.send(JSON.stringify(message))
    return true
  } catch {
    return false
  }
}

function ws_onmessage(fn) {
  return onMessage((data, event) =>
    fn({ ...event, data: JSON.stringify(data) })
  )
}

function ws_onerror(fn) {
  errorListeners.add(fn)
  return () => errorListeners.delete(fn)
}

// Why downloads didn't come from slskd (admins), and starting it over.
function getSlskdMisses() {
  return API.get('/api/slskd/misses')
}

function resetSlskdMisses() {
  return API.delete('/api/slskd/misses')
}

// Songs that failed and haven't come in since: the Queue's "Still
// missing" tab (saved, so it outlives a reload).
function getStillMissing() {
  return API.get('/api/queue/missing')
}

function getVersion() {
  return API.get('/api/version')
    .then((res) => {
      const prevItem = localStorage.getItem('version')
      localStorage.setItem('version', res.data)
      if (prevItem && prevItem !== res.data) {
        // A new backend ships a new SPA build.
        location.reload()
      }
      return res.data
    })
    .catch(() => {
      localStorage.setItem('version', '0.0.0')
      return '0.0.0'
    })
}

// ── Search & resolve ─────────────────────────────────────────────────
function search(query) {
  return API.get('/api/songs/search', { params: { query } })
}

function searchAlbums(query) {
  return API.get('/api/albums/search', { params: { query } })
}

function searchArtists(query) {
  return API.get('/api/artists/search', { params: { query } })
}

// Deezer's own global "what's trending" chart - `{ tracks, albums, artists }`.
function getChart(limit = 25) {
  return API.get('/api/discover/chart', { params: { limit } })
}

// ── Finder (Deezer-only search and artist/album/track columns) ──────
// `{ songs, albums, artists }`, every row carrying its Deezer ids.
function finderSearch(query) {
  return API.get('/api/finder/search', { params: { query } })
}

function finderArtist(artistId, lang) {
  return API.get('/api/finder/artist', {
    params: { artist_id: artistId, lang },
  })
}

// An artist's songs, shaped like a Finder search (albums/artists empty).
function finderArtistSongs(artistId, name) {
  return API.get('/api/finder/artist/songs', {
    params: { artist_id: artistId, name },
  })
}

function finderArtistAlbums(artistId) {
  return API.get('/api/finder/artist/albums', {
    params: { artist_id: artistId },
  })
}

// `{ <album id>: <track count> }` - up to 50 ids at once.
function finderTrackCounts(albumIds) {
  return API.get('/api/finder/albums/track_counts', {
    params: { ids: albumIds.join(',') },
  })
}

function finderAlbum(albumId) {
  return API.get('/api/finder/album', { params: { album_id: albumId } })
}

// ── Similar tracks (YouTube Music) ───────────────────────────────
// Tracks similar to one track, by artist + title - see
// downtify/sources/providers.py. Needs no key.
function getSimilarTracks(artist, track, limit = 20) {
  return API.get('/api/similar/tracks', { params: { artist, track, limit } })
}

// A track's full audio as a fresh direct URL - the player behind a song
// that isn't downloaded yet. Short-lived: fetched on demand, never stored.
function getStreamUrl(videoId) {
  return API.get('/api/stream', { params: { video_id: videoId } })
}

// Start caching a video's audio on the server without waiting for it -
// how the player warms the next track up. Never fails the caller.
function prefetchStream(videoId) {
  return API.post('/api/stream/prefetch', { video_id: videoId })
}

// ── Artist photo & banner ───────────────────────────────────────────
function getArtistArt(name) {
  return API.get('/api/artists/art', { params: { name } })
}

// Saved photo/banner URLs for many artists in one call - used by the
// Library page's artist grid so it doesn't send one request per tile.
function getArtistArtBulk(names) {
  return API.post('/api/artists/art/bulk', { names })
}

function searchArtistArt(name) {
  return API.get('/api/artists/art/search', { params: { name } })
}

// `file` (a library track from Spotify) is the reliable way to find the
// artist; `name` is the fallback - an exact-name search - for artists
// none of whose tracks came from Spotify.
function getSpotifyArtistArtCandidate(file, kind, name = '') {
  return API.get('/api/artists/art/spotify_candidate', {
    params: { file, kind, name },
  })
}

function setArtistArtFromUrl(name, kind, imageUrl, source = '') {
  return API.post('/api/artists/art/from_url', {
    name,
    kind,
    image_url: imageUrl,
    source,
  })
}

// The file is sent as the raw request body rather than multipart
// form-data, so the backend doesn't need python-multipart just for this
// (same idea as uploadCookies below).
function uploadArtistArt(name, kind, file, source = '') {
  return API.post('/api/artists/art/upload', file, {
    params: { name, kind, source },
    headers: { 'Content-Type': file.type || 'application/octet-stream' },
  })
}

function deleteArtistArt(name, kind) {
  return API.delete('/api/artists/art', { params: { name, kind } })
}

// ── Artist profile: bio, social links, related artists, platform ids ──
function getArtistProfile(name) {
  return API.get('/api/artists/profile', { params: { name } })
}

// Seeds a brand-new artist's profile the first time it's needed - a
// no-op once a profile already exists, so it's safe to call on every
// visit to an artist's page instead of the plain GET above.
function ensureArtistProfile(name, lang, trackFiles) {
  return API.post('/api/artists/profile/ensure', {
    name,
    lang,
    track_files: trackFiles,
  })
}

// `source` picks whose biography text is saved: 'applemusic' or 'deezer'
// (no fallback to the other one), or 'auto' - Apple Music's, else Deezer's.
function fetchArtistBio(name, lang, source = 'auto') {
  return API.post('/api/artists/profile/bio', { name, lang, source })
}

// Just the bio text of one service ('applemusic' or 'deezer'), saving
// nothing - for loading it into an editor. Response: `{ bio }`.
function previewArtistBio(name, lang, source) {
  return API.post('/api/artists/profile/bio/preview', { name, lang, source })
}

function saveArtistBio(name, bio) {
  return API.put('/api/artists/profile/bio', { name, bio })
}

function saveArtistSocial(name, social) {
  return API.put('/api/artists/profile/social', { name, social })
}

function open(songURL) {
  return API.get('/api/song/url', { params: { url: songURL } })
}

function resolveUrl(url) {
  return API.get('/api/url/resolve', { params: { url } })
}

function artistTopSongs(url) {
  return API.get('/api/artists/top_songs/url', { params: { url } })
}

// The first five Spotify top songs of a library artist, from the file the
// backend keeps per artist (made or refreshed when missing or a week old).
// Same shape as artistTopSongs, plus `fetched_at` and `stale`.
function artistTopSongsSaved(name) {
  return API.get('/api/artists/top_songs/spotify', { params: { name } })
}

// ── Downloads ────────────────────────────────────────────────────────
function download(songURL) {
  const url = typeof songURL === 'string' ? songURL : songURL.url
  const hints = typeof songURL === 'string' ? undefined : songURL
  return API.post('/api/download/url', hints, {
    params: { url, client_id: sessionID },
  })
}

function downloadBatch(payload) {
  return API.post('/api/download/batch', payload)
}

function downloadAlbum(url) {
  return API.post('/api/download/album', null, { params: { url } })
}

function downloadCsv(payload) {
  return API.post('/api/download/csv', payload)
}

// ── Playlist download tracking ───────────────────────────────────────
function getIncompletePlaylists() {
  return API.get('/api/playlists/incomplete')
}

function getPlaylistBatches() {
  return API.get('/api/playlists/batches')
}

function getPlaylistBatchDetails(spotifyPlaylistId, { tracks = true } = {}) {
  return API.get(
    `/api/playlists/batches/${encodeURIComponent(spotifyPlaylistId)}`,
    { params: tracks ? {} : { tracks: false } }
  )
}

function downloadMissingPlaylistTracks(payload) {
  return API.post('/api/playlists/incomplete/download-missing', payload)
}

// Add the playlist's songs the library already holds (another name,
// another folder) without downloading them: `{ linked, missing_count }`.
function linkExistingPlaylistTracks(spotifyPlaylistId) {
  return API.post(
    `/api/playlists/batches/${encodeURIComponent(spotifyPlaylistId)}/link-existing`
  )
}

function deletePlaylistBatch(spotifyPlaylistId) {
  return API.delete(
    `/api/playlists/batches/${encodeURIComponent(spotifyPlaylistId)}`
  )
}

function check_for_update() {
  return API.get('/api/check_update')
}

// ── Library ──────────────────────────────────────────────────────────
function listDownloads(forceRefresh = false) {
  return API.get('/list', {
    params: forceRefresh ? { refresh: true } : {},
  })
}

function listPlaylists() {
  return API.get('/playlists')
}

function listTracks(params = {}) {
  return API.get('/tracks', { params })
}

function getLibrarySummary() {
  return API.get('/api/library/summary')
}

function getLibraryAlbums() {
  return API.get('/api/library/albums')
}

function getLibraryArtists() {
  return API.get('/api/library/artists')
}

// What admins hid from users (downtify/library/visibility.py).
function getLibraryVisibility() {
  return API.get('/api/library/visibility')
}

function updateLibraryVisibility(action, items) {
  return API.post('/api/library/visibility', { action, items })
}

function lookupLibrarySongs(songs) {
  return API.post('/api/library/lookup', { songs })
}

function getLyrics(file) {
  return API.get('/lyrics', { params: { file } })
}

// Move a song's time-synced lyrics later (> 0) or sooner (< 0), saved in
// its .lrc and tags (issue #663).
function shiftLyrics(file, offsetMs) {
  return API.post('/api/library/lyrics/offset', { file, offset_ms: offsetMs })
}

function deleteDownload(file) {
  return API.delete('/delete', { params: { file } })
}

function downloadExclusions() {
  return API.get('/api/v1/download-policy/exclusions')
}
function excludeDownload(song) {
  return API.post('/api/v1/download-policy/exclusions', song)
}
function resumeDownload(id) {
  return API.delete(
    '/api/v1/download-policy/exclusions/' + encodeURIComponent(id)
  )
}

function trashCapabilities() {
  return API.get('/api/v1/library/trash/capabilities')
}
async function trashPreview(files) {
  const started = await API.post('/api/v1/library/trash/preview', { files })
  for (let attempt = 0; attempt < 1800; attempt++) {
    const result = await API.get(
      '/api/v1/library/trash/preview/' +
        encodeURIComponent(started.data.request_id)
    )
    if (result.data.state === 'ready') return { data: result.data.preview }
    if (result.data.state === 'failed') {
      const error = new Error('preview_unavailable')
      error.response = {
        data: { detail: { code: result.data.error || 'preview_unavailable' } },
      }
      throw error
    }
    await new Promise((resolve) => setTimeout(resolve, 1000))
  }
  throw new Error('preview_unavailable')
}
function trashConfirm(confirmation) {
  return API.post('/api/v1/library/trash/confirm', { confirmation })
}
function trashList(params) {
  return API.get('/api/v1/library/trash', { params })
}
function trashRestore(ids) {
  return API.post('/api/v1/library/trash/restore', { ids })
}
function trashRetry(ids) {
  return API.post('/api/v1/library/trash/retry', { ids })
}
function trashExclusions() {
  return API.get('/api/v1/library/trash/exclusions')
}
function trashAllowDownload(ids) {
  return API.post('/api/v1/library/trash/allow-download', { ids })
}

function deleteDownloadsBatch(files) {
  return API.delete('/delete/batch', { data: { files } })
}

// Two steps: the selection is POSTed (too long for a URL), then the
// browser navigates to the ticket so the ZIP lands in its downloads
// folder instead of being buffered in memory by fetch.
function prepareLibraryArchive(files) {
  return API.post('/api/library/archive', { files })
}

// ── Notifications (Settings; downtify/web/routes/notifications.py) ───────
function getNotifications() {
  return API.get('/api/notifications')
}

function saveNotifications(body) {
  return API.put('/api/notifications', body)
}

function testNotification(channel, settings) {
  return API.post(
    `/api/notifications/test/${encodeURIComponent(channel)}`,
    { channel: settings },
    { timeout: 30000 }
  )
}

// ── Backups (Settings > Server; downtify/web/routes/backups.py) ──────────
function getBackups() {
  return API.get('/api/backups')
}

function createBackup() {
  return API.post('/api/backups', null, { timeout: 0 })
}

/** `hours`: 0 (off), 24, 72 or 168. */
function setBackupSchedule(hours) {
  return API.put('/api/backups/schedule', { interval_hours: Number(hours) })
}

/** Export diagnostics: a text file for a bug report, secrets removed. */
function diagnosticsExportURL() {
  return '/api/diagnostics/export'
}

function backupDownloadURL(name) {
  return `/api/backups/${encodeURIComponent(name)}`
}

/** `parts`: `{settings, watches, songs}` - what to bring back. */
function restoreBackup(name, parts) {
  return API.post(`/api/backups/${encodeURIComponent(name)}/restore`, null, {
    params: restoreParams(parts),
    timeout: 0,
  })
}

// The backup file is sent as the raw request body, like cookies.txt.
function restoreBackupFile(file, parts) {
  return API.post('/api/backups/restore', file, {
    params: restoreParams(parts),
    headers: { 'Content-Type': 'application/octet-stream' },
    timeout: 0,
  })
}

function libraryArchiveURL(token) {
  return `/api/library/archive/${encodeURIComponent(token)}`
}

function deleteLibraryPlaylist(playlistName) {
  return API.delete('/api/library/playlist', {
    params: { playlist_name: playlistName },
  })
}

function createLibraryPlaylist(name) {
  return API.post('/api/library/playlists', { name })
}

function uploadLibraryPlaylistCover(name, file, contentType) {
  return API.put('/api/library/playlists/cover', file, {
    params: { name },
    headers: { 'Content-Type': contentType },
  })
}

function removeLibraryPlaylistCover(name) {
  return API.delete('/api/library/playlists/cover', { params: { name } })
}

function discoverExternalPlaylists() {
  return API.get('/api/library/playlists/external')
}

function importExternalPlaylists(selected) {
  return API.post('/api/library/playlists/external', { selected })
}

function getTrackLoudness(file) {
  return API.get('/api/library/loudness', {
    params: { file },
    timeout: 1500,
    quiet: true,
  })
}

const radioSettingsPath = '/api/v1/radio/settings'
const radioSettingsRequest = {
  timeout: 6000,
  headers: { 'X-Downtify-Radio': '1' },
}

function getRadioSettings() {
  return API.get(radioSettingsPath, radioSettingsRequest)
}

function saveRadioSettings(change) {
  return API.post(radioSettingsPath, change, radioSettingsRequest)
}

function checkRadioConnection() {
  return API.post(radioSettingsPath + '/check', {}, radioSettingsRequest)
}

function getRadioStatus() {
  return API.get('/api/v1/radio', radioSettingsRequest)
}

function prepareRadio() {
  return API.post(
    '/api/v1/radio/wake',
    {},
    { ...radioSettingsRequest, timeout: 26000 }
  )
}

function getLoudnessStatus() {
  return API.get('/api/library/loudness/status', { quiet: true })
}

function controlLoudness(action) {
  return API.post(`/api/library/loudness/${action}`)
}

// `removeEntries`: [{file, occurrence}], one copy each of a song the
// playlist repeats (`remove` takes every copy). `allowDuplicates` adds
// a song the playlist already has again.
function editLibraryPlaylistTracks(
  name,
  {
    add = [],
    remove = [],
    removeEntries = [],
    allowDuplicates = false,
    sourcePlaylistUrl = '',
  } = {}
) {
  return API.post('/api/library/playlists/tracks', {
    name,
    add,
    remove,
    ...(removeEntries.length ? { remove_entries: removeEntries } : {}),
    ...(allowDuplicates ? { allow_duplicates: true } : {}),
    ...(sourcePlaylistUrl ? { source_playlist_url: sourcePlaylistUrl } : {}),
  })
}

// Every song of the playlist, repeats included, in its new place.
function reorderLibraryPlaylist(name, files) {
  return API.put('/api/library/playlists/order', { name, files })
}

function renameLibraryPlaylist(name, newName, resetDisplayName = false) {
  return API.post('/api/library/playlists/rename', {
    name,
    new_name: newName,
    reset_display_name: resetDisplayName,
  })
}

// `editors`: who of `sharedWith` may also add and remove songs (Library
// playlists only); left out, the current editors still listed stay.
function setPlaylistVisibility(name, visibility, sharedWith = [], editors) {
  return API.put('/api/library/playlists/visibility', {
    name,
    visibility,
    shared_with: sharedWith,
    ...(editors ? { editors } : {}),
  })
}

function setPlaylistFavorite(name, favorite) {
  return API.put('/api/library/playlists/favorite', { name, favorite })
}

// Saved links (issue #731): playlist and album links kept to stream.
// With `url`, only the saved link that is that playlist or album.
function getSavedLinks(url = '') {
  return API.get('/api/library/saved-links', {
    params: url ? { url } : {},
  })
}

function saveLink({ url, name = '', cover = '' }) {
  return API.put('/api/library/saved-links', { url, name, cover })
}

function removeSavedLink(url) {
  return API.delete('/api/library/saved-links', { params: { url } })
}

function copyLibraryPlaylist(name, newName = '') {
  return API.post('/api/library/playlists/copy', {
    name,
    new_name: newName,
  })
}

function detachLibraryPlaylist(name) {
  return API.post('/api/library/playlists/detach', { name })
}

// What the playlist page filters by: who fetched each song and which ones
// Navidrome hasn't matched - see downtify/downloads/file_providers.py.
function getPlaylistDetails(name) {
  return API.get('/api/library/playlists/details', { params: { name } })
}

function getPlaylistDiagnostics(name) {
  return API.get('/api/library/playlists/diagnostics', { params: { name } })
}

// Songs hidden from an imported playlist (they stay out when its watch
// or link brings them back).
function getHiddenPlaylistSongs(name) {
  return API.get('/api/library/playlists/hidden', { params: { name } })
}

function changeHiddenPlaylistSongs(name, { hide = [], show = [] } = {}) {
  return API.post('/api/library/playlists/hidden', { name, hide, show })
}

function followPlaylist(name) {
  return API.post('/api/v1/playlists/follow', { name })
}

function unfollowPlaylist(name) {
  return API.delete('/api/v1/playlists/follow', { params: { name } })
}

function markPlaylistSeen(name) {
  return API.post('/api/v1/playlists/seen', { name })
}

function listShareableUsernames() {
  return API.get('/api/v1/usernames')
}

function reconcileLibrary() {
  return API.post('/api/library/reconcile')
}

function syncExternalLibrary(folders) {
  return API.post('/api/library/external/sync', { folders })
}

function getExternalSync() {
  return API.get('/api/library/external/sync')
}

function unmapExternalFolder(folder) {
  return API.post('/api/library/external/unmap', { folder })
}

// ── Liked songs ──────────────────────────────────────────────────────
function getLikes() {
  return API.get('/api/likes')
}

// Idempotent: sending the state you want twice changes nothing.
function setLike(file, liked) {
  return API.put('/api/likes', { file, liked })
}

function clearLikes() {
  return API.post('/api/likes/clear')
}

// ── Sign-in, paired apps and the server's identity ─────────────────
function getAuthStatus() {
  return API.get('/api/auth/status')
}

function login(username, password) {
  return API.post('/api/auth/login', { username, password })
}

function logout() {
  return API.post('/api/auth/logout')
}

// ── Your account ──────────────────────────────────────────────────────
function getMe() {
  return API.get('/api/me')
}

function renameMe(username) {
  return API.patch('/api/me', { username })
}

function changeMyPassword(currentPassword, newPassword) {
  return API.put('/api/me/password', {
    current_password: currentPassword,
    new_password: newPassword,
  })
}

function setPreferences(prefs) {
  return API.put('/api/me/preferences', prefs)
}

function signOutEverywhere() {
  return API.post('/api/me/sign-out-everywhere')
}

// ── Users and activity (admins) ───────────────────────────────────────
function listUsers() {
  return API.get('/api/users')
}

function createUser(user) {
  return API.post('/api/users', user)
}

function updateUser(id, changes) {
  return API.patch(`/api/users/${encodeURIComponent(id)}`, changes)
}

function deleteUser(id) {
  return API.delete(`/api/users/${encodeURIComponent(id)}`)
}

/** A library song's music video: `{video, url}`, 404 when it has none. */
function getMusicVideo(file) {
  return API.get('/api/music-video', { params: { file }, quiet: true })
}

/** Every saved music video whose song you can see (Library → Videos). */
function getMusicVideos() {
  return API.get('/api/music-videos')
}

/** YouTube Music's music videos for a search, each with the library song
 * it belongs to (`library`, or null). */
function searchMusicVideos(query) {
  return API.get('/api/music-video/search', { params: { query } })
}

/** Where a music video's preview plays from (fetched once by the server). */
function musicVideoPreviewURL(videoId, seconds = 0) {
  const params = new URLSearchParams({ video_id: videoId })
  if (Number(seconds) > 0) params.set('duration', String(seconds))
  return `/api/music-video/preview?${params}`
}

/** The song a music video belongs to, as a row to download (it carries
 * `music_video_id`, so the video follows the song); 404 when none. */
function musicVideoSong(video) {
  const params = new URLSearchParams({
    title: video.song_title || video.title || '',
    video_id: video.video_id || '',
  })
  for (const artist of video.song_artists || video.artists || []) {
    params.append('artist', artist)
  }
  if (video.duration_seconds) {
    params.set('duration', String(video.duration_seconds))
  }
  return API.get(`/api/music-video/song?${params}`)
}

/** Save a music video next to the library song `file` (waits for it). */
function downloadMusicVideo(videoId, file) {
  return API.post('/api/music-video/download', { video_id: videoId, file })
}

function getUserStats() {
  return API.get('/api/users/stats')
}

// ── Storage quotas (downtify/web/routes/storage_quota.py) ────────────────
function getMyStorage() {
  return API.get('/api/me/storage')
}

function getUsersStorage() {
  return API.get('/api/users/storage')
}

/** `quotaBytes`: bytes, or null for no default. */
function setDefaultStorageQuota(quotaBytes) {
  return API.put('/api/users/storage/default', { quota_bytes: quotaBytes })
}

/** `quotaBytes`: bytes, -1 for unlimited, null to follow the default. */
function setUserStorageQuota(id, quotaBytes) {
  return API.put(`/api/users/${encodeURIComponent(id)}/storage`, {
    quota_bytes: quotaBytes,
  })
}

function resetUserStorage(id) {
  return API.post(`/api/users/${encodeURIComponent(id)}/storage/reset`)
}

function getActivity(params = {}) {
  return API.get('/api/activity', { params })
}

function getNowPlaying() {
  return API.get('/api/activity/now')
}

/** Tell the server what this tab plays (for the admins' Activity page). */
function reportPlayback(report) {
  return API.post('/api/activity/playback', named(report), { quiet: true })
}

/** `body` with the name the user gave this device, when there is one. */
function named(body) {
  const device_name = storedDeviceName()
  return device_name ? { ...body, device_name } : body
}

/** This account's players (other tabs, the apps), for "Continue here". */
function getPlaybackSessions() {
  return API.get('/api/playback/sessions', {
    params: { player: sessionID },
    quiet: true,
  })
}

/** Tell the player of session `id` that this tab took over (it pauses). */
function transferPlayback(id) {
  return API.post('/api/playback/transfer', named({ id }), { quiet: true })
}

/**
 * Drive the player `id` of this account: `action` is play, pause, next,
 * previous, seek (`extra.position`) or load (`extra.queue`, optional
 * `extra.position`).
 */
function playbackCommand(id, action, extra = {}) {
  return API.post('/api/playback/command', named({ id, action, ...extra }), {
    quiet: true,
  })
}

/** The account's synchronized-playback group, or `null` (data). */
function getPlaybackSync() {
  return API.get('/api/playback/sync', { quiet: true })
}

/** Start (or replace) the group: `leader` and `members` are session ids. */
function startPlaybackSync(leader, members) {
  return API.post('/api/playback/sync', { leader, members }, { quiet: true })
}

/** Take the member of session `id` out of the group (the leader ends it). */
function leavePlaybackSync(id) {
  return API.post('/api/playback/sync/leave', { id }, { quiet: true })
}

/**
 * Ask to become the group's leader: accepted once the leader went quiet, or
 * at once with `{ take: true }` (the device the user touches leads).
 */
function leadPlaybackSync(id, { take = false, claim = false } = {}) {
  const body = claim ? { id, claim: true } : take ? { id, take: true } : { id }
  return API.post('/api/playback/sync/lead', body, { quiet: true })
}

/** Only these members (`ids`, or `'all'`) sound; the others follow muted. */
function outputPlaybackSync(ids) {
  return API.post('/api/playback/sync/output', { ids }, { quiet: true })
}

/** End the group for everyone. */
function stopPlaybackSync() {
  return API.delete('/api/playback/sync', { quiet: true })
}

function listDevices() {
  return API.get('/api/auth/devices')
}

function renameDevice(id, name) {
  return API.patch(`/api/auth/devices/${encodeURIComponent(id)}`, { name })
}

function revokeDevice(id) {
  return API.delete(`/api/auth/devices/${encodeURIComponent(id)}`)
}

function revokeAll() {
  return API.post('/api/auth/revoke-all')
}

function startPairing() {
  return API.post('/api/auth/pairing')
}

function getPairing(id) {
  return API.get(`/api/auth/pairing/${encodeURIComponent(id)}`)
}

function cancelPairing(id) {
  return API.delete(`/api/auth/pairing/${encodeURIComponent(id)}`)
}

function getServerInfo() {
  return API.get('/api/server/info')
}

function renameServer(name) {
  return API.patch('/api/server', { name })
}

// ── Low-bitrate report (downtify/web/routes/low_bitrate.py) ───────────
function lowBitrateReport(threshold) {
  return API.get('/api/library/low-bitrate', { params: { threshold } })
}

function lowBitrateSearch(files, includeLossless = false) {
  return API.post('/api/library/low-bitrate/search', {
    files,
    include_lossless: includeLossless,
  })
}

// `items` is [{ file, candidate }]: a candidate id a search returned.
function lowBitrateReplace(items) {
  return API.post('/api/library/low-bitrate/replace', { items })
}

function lowBitrateForget(files) {
  return API.post('/api/library/low-bitrate/forget', { files })
}

// ── Wrong songs (downtify/web/routes/wrong_songs.py) ──
const WRONG_SONGS = '/api/library/wrong-songs'

function wrongSongsStatus() {
  return API.get(WRONG_SONGS)
}

// `tab`: review | replace | correct.
function wrongSongsRows(tab, offset = 0, limit = 50) {
  return API.get(`${WRONG_SONGS}/songs`, { params: { tab, offset, limit } })
}

// `decision`: correct | wrong | undo.
function wrongSongsDecide(file, decision) {
  return API.post(`${WRONG_SONGS}/decide`, { file, decision })
}

function wrongSongsCheck() {
  return API.post(`${WRONG_SONGS}/check`)
}

function wrongSongsListen() {
  return API.post(`${WRONG_SONGS}/listen`)
}

// No `files`: every song marked wrong.
function wrongSongsReplace(files = null) {
  return API.post(`${WRONG_SONGS}/replace`, files ? { files } : {})
}

// `which`: check | listen | replace.
function wrongSongsStop(which) {
  return API.post(`${WRONG_SONGS}/stop`, { which })
}

// ── Upgrade YouTube downloads (downtify/web/routes/youtube_upgrade.py) ──
const YOUTUBE_UPGRADE = '/api/library/youtube-upgrade'

function youtubeUpgradeStatus() {
  return API.get(YOUTUBE_UPGRADE)
}

// `status`: waiting | upgraded | failed | fine | missing.
// `reason`: only the failed files with that reason.
function youtubeUpgradeFiles(status, limit = 200, reason = null) {
  return API.get(`${YOUTUBE_UPGRADE}/files`, {
    params: reason ? { status, limit, reason } : { status, limit },
  })
}

function youtubeUpgradeStart() {
  return API.post(`${YOUTUBE_UPGRADE}/start`)
}

function youtubeUpgradeStop() {
  return API.post(`${YOUTUBE_UPGRADE}/stop`)
}

// No `reasons`: every failed file trying again could help.
function youtubeUpgradeRetry(reasons = null) {
  return API.post(`${YOUTUBE_UPGRADE}/retry`, reasons ? { reasons } : {})
}

function youtubeUpgradeNightly(on) {
  return API.put(`${YOUTUBE_UPGRADE}/nightly`, { on })
}

// Recheck songs with no slskd copy. `which`: all | before | different;
// `before`: an ISO instant, for `before`.
function youtubeRecheckCount(which, before = null) {
  return API.get(`${YOUTUBE_UPGRADE}/recheck`, {
    params: before ? { which, before } : { which },
  })
}

function youtubeRecheckStart(which, before = null) {
  return API.post(
    `${YOUTUBE_UPGRADE}/recheck`,
    before ? { which, before } : { which }
  )
}

// ── Song details (admins) ─────────────────────────────────────────
// What Downtify saved about one library file.
function getSongDetails(file) {
  return API.get('/api/library/song-details', { params: { file } })
}

// Ask Navidrome now how that file matches (a few searches).
function checkSongInNavidrome(file) {
  return API.get('/api/library/song-details/navidrome', { params: { file } })
}

// ── Replacing a track's audio ─────────────────────────────────────
function getReplaceCandidates(file, query = '') {
  return API.get('/api/library/replace/candidates', {
    params: { file, query },
  })
}

function replaceAudio(file, videoId) {
  return API.post('/api/library/replace', { file, video_id: videoId })
}

// The audio file is sent as the raw request body (no multipart, like
// uploadArtistArt); its name tells the server its format.
function replaceAudioFromFile(file, upload, onProgress) {
  return API.post('/api/library/replace/upload', upload, {
    params: { file, name: upload.name },
    headers: { 'Content-Type': 'application/octet-stream' },
    timeout: 0,
    onUploadProgress: (event) => {
      if (onProgress && event.total) onProgress(event.loaded / event.total)
    },
  })
}

// Whether downloads leave a hand-replaced file alone, and lifting that.
function getHandReplaced(file) {
  return API.get('/api/library/replace/protected', { params: { file } })
}

function forgetHandReplaced(file) {
  return API.delete('/api/library/replace/protected', { params: { file } })
}

// Mark (or unmark) an album's tracks as a Various Artists compilation:
// rewrites their album-artist tag and compilation flag in place.
function setAlbumCompilation(files, compilation) {
  return API.post('/api/library/compilation', { files, compilation })
}

// A library album's editions and the songs it is missing (Complete
// album) - see downtify/library/album_completion.py.
function getAlbumCompletion(artist, album) {
  return API.get('/api/library/albums/complete', { params: { artist, album } })
}

function getServerPort() {
  return API.get('/api/server/port')
}

/** Save the port; `restart` restarts the server on it right away. */
function setServerPort(port, restart = false) {
  return API.put('/api/server/port', { port: Number(port), restart })
}

// ── Discover ───────────────────────────────────────────────────────
// `library`: [{ name, tracks, liked }] per library artist.
function getDiscover(library) {
  return API.post('/api/discover', { library })
}

// A 30 s clip from Deezer for a song with no `preview_url` of its own.
function findPreview({ artist, title, duration }) {
  return API.get('/api/preview', { params: { artist, title, duration } })
}

// Where to buy a song (`title`), an album or an artist's music, in the
// `country` store - see downtify/discovery/buy_links.py.
function getBuyLinks({ artist, title = '', album = '', country = '' }) {
  return API.get('/api/buy', { params: { artist, title, album, country } })
}

// Albums and playlists in two answers: Deezer's first (quick), then what
// Spotify adds, matched to Deezer - see downtify/discovery/discover.py.
function getDiscoverDeezerCollections(payload) {
  return API.post('/api/discover/collections/deezer', payload)
}

function getDiscoverSpotifyCollections(payload) {
  return API.post('/api/discover/collections/spotify', payload)
}

// A library song that played long enough: Discover counts it, and it
// goes into the account's play history (the Stats page). `listen` is
// `listenReport(track).body` (lib/stats.js), or just an artist's name.
function recordListen(listen) {
  const body = typeof listen === 'string' ? { artist: listen } : listen
  return API.post('/api/discover/listens', body)
}

function clearListens() {
  return API.delete('/api/discover/listens')
}

function getBlockedArtists() {
  return API.get('/api/discover/blocked')
}

function blockArtist(name) {
  return API.post('/api/discover/blocked', { name })
}

function unblockArtist(name) {
  return API.delete('/api/discover/blocked', { params: { name } })
}

// ── Podcasts ───────────────────────────────────────────────────────
function resolvePodcast(url) {
  return API.post('/api/podcasts/resolve', { url })
}

function searchPodcasts(q) {
  return API.get('/api/podcasts/search', { params: { q } })
}

function subscribePodcast(payload) {
  return API.post('/api/podcasts/subscribe', payload)
}

function listPodcastShows() {
  return API.get('/api/podcasts/shows')
}

function getPodcastShow(showId) {
  return API.get(`/api/podcasts/shows/${showId}`)
}

function listPodcastEpisodes(showId, includeDismissed = false) {
  return API.get(`/api/podcasts/shows/${showId}/episodes`, {
    params: { include_dismissed: includeDismissed },
  })
}

function updatePodcastShow(showId, updates) {
  return API.patch(`/api/podcasts/shows/${showId}`, updates)
}

function deletePodcastShow(showId, keepFiles = false) {
  return API.delete(`/api/podcasts/shows/${showId}`, {
    params: { keep_files: keepFiles },
  })
}

function downloadPodcastEpisode(episodeId) {
  return API.post(`/api/podcasts/episodes/${episodeId}/download`)
}

function deletePodcastEpisode(episodeId) {
  return API.delete(`/api/podcasts/episodes/${episodeId}`)
}

// Throttled by the caller; idempotent, so a retried tick is harmless.
function setPodcastPlayback(episodeId, payload) {
  return API.put(`/api/podcasts/episodes/${episodeId}/playback`, payload)
}

// ── Library upgrade ──────────────────────────────────────────────────
function getLibraryUpgrade() {
  return API.get('/api/library/upgrade')
}

function getLibraryUpgradeJobs(params = {}) {
  return API.get('/api/library/upgrade/jobs', { params })
}

function scanLibraryUpgrade(options = {}) {
  return API.post('/api/library/upgrade/scan', options)
}

function startLibraryUpgrade(categories) {
  return API.post('/api/library/upgrade/start', { categories })
}

function pauseLibraryUpgrade() {
  return API.post('/api/library/upgrade/pause')
}

function resumeLibraryUpgrade() {
  return API.post('/api/library/upgrade/resume')
}

function cancelLibraryUpgrade() {
  return API.post('/api/library/upgrade/cancel')
}

// Music videos a lookup found for songs without one, not downloaded yet.
function getUpgradeMusicVideos() {
  return API.get('/api/library/upgrade/music-videos')
}

// `{ files }` or `{ all: true }`: take them off that list.
function discardUpgradeMusicVideos(body) {
  return API.post('/api/library/upgrade/music-videos/discard', body)
}

// The saved music videos a check listed: not their song's music video.
function getFlaggedMusicVideos() {
  return API.get('/api/library/upgrade/music-videos/flagged')
}

function removeFlaggedMusicVideos(body) {
  return API.post('/api/library/upgrade/music-videos/remove', body)
}

function keepFlaggedMusicVideos(body) {
  return API.post('/api/library/upgrade/music-videos/keep', body)
}

// ── AcoustID (admins): identify songs by their sound ─────────────────
// The key is saved apart from the settings and never sent back.
function getAcoustid() {
  return API.get('/api/acoustid')
}

function setAcoustidKey(key) {
  return API.put('/api/acoustid/key', { key })
}

function testAcoustid() {
  return API.post('/api/acoustid/test')
}

// ── yt-dlp updates (admins): Settings > Sources > YouTube ─────────────
function getYtdlp() {
  return API.get('/api/ytdlp')
}

function setYtdlp(switches) {
  return API.put('/api/ytdlp', switches)
}

function checkYtdlp() {
  return API.post('/api/ytdlp/check')
}

function repairYtdlp() {
  return API.post('/api/ytdlp/repair')
}

function useYtdlp(version) {
  return API.post('/api/ytdlp/use', { version })
}

function restartForYtdlp() {
  return API.post('/api/ytdlp/restart')
}

// ── Library storage and usage (admins) ───────────────────────────────
// Size, growth, downloads, duplicates and working copies over `days`.
function getLibraryUsage(days = 30) {
  return API.get('/api/library/usage', { params: { days } })
}

// What the folders hold besides songs: leftovers and orphaned sidecars.
// Kept by the server for a few minutes unless `refresh`.
function scanLibraryUsage(refresh = false) {
  return API.get('/api/library/usage/scan', { params: { refresh } })
}

// ── Stats (the signed-in account's own) ──────────────────────────────
// Listening and downloads over `days` (0: all time), in the viewer's days
// (`tz`, minutes east of UTC) - see downtify/web/routes/stats.py.
function getStats(days = 30, tz = 0) {
  return API.get('/api/stats', { params: { days, tz } })
}

// Your year in music: the account's plays in calendar `year`, in the
// viewer's days (`tz`) - see downtify/player/year_recap.py.
function getYearStats(year, tz = 0) {
  return API.get('/api/stats/year', { params: { year, tz } })
}

// A streamed song (not in the library) that played long enough: the play
// history only, Discover isn't told.
function recordStreamListen(listen) {
  return API.post('/api/stats/listens', listen)
}

// Clear statistics: the account's play history (Discover's listens stay).
function clearStats() {
  return API.delete('/api/stats/listens')
}

// ── Navidrome ratings from Deezer (admins) ────────────────────────────
function navidromeRatingsStatus() {
  return API.get('/api/navidrome/ratings')
}

function navidromeRatingsRun(body) {
  return API.post('/api/navidrome/ratings/run', body)
}

function navidromeRatingsCancel() {
  return API.post('/api/navidrome/ratings/cancel')
}

// ── Doctor (admins): find and repair what older versions left ────────
function doctorStatus() {
  return API.get('/api/doctor')
}

function doctorScan() {
  return API.post('/api/doctor/scan')
}

function doctorCancel() {
  return API.post('/api/doctor/cancel')
}

// Pauses the download queue, then checks every slskd leftover.
// `thorough` also decodes every song once (slow), to find damaged ones.
function doctorBrokenScan({ thorough = false } = {}) {
  return API.post('/api/doctor/broken/scan', { thorough })
}

function doctorBrokenRedownload(files) {
  return API.post('/api/doctor/broken/redownload', { files })
}

function doctorLeftoversClean(files) {
  return API.post('/api/doctor/broken/leftovers/clean', { files })
}

function doctorFormatsScan(formats) {
  return API.post('/api/doctor/formats/scan', { formats })
}

function doctorFormatsConvert(files) {
  return API.post('/api/doctor/formats/convert', { files })
}

function doctorSlskdScan() {
  return API.post('/api/doctor/slskd/scan')
}

function doctorSlskdFiles(params = {}) {
  return API.get('/api/doctor/slskd/files', { params })
}

// Deletes the verified leftovers (all, or `files`) and resumes the queue.
function doctorSlskdClean(files = []) {
  return API.post('/api/doctor/slskd/clean', { files })
}

function doctorSlskdRelease() {
  return API.post('/api/doctor/slskd/release')
}

function doctorPreview(paths) {
  return API.post('/api/doctor/playlists/preview', { paths })
}

// Duplicate playlists decided on the page: { merge: [[paths]], apart: [[paths]] }.
function doctorPlaylistsApply(payload) {
  return API.post('/api/doctor/playlists/apply', payload)
}

function doctorPlaylistsApartReset() {
  return API.post('/api/doctor/playlists/apart/reset')
}

function doctorMerge(paths) {
  return API.post('/api/doctor/playlists/merge', { paths })
}

// Keeps `keep` and moves every reference to the copies in `remove` onto
// it before removing them (to the music trash when it is on).
function doctorDuplicatesMerge(keep, remove) {
  return API.post('/api/doctor/duplicates/merge', { keep, remove })
}

// Many groups in one Doctor job: `merges` is `[{ keep, remove }, …]`.
function doctorDuplicatesMergeMany(merges) {
  return API.post('/api/doctor/duplicates/merge-many', { merges })
}

// "Keep all": the files are different songs; not listed again.
function doctorDuplicatesKeep(files) {
  return API.post('/api/doctor/duplicates/keep', { files })
}

function doctorDuplicatesKeepReset() {
  return API.post('/api/doctor/duplicates/keep/reset')
}

function doctorNavidromeRepair(payload) {
  return API.post('/api/doctor/navidrome/repair', payload)
}

// Incomplete albums (downtify/doctor/incomplete_albums.py): check every
// album in scope (`{ min_songs, compilations }`) as a Doctor job.
function doctorAlbumsScan(scope = {}) {
  return API.post('/api/doctor/albums/scan', scope)
}

// Queue what the listed albums lack: `[{ artist, album, edition }]`.
function doctorAlbumsDownload(albums) {
  return API.post('/api/doctor/albums/download', { albums })
}

// "Not interested": `[{ artist, album }]`, skipped until reset.
function doctorAlbumsIgnore(albums) {
  return API.post('/api/doctor/albums/ignore', { albums })
}

function doctorAlbumsIgnoreReset() {
  return API.post('/api/doctor/albums/ignore/reset')
}

// A key for Aurral's Downtify plugin (downtify/web/routes/aurral.py).
function aurralKey() {
  return API.post('/api/aurral/key')
}

// Subsonic apps (downtify/web/routes/subsonic.py): what an app needs, and
// a new app password for the signed-in account (shown once).
function subsonicInfo() {
  return API.get('/api/auth/subsonic')
}

function subsonicPassword(name) {
  return API.post('/api/auth/subsonic', { name })
}

// ListenBrainz (downtify/web/routes/listenbrainz.py): the signed-in
// account's own plays sent to its ListenBrainz profile.
function listenbrainzStatus() {
  return API.get('/api/me/listenbrainz')
}

function listenbrainzSetToken(token, server = '') {
  return API.put('/api/me/listenbrainz/token', { token, server })
}

function listenbrainzSwitches(values) {
  return API.patch('/api/me/listenbrainz', values)
}

// The weekly playlists ListenBrainz makes for this account, which of
// them are watched, and what happens to songs that leave them.
function listenbrainzDiscovery() {
  return API.get('/api/me/listenbrainz/discovery')
}

// { mode: 'keep' | 'unless_kept' | 'unless_played', weeks: 1-52 }
function listenbrainzDiscoveryOptions(watchId, values) {
  return API.patch(`/api/me/listenbrainz/discovery/${watchId}`, values)
}

// The Spotify companion (downtify/web/routes/spotify_companion.py).
function companionStatus() {
  return API.get('/api/companion')
}

function companionSave(payload) {
  return API.put('/api/companion', payload)
}

function companionUseAccount() {
  return API.post('/api/companion/account')
}

// Instructions and a day-long setup link for an AI agent on the server.
function companionAgent(address) {
  return API.post('/api/companion/agent', address ? { address } : {})
}

// The extension as a ZIP, with a new key and this server's address in it.
function companionExtension() {
  return API.post('/api/companion/extension', null, { responseType: 'blob' })
}

// The Doctor's AI helper (downtify/web/routes/doctor_ai.py).
function doctorAiStatus() {
  return API.get('/api/doctor/ai')
}

function doctorAiStart() {
  return API.post('/api/doctor/ai/start')
}

function doctorAiStop() {
  return API.post('/api/doctor/ai/stop')
}

function doctorAiSettings(payload) {
  return API.put('/api/doctor/ai/settings', payload)
}

function doctorAiApply(ids) {
  return API.post('/api/doctor/ai/apply', { ids })
}

function doctorAiDismiss(ids) {
  return API.post('/api/doctor/ai/dismiss', { ids })
}

function doctorAiClear() {
  return API.post('/api/doctor/ai/clear')
}

function writePlaylistM3u(payload) {
  return API.post('/api/playlist/m3u', payload)
}

// ── Maintenance ─────────────────────────────────────────────────────
function maintenance() {
  return API.get('/api/maintenance', { quiet: true })
}

function startMaintenance(kind) {
  return API.post(`/api/maintenance/start/${encodeURIComponent(kind)}`)
}

function removeMaintenanceRun(runId) {
  return API.delete(`/api/maintenance/runs/${encodeURIComponent(runId)}`)
}

/** Put a waiting run at `position` in line (1 = next). */
function moveMaintenanceRun(runId, position) {
  return API.post(`/api/maintenance/runs/${encodeURIComponent(runId)}/move`, {
    position,
  })
}

/** Pause (true) or resume (false) the queue: nothing new starts. */
function pauseMaintenance(paused) {
  return API.post('/api/maintenance/pause', { paused })
}

/** Focus mode: normal downloads wait while the maintenance queue works. */
function setMaintenanceFocus(on) {
  return API.post('/api/maintenance/focus', { on })
}

// ── Playlist and album covers ───────────────────────────────────────
function coverCheck() {
  return API.get('/api/covers/check', { quiet: true })
}

/** lookOnly: list what could be bigger and write nothing. */
function startCoverCheck(lookOnly) {
  return API.post('/api/covers/check', { look_only: Boolean(lookOnly) })
}

function stopCoverCheck() {
  return API.post('/api/covers/check/stop')
}

// ── Queue ────────────────────────────────────────────────────────────
function getQueue() {
  return API.get('/api/queue')
}

function removeQueueItem(songId) {
  return API.delete('/api/queue/item', { params: { song_id: songId } })
}

function clearQueue() {
  return API.delete('/api/queue')
}

function clearCompletedQueue() {
  return API.delete('/api/queue/completed')
}

function getQueueState() {
  return API.get('/api/queue/state')
}

function pauseQueue() {
  return API.post('/api/queue/pause')
}

function resumeQueue() {
  return API.post('/api/queue/resume')
}

// ── Settings ─────────────────────────────────────────────────────────
function getCookiesStatus() {
  return API.get('/api/cookies')
}

// The cookies.txt is sent as the raw request body rather than multipart
// form-data, so the backend doesn't need python-multipart just for this.
function uploadCookies(file) {
  return API.post('/api/cookies', file, {
    headers: { 'Content-Type': 'text/plain' },
  })
}

function deleteCookies() {
  return API.delete('/api/cookies')
}

// Runs the cookie keep-alive now and answers with the status (health).
function checkCookies() {
  return API.post('/api/cookies/check')
}

function getSettings() {
  return API.get('/api/settings', { params: { client_id: sessionID } })
}

function suggestDirs(path) {
  return API.get('/api/fs/dirs', {
    params: { path: path || '', client_id: sessionID },
  })
}

// Try an integration with the values as they are in the form, saved or
// not. A failed test is still a 200: the answer says what's wrong.
function testDeemix(config) {
  return API.post('/api/deemix/test', config)
}

function testSlskd(config) {
  return API.post('/api/slskd/test', config)
}

function testNavidrome(config) {
  return API.post('/api/navidrome/test', config)
}

function setSettings(settings) {
  return API.post('/api/settings/update', settings, {
    params: { client_id: sessionID },
  })
}

function metadataLibrary() {
  return API.get('/api/v1/library')
}

function editMetadata(trackIds, changes, revisions) {
  return API.patch('/api/v1/tracks/metadata/batch', {
    track_ids: trackIds,
    changes,
    revisions,
  })
}

export default {
  getStillMissing,
  getSlskdMisses,
  resetSlskdMisses,
  metadataLibrary,
  editMetadata,
  trashCapabilities,
  trashPreview,
  trashConfirm,
  trashList,
  trashRestore,
  trashRetry,
  trashExclusions,
  trashAllowDownload,
  downloadExclusions,
  excludeDownload,
  resumeDownload,
  search,
  searchAlbums,
  searchArtists,
  getChart,
  finderSearch,
  finderArtist,
  finderArtistSongs,
  finderArtistAlbums,
  finderTrackCounts,
  finderAlbum,
  getSimilarTracks,
  getStreamUrl,
  prefetchStream,
  getArtistArt,
  getArtistArtBulk,
  searchArtistArt,
  getSpotifyArtistArtCandidate,
  setArtistArtFromUrl,
  uploadArtistArt,
  deleteArtistArt,
  getArtistProfile,
  ensureArtistProfile,
  fetchArtistBio,
  previewArtistBio,
  saveArtistBio,
  saveArtistSocial,
  open,
  resolveUrl,
  artistTopSongs,
  artistTopSongsSaved,
  download,
  downloadBatch,
  downloadAlbum,
  downloadCsv,
  getIncompletePlaylists,
  getPlaylistBatches,
  getPlaylistBatchDetails,
  downloadMissingPlaylistTracks,
  linkExistingPlaylistTracks,
  deletePlaylistBatch,
  downloadFileURL: fileURL,
  downloadSaveName: saveName,
  coverFileURL: coverURL,
  listDownloads,
  listPlaylists,
  listTracks,
  getLibrarySummary,
  getLibraryAlbums,
  getLibraryArtists,
  getLibraryVisibility,
  updateLibraryVisibility,
  lookupLibrarySongs,
  getLyrics,
  shiftLyrics,
  deleteDownload,
  deleteDownloadsBatch,
  deleteLibraryPlaylist,
  createLibraryPlaylist,
  uploadLibraryPlaylistCover,
  removeLibraryPlaylistCover,
  discoverExternalPlaylists,
  importExternalPlaylists,
  getTrackLoudness,
  getRadioSettings,
  getRadioStatus,
  prepareRadio,
  saveRadioSettings,
  checkRadioConnection,
  getLoudnessStatus,
  maintenance,
  startMaintenance,
  removeMaintenanceRun,
  moveMaintenanceRun,
  pauseMaintenance,
  setMaintenanceFocus,
  coverCheck,
  startCoverCheck,
  stopCoverCheck,
  controlLoudness,
  editLibraryPlaylistTracks,
  reorderLibraryPlaylist,
  renameLibraryPlaylist,
  setPlaylistVisibility,
  setPlaylistFavorite,
  getSavedLinks,
  saveLink,
  removeSavedLink,
  copyLibraryPlaylist,
  detachLibraryPlaylist,
  getPlaylistDetails,
  getPlaylistDiagnostics,
  getHiddenPlaylistSongs,
  changeHiddenPlaylistSongs,
  followPlaylist,
  unfollowPlaylist,
  markPlaylistSeen,
  listShareableUsernames,
  prepareLibraryArchive,
  libraryArchiveURL,
  reconcileLibrary,
  syncExternalLibrary,
  getExternalSync,
  unmapExternalFolder,
  getLikes,
  setLike,
  clearLikes,
  clientId: sessionID,
  onUnauthorized,
  onForbidden,
  getAuthStatus,
  login,
  logout,
  getMe,
  renameMe,
  changeMyPassword,
  setPreferences,
  signOutEverywhere,
  listUsers,
  createUser,
  updateUser,
  deleteUser,
  getUserStats,
  getMusicVideo,
  searchMusicVideos,
  getMusicVideos,
  musicVideoPreviewURL,
  musicVideoSong,
  downloadMusicVideo,
  getMyStorage,
  getUsersStorage,
  setDefaultStorageQuota,
  setUserStorageQuota,
  resetUserStorage,
  getActivity,
  getNowPlaying,
  reportPlayback,
  getPlaybackSessions,
  transferPlayback,
  playbackCommand,
  getPlaybackSync,
  startPlaybackSync,
  leavePlaybackSync,
  leadPlaybackSync,
  outputPlaybackSync,
  stopPlaybackSync,
  send,
  onOpen,
  listDevices,
  renameDevice,
  revokeDevice,
  revokeAll,
  startPairing,
  getPairing,
  cancelPairing,
  getServerInfo,
  renameServer,
  getServerPort,
  setServerPort,
  getNotifications,
  saveNotifications,
  testNotification,
  getBackups,
  createBackup,
  setBackupSchedule,
  backupDownloadURL,
  diagnosticsExportURL,
  restoreBackup,
  restoreBackupFile,
  lowBitrateReport,
  lowBitrateSearch,
  lowBitrateReplace,
  lowBitrateForget,
  wrongSongsStatus,
  wrongSongsRows,
  wrongSongsDecide,
  wrongSongsCheck,
  wrongSongsListen,
  wrongSongsReplace,
  wrongSongsStop,
  youtubeUpgradeStatus,
  youtubeUpgradeFiles,
  youtubeUpgradeStart,
  youtubeUpgradeStop,
  youtubeUpgradeRetry,
  youtubeUpgradeNightly,
  youtubeRecheckCount,
  youtubeRecheckStart,
  getSongDetails,
  checkSongInNavidrome,
  getReplaceCandidates,
  replaceAudio,
  replaceAudioFromFile,
  getHandReplaced,
  forgetHandReplaced,
  setAlbumCompilation,
  getAlbumCompletion,
  getDiscover,
  getDiscoverDeezerCollections,
  getDiscoverSpotifyCollections,
  findPreview,
  getBuyLinks,
  recordListen,
  clearListens,
  getBlockedArtists,
  blockArtist,
  unblockArtist,
  resolvePodcast,
  searchPodcasts,
  subscribePodcast,
  listPodcastShows,
  getPodcastShow,
  listPodcastEpisodes,
  updatePodcastShow,
  deletePodcastShow,
  downloadPodcastEpisode,
  deletePodcastEpisode,
  setPodcastPlayback,
  getLibraryUpgrade,
  getLibraryUpgradeJobs,
  scanLibraryUpgrade,
  startLibraryUpgrade,
  pauseLibraryUpgrade,
  resumeLibraryUpgrade,
  cancelLibraryUpgrade,
  getUpgradeMusicVideos,
  discardUpgradeMusicVideos,
  getFlaggedMusicVideos,
  removeFlaggedMusicVideos,
  keepFlaggedMusicVideos,
  getLibraryUsage,
  getStats,
  getYearStats,
  recordStreamListen,
  clearStats,
  navidromeRatingsStatus,
  navidromeRatingsRun,
  navidromeRatingsCancel,
  doctorStatus,
  doctorScan,
  doctorCancel,
  doctorSlskdScan,
  doctorAlbumsScan,
  doctorAlbumsDownload,
  doctorAlbumsIgnore,
  doctorAlbumsIgnoreReset,
  doctorBrokenScan,
  doctorBrokenRedownload,
  doctorLeftoversClean,
  doctorFormatsScan,
  doctorFormatsConvert,
  doctorSlskdFiles,
  doctorSlskdClean,
  doctorSlskdRelease,
  doctorPreview,
  doctorMerge,
  doctorPlaylistsApply,
  doctorPlaylistsApartReset,
  doctorDuplicatesMerge,
  doctorDuplicatesMergeMany,
  doctorDuplicatesKeep,
  doctorDuplicatesKeepReset,
  doctorNavidromeRepair,
  aurralKey,
  subsonicInfo,
  subsonicPassword,
  listenbrainzStatus,
  listenbrainzSetToken,
  listenbrainzSwitches,
  listenbrainzDiscovery,
  listenbrainzDiscoveryOptions,
  companionStatus,
  companionSave,
  companionUseAccount,
  companionExtension,
  companionAgent,
  doctorAiStatus,
  doctorAiStart,
  doctorAiStop,
  doctorAiSettings,
  doctorAiApply,
  doctorAiDismiss,
  doctorAiClear,
  scanLibraryUsage,
  writePlaylistM3u,
  getQueue,
  removeQueueItem,
  clearQueue,
  clearCompletedQueue,
  getQueueState,
  pauseQueue,
  resumeQueue,
  getSettings,
  suggestDirs,
  setSettings,
  testSlskd,
  testDeemix,
  testNavidrome,
  getAcoustid,
  setAcoustidKey,
  testAcoustid,
  getYtdlp,
  setYtdlp,
  checkYtdlp,
  repairYtdlp,
  useYtdlp,
  restartForYtdlp,
  getCookiesStatus,
  uploadCookies,
  deleteCookies,
  checkCookies,
  check_for_update,
  onMessage,
  ws_onmessage,
  ws_onerror,
  getVersion,
  versionReady,
}
