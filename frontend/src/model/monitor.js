import axios from 'axios'
import config from '/src/config.js'

const API = axios.create({
  baseURL: `${config.PROTOCOL}//${config.BACKEND}:${config.PORT}${config.BASEURL}`,
})

function listMonitoredPlaylists() {
  return API.get('/api/monitor/playlists')
}

// Artists to follow, from one's listens and the library: a page of each
// list (`offsets`: `listening_offset` / `library_offset`).
function artistSuggestions(offsets = {}) {
  return API.get('/api/monitor/artist-suggestions', {
    params: { limit: 20, ...offsets },
  })
}

// The YouTube Music artist to follow for a suggested name: `{ url }` when
// there is exactly one, else `{ candidates }` to pick from.
function resolveArtistSuggestion(name) {
  return API.get('/api/monitor/artist-suggestions/resolve', {
    params: { name },
  })
}

// `options`: an artist watch's `release_types` and `new_only`.
function addMonitoredPlaylist(url, intervalMinutes = 60, options = {}) {
  return API.post('/api/monitor/playlists', {
    url,
    interval_minutes: intervalMinutes,
    ...options,
  })
}

function updateMonitoredPlaylist(id, updates) {
  return API.patch(`/api/monitor/playlists/${id}`, updates)
}

// The same `interval_minutes` and/or `enabled` for several watches:
// `{ updated: [watch…], missing: [id…] }`.
function updateMonitoredPlaylists(ids, updates) {
  return API.patch('/api/monitor/playlists', { ids, ...updates })
}

function deleteMonitoredPlaylist(id) {
  return API.delete(`/api/monitor/playlists/${id}`)
}

function checkMonitoredPlaylist(id) {
  return API.post(`/api/monitor/playlists/${id}/check`)
}

// Each watch's storage, status and activity over the last `days`.
function getMonitorStats(days = 30) {
  return API.get('/api/monitor/stats', { params: { days } })
}

// How far each watch has got: songs downloaded, still to go, failing.
function getMonitorProgress() {
  return API.get('/api/monitor/progress')
}

// The hourly sweep of downloaded songs (admins): what it forgot lately,
// and a sweep it held back because a library folder looked away.
function getReconcile() {
  return API.get('/api/monitor/reconcile')
}

// Forget every missing song now, however many (a held sweep).
function forgetMissing() {
  return API.post('/api/monitor/reconcile/forget')
}

// Empty the list of forgotten songs.
function clearReconcile() {
  return API.post('/api/monitor/reconcile/clear')
}

// Which watch first downloaded a library file, and which hold it now.
function getTrackProvenance(file) {
  return API.get('/api/monitor/provenance', { params: { file } })
}

// A watch's songs, newest first, with how each got there.
function getWatchTracks(id) {
  return API.get(`/api/monitor/playlists/${id}/tracks`)
}

// Songs that left a watched playlist: what happens to them ({ mode,
// weeks, out, kept, trashed, trash_on, admin, navidrome_on }), the choice,
// and what a choice would do, without doing it.
function getLeftSongs(id) {
  return API.get(`/api/monitor/playlists/${id}/left`)
}

function setLeftSongs(id, values) {
  return API.patch(`/api/monitor/playlists/${id}/left`, values)
}

function previewLeftSongs(id, mode) {
  return API.get(`/api/monitor/playlists/${id}/left/preview`, {
    params: { mode },
    // Navidrome is asked about each song.
    timeout: 120000,
  })
}

// Forget a watch's failing songs (they are tried again either way).
function clearWatchFailures(id) {
  return API.delete(`/api/monitor/playlists/${id}/failures`)
}

// An artist watch's whole catalogue, with what the library has of each
// release, and switching releases on, off or back to the watch's rules.
function getArtistReleases(id) {
  return API.get(`/api/monitor/playlists/${id}/releases`)
}

function switchArtistReleases(id, albumIds, choice) {
  return API.patch(`/api/monitor/playlists/${id}/releases`, {
    album_ids: albumIds,
    choice,
  })
}

// "Check what I have": read every release's tracklist in the background.
function checkArtistInventory(id) {
  return API.post(`/api/monitor/playlists/${id}/releases/inventory`)
}

// One release's tracks and which the library has (`albumIds`: the
// release's `album_ids`, repeated as `album_id`).
function getArtistReleaseTracks(id, albumIds) {
  return API.get(`/api/monitor/playlists/${id}/releases/tracks`, {
    params: { album_id: albumIds },
    paramsSerializer: { indexes: null },
  })
}

// "Download missing": a check that fetches the songs missing from every
// release the watch downloads.
function downloadArtistMissing(id) {
  return API.post(`/api/monitor/playlists/${id}/releases/download-missing`)
}

// The Wanted tab: what every watched artist is missing, and the jobs
// that check or download all of it, one artist at a time.
function getWanted() {
  return API.get('/api/monitor/wanted')
}

// Just the job, light enough to poll while it runs.
function getWantedJob() {
  return API.get('/api/monitor/wanted/job')
}

function wantedCheckAll() {
  return API.post('/api/monitor/wanted/check-all')
}

function wantedDownloadAll() {
  return API.post('/api/monitor/wanted/download-all')
}

function wantedStop() {
  return API.post('/api/monitor/wanted/stop')
}

export default {
  artistSuggestions,
  getWanted,
  getWantedJob,
  wantedCheckAll,
  wantedDownloadAll,
  wantedStop,
  downloadArtistMissing,
  checkArtistInventory,
  getArtistReleaseTracks,
  getArtistReleases,
  switchArtistReleases,
  resolveArtistSuggestion,
  getMonitorStats,
  getMonitorProgress,
  getReconcile,
  forgetMissing,
  clearReconcile,
  getTrackProvenance,
  getWatchTracks,
  getLeftSongs,
  setLeftSongs,
  previewLeftSongs,
  clearWatchFailures,
  listMonitoredPlaylists,
  addMonitoredPlaylist,
  updateMonitoredPlaylist,
  updateMonitoredPlaylists,
  deleteMonitoredPlaylist,
  checkMonitoredPlaylist,
}
