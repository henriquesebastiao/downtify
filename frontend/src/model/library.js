// Reactive library store: tracks, albums, artists and playlists.
// Home loads a small summary. Other pages fetch only the slice they
// show; the full GET /tracks catalog is for the Library tracks tab.
import { computed, ref, shallowRef } from 'vue'

import API from '/src/model/api'
import {
  albumKey,
  artistKey,
  buildPlaylists,
  groupAlbums,
  groupArtists,
  normalizeTrack,
  indexTracksBySong,
  songAlbumKey,
  songKey,
  splitPlaylists,
} from '/src/lib/library'
import { coverURL } from '/src/lib/paths'
import { sanitizePlaylistName } from '/src/lib/playlistName'
import { usePlayer } from '/src/model/player'
import { useI18n } from '/src/i18n'

const tracks = shallowRef([])
// The newest songs, shown on the Library's Tracks tab while the whole
// list is on its way (`ensureTracks`). Not part of `tracks`, which the
// pages count and group.
const newestTracks = shallowRef([])
const albumsIndex = shallowRef([])
const artistsIndex = shallowRef([])
const rawPlaylists = shallowRef([])
const batches = shallowRef([])
// Playlists whose songs were fetched (`?playlist=`): their length is
// known even when a file of theirs left the library.
const loadedPlaylists = shallowRef(new Set())
// Requests on their way: `load` and the pages' own lists overlap, and the
// first to finish must not call the others done.
const running = ref(0)
const loading = computed(() => running.value > 0)
// The counts are here (GET /api/library/summary)...
const summaryLoaded = ref(false)
// ...and the playlists too.
const loaded = ref(false)
const tracksComplete = ref(false)
const albumsComplete = ref(false)
const artistsComplete = ref(false)
const error = ref('')
const summary = shallowRef({
  trackCount: 0,
  albumCount: 0,
  artistCount: 0,
  size: 0,
  musicVideoCount: 0,
  musicVideoBytes: 0,
  recentAlbums: [],
})

// The files last dropped from the library (deleted), for pages that keep
// their own list of tracks (a watch's songs) to drop them too.
const forgotten = shallowRef([])

const tracksByFile = computed(
  () => new Map(tracks.value.map((track) => [track.file, track]))
)
const albums = computed(() => {
  if (tracksComplete.value) return groupAlbums(tracks.value)
  if (albumsComplete.value) {
    const grouped = groupAlbums(tracks.value)
    const byKey = new Map(grouped.map((album) => [album.key, album]))
    return albumsIndex.value.map((album) => byKey.get(album.key) || album)
  }
  return summary.value.recentAlbums
})
const artists = computed(() => {
  if (tracksComplete.value) {
    return groupArtists(tracks.value, albums.value)
  }
  return artistsIndex.value
})
const { t } = useI18n()
const playlists = computed(() =>
  buildPlaylists(rawPlaylists.value, tracksByFile.value, batches.value, {
    tracksComplete: tracksComplete.value,
    loadedPlaylists: loadedPlaylists.value,
  }).map((playlist) =>
    playlist.liked ? { ...playlist, title: t('likes.playlist') } : playlist
  )
)
const playlistSections = computed(() => splitPlaylists(playlists.value))
const ownPlaylists = computed(() => playlistSections.value.own)
const sharedPlaylists = computed(() => playlistSections.value.shared)
const publicPlaylists = computed(() => playlistSections.value.public)
const totalSize = computed(() =>
  tracksComplete.value
    ? tracks.value.reduce((sum, track) => sum + track.size, 0)
    : summary.value.size
)
const musicVideoCount = computed(() => summary.value.musicVideoCount)
const musicVideoBytes = computed(() => summary.value.musicVideoBytes)
const trackCount = computed(() =>
  tracksComplete.value ? tracks.value.length : summary.value.trackCount
)
const albumCount = computed(() =>
  tracksComplete.value
    ? albums.value.length
    : albumsComplete.value
      ? albumsIndex.value.length
      : summary.value.albumCount
)
const artistCount = computed(() =>
  tracksComplete.value
    ? artists.value.length
    : artistsComplete.value
      ? artistsIndex.value.length
      : summary.value.artistCount
)
const songKeys = computed(
  () => new Set(tracks.value.map((track) => songKey(track.artist, track.title)))
)
const tracksBySong = computed(() => indexTracksBySong(tracks.value))
const songAlbumKeys = computed(
  () =>
    new Set(
      tracks.value.map((track) =>
        songAlbumKey(track.artist, track.title, track.album)
      )
    )
)

// How many songs the Tracks tab starts with (the server's `limit` cap).
const NEWEST_TRACKS = 200

let pending = null
let pendingTracks = null
let pendingAlbums = null
let pendingArtists = null

function albumFromSummary(row) {
  const albumTracks = (row.tracks || []).map(normalizeTrack)
  const coverTrack = albumTracks.find((track) => track.hasCover)
  return {
    key: albumKey(row.artist, row.title),
    title: row.title,
    artist: row.artist,
    year: row.year || '',
    tracks: albumTracks,
    trackCount: albumTracks.length,
    cover: coverTrack ? coverURL(coverTrack.file) : '',
    added: Number(row.added) || 0,
    duration: albumTracks.reduce((sum, track) => sum + track.duration, 0),
    size: albumTracks.reduce((sum, track) => sum + track.size, 0),
  }
}

function albumFromIndex(row) {
  const coverFile = String(row.cover_file || '')
  return {
    key: albumKey(row.artist, row.title),
    title: row.title,
    artist: row.artist,
    year: row.year || '',
    tracks: [],
    trackCount: Number(row.track_count) || 0,
    cover: coverFile ? coverURL(coverFile) : '',
    added: Number(row.added) || 0,
    duration: Number(row.duration) || 0,
    size: Number(row.size) || 0,
    hiddenBy: String(row.hidden_by || ''),
  }
}

function artistFromIndex(row) {
  const coverFile = String(row.cover_file || '')
  return {
    key: artistKey(row.name),
    name: row.name,
    tracks: [],
    albums: [],
    trackCount: Number(row.track_count) || 0,
    albumCount: Number(row.album_count) || 0,
    likedCount: Number(row.liked_count) || 0,
    cover: coverFile ? coverURL(coverFile) : '',
    added: Number(row.added) || 0,
    duration: Number(row.duration) || 0,
    hiddenBy: String(row.hidden_by || ''),
  }
}

function applySummary(data) {
  const payload = data || {}
  summary.value = {
    trackCount: Number(payload.track_count) || 0,
    albumCount: Number(payload.album_count) || 0,
    artistCount: Number(payload.artist_count) || 0,
    size: Number(payload.size) || 0,
    // Each file once, however many songs share it (a hard link).
    musicVideoCount: Number(payload.music_video_count) || 0,
    musicVideoBytes: Number(payload.music_video_bytes) || 0,
    recentAlbums: (payload.recent_albums || []).map(albumFromSummary),
  }
}

function mergeTrackRows(rows) {
  const incoming = (rows || []).map(normalizeTrack)
  if (!tracks.value.length) {
    tracks.value = incoming
    return
  }
  const map = new Map(tracks.value.map((track) => [track.file, track]))
  for (const track of incoming) map.set(track.file, track)
  tracks.value = [...map.values()]
}

async function load({ force = false } = {}) {
  if (pending) {
    if (!force) return pending
    // A mutation must not reuse a response requested before the write.
    await pending
    return load({ force: true })
  }
  if (loaded.value && !force) return undefined
  running.value += 1
  error.value = ''
  pending = (async () => {
    try {
      // Each is shown when it arrives: the playlists take longer than the
      // counts on a big library, and the counts are what most pages need.
      const answers = await Promise.allSettled([
        API.getLibrarySummary().then((res) => {
          applySummary(res.data)
          summaryLoaded.value = true
        }),
        API.listPlaylists().then((res) => {
          rawPlaylists.value = res.data || []
        }),
      ])
      const failed = answers.find((answer) => answer.status === 'rejected')
      if (failed) throw failed.reason
      loaded.value = true
      // Batch reports only add completeness badges to playlists, and the
      // server checks every tracked Spotify track to build them: the page
      // shows first and the badges fill in when they arrive.
      refreshBatches()
      // Only a forced reload has anything new to fetch: on a first load a
      // list already here was requested by the page moments ago.
      if (force) {
        if (tracksComplete.value) await ensureTracks({ force: true })
        if (albumsComplete.value) await ensureAlbums({ force: true })
        if (artistsComplete.value) await ensureArtists({ force: true })
      }
    } catch (err) {
      error.value = err?.message || 'failed'
    } finally {
      running.value -= 1
      pending = null
    }
  })()
  return pending
}

let pendingBatches = null

function refreshBatches() {
  if (pendingBatches) return pendingBatches
  pendingBatches = API.getPlaylistBatches()
    .then((res) => {
      batches.value = res.data?.playlists || []
    })
    .catch(() => {})
    .finally(() => {
      pendingBatches = null
    })
  return pendingBatches
}

/**
 * The whole list of songs: tens of MB on a big library, so seconds. With
 * `newestFirst` the newest ones are fetched ahead of it, unless the list is
 * already here.
 */
async function ensureTracks({ force = false, newestFirst = false } = {}) {
  if (pendingTracks) return pendingTracks
  if (tracksComplete.value && !force) return undefined
  pendingTracks = (async () => {
    running.value += 1
    try {
      if (newestFirst && !tracksComplete.value) await loadNewestTracks()
      const res = await API.listTracks()
      tracks.value = (res.data || []).map(normalizeTrack)
      tracksComplete.value = true
      newestTracks.value = []
      usePlayer().refreshTracks(tracksByFile.value)
    } finally {
      running.value -= 1
    }
  })().finally(() => {
    pendingTracks = null
  })
  return pendingTracks
}

async function loadNewestTracks() {
  try {
    const res = await API.listTracks({ sort: 'added', limit: NEWEST_TRACKS })
    newestTracks.value = (res.data || []).map(normalizeTrack)
  } catch {
    // The whole list follows, and says so when it fails too.
  }
}

async function ensureAlbums({ force = false } = {}) {
  if (pendingAlbums) return pendingAlbums
  if (albumsComplete.value && !force) return undefined
  if (tracksComplete.value) {
    albumsComplete.value = true
    return undefined
  }
  pendingAlbums = (async () => {
    running.value += 1
    try {
      const res = await API.getLibraryAlbums()
      albumsIndex.value = (res.data || []).map(albumFromIndex)
      albumsComplete.value = true
    } finally {
      running.value -= 1
    }
  })().finally(() => {
    pendingAlbums = null
  })
  return pendingAlbums
}

async function ensureArtists({ force = false } = {}) {
  if (pendingArtists) return pendingArtists
  if (artistsComplete.value && !force) return undefined
  if (tracksComplete.value) {
    artistsComplete.value = true
    return undefined
  }
  pendingArtists = (async () => {
    running.value += 1
    try {
      const res = await API.getLibraryArtists()
      artistsIndex.value = (res.data || []).map(artistFromIndex)
      artistsComplete.value = true
    } finally {
      running.value -= 1
    }
  })().finally(() => {
    pendingArtists = null
  })
  return pendingArtists
}

/**
 * Who has a Library page, for the rows that link their artists. The whole
 * list of songs answers that too, so while it is on its way nothing else
 * is fetched (the Tracks tab's first rows ask as soon as they show).
 */
function ensureArtistPages() {
  if (!pendingTracks) return ensureArtists()
  return pendingTracks.catch(() => ensureArtists())
}

async function loadPlaylistTracks(name) {
  const text = String(name || '').trim()
  if (!text) return
  const res = await API.listTracks({ playlist: text })
  mergeTrackRows(res.data)
  if (!loadedPlaylists.value.has(text)) {
    loadedPlaylists.value = new Set([...loadedPlaylists.value, text])
  }
  usePlayer().refreshTracks(tracksByFile.value)
}

async function loadArtistTracks(name) {
  const text = String(name || '').trim()
  if (!text) return
  const res = await API.listTracks({ artist: text })
  mergeTrackRows(res.data)
  usePlayer().refreshTracks(tracksByFile.value)
}

async function searchTracks(query, { limit = 80 } = {}) {
  const res = await API.listTracks({ q: query, limit })
  const rows = (res.data || []).map(normalizeTrack)
  mergeTrackRows(rows)
  usePlayer().refreshTracks(tracksByFile.value)
  return rows
}

async function lookupSongs(songs) {
  const list = (songs || []).filter(Boolean)
  if (!list.length) return []
  const res = await API.lookupLibrarySongs(list)
  mergeTrackRows(res.data)
  usePlayer().refreshTracks(tracksByFile.value)
  return res.data || []
}

let refreshTimer = null

/** Reload shortly — coalesces bursts of finished downloads. */
function refreshSoon(delay = 2500) {
  if (!loaded.value) return
  clearTimeout(refreshTimer)
  refreshTimer = setTimeout(() => load({ force: true }), delay)
}

/** Read the playlists again (shared, followed, unshared...). */
async function refreshPlaylists() {
  if (!loaded.value) return
  try {
    const res = await API.listPlaylists()
    rawPlaylists.value = res.data || []
  } catch {
    // The next load picks them up.
  }
}

let playlistsTimer = null

API.onMessage((data) => {
  if (data?.type === 'library_changed') refreshSoon()
  if (data?.status === 'done') refreshSoon()
  if (data?.type === 'playlists_changed') {
    clearTimeout(playlistsTimer)
    playlistsTimer = setTimeout(refreshPlaylists, 400)
  }
})

function forget(files) {
  const gone = new Set(files)
  if (gone.size) forgotten.value = [...gone]
  const kept = (track) => !gone.has(track.file)
  tracks.value = tracks.value.filter(kept)
  newestTracks.value = newestTracks.value.filter(kept)
  rawPlaylists.value = rawPlaylists.value.map((playlist) => ({
    ...playlist,
    files: (playlist.files || []).filter((file) => !gone.has(file)),
  }))
  usePlayer().forgetFiles(files)
  if (!tracksComplete.value) {
    if (albumsComplete.value) void ensureAlbums({ force: true })
    if (artistsComplete.value) void ensureArtists({ force: true })
  }
}

function forgetByPrefix(prefix) {
  const text = String(prefix || '')
  if (!text) return
  forget(
    tracks.value
      .filter((track) => String(track.file || '').startsWith(text))
      .map((track) => track.file)
  )
}

/**
 * Delete tracks; resolves `{ deleted, released, failed }`.
 *
 * `deleted` is every file wiped off disk. `released` are files other
 * accounts downloaded too: the account only gives up its own claim (the
 * server answers `{ "released": true }` with no `deleted` flag) and the
 * song stays in the shared library. Anything else - an unknown path, a
 * file someone else downloaded - counts as `failed`.
 */
async function deleteFiles(files) {
  const res = await API.deleteDownloadsBatch(files)
  const results = res.data?.results || {}
  const gone = files.filter((file) => results[file]?.deleted)
  const released = files.filter(
    (file) => !results[file]?.deleted && results[file]?.released
  )
  forget(gone)
  return {
    deleted: gone,
    released,
    failed: files.length - gone.length - released.length,
  }
}

async function deletePlaylist(playlist) {
  const sid = playlist.batch?.spotify_playlist_id
  const res = sid
    ? await API.deletePlaylistBatch(sid)
    : await API.deleteLibraryPlaylist(playlist.name)
  forget(res.data?.files || [])
  rawPlaylists.value = rawPlaylists.value.filter(
    (item) => item.name !== playlist.name
  )
  batches.value = batches.value.filter(
    (item) =>
      item !== playlist.batch &&
      sanitizePlaylistName(item.playlist_name) !== playlist.name
  )
  await load({ force: true })
  return res.data
}

/** Start a ZIP download of `files` in the browser. */
async function downloadZip(files) {
  const res = await API.prepareLibraryArchive(files)
  const token = res.data?.token
  if (!token) throw new Error('no token')
  window.location.assign(API.libraryArchiveURL(token))
  return res.data
}

function findAlbum(artist, title) {
  const key = albumKey(artist, title)
  const grouped = groupAlbums(tracks.value)
  const live = grouped.find((album) => album.key === key)
  if (live?.tracks.length) return live
  return albums.value.find((album) => album.key === key) || live || null
}

function findArtist(name) {
  const key = artistKey(name)
  const grouped = groupArtists(tracks.value)
  const live = grouped.find((artist) => artist.key === key)
  if (live?.tracks.length) return live
  return artists.value.find((artist) => artist.key === key) || live || null
}

// Who has a Library page (see groupArtists): the artists index, plus the
// artists of the tracks loaded so far (a new download the index hasn't
// caught up with). One set for every row that asks.
const artistPageKeys = computed(() => {
  const keys = new Set(artists.value.map((artist) => artist.key))
  if (!tracksComplete.value) {
    for (const artist of groupArtists(tracks.value)) keys.add(artist.key)
  }
  return keys
})

function hasArtistPage(name) {
  return artistPageKeys.value.has(artistKey(name))
}

/**
 * The playlist listed as *name*, or else the one whose M3U was named
 * after it: a download batch (the queue's link) keeps the Spotify name,
 * "Adele: Albums" for the "Adele Albums" playlist.
 */
function findPlaylist(name) {
  const list = playlists.value
  const exact = list.find((playlist) => playlist.name === name)
  const onDisk = sanitizePlaylistName(name)
  if (exact || !name || onDisk === name) return exact || null
  return list.find((playlist) => playlist.name === onDisk) || null
}

function hasSong(artist, title) {
  return songKeys.value.has(songKey(artist, title))
}

/** Whether the library has the song on that very album. */
function hasSongOnAlbum(artist, title, album) {
  return songAlbumKeys.value.has(songAlbumKey(artist, title, album))
}

/** The library track for a song that is already downloaded, or `null`. */
function findTrack(artist, title) {
  return tracksBySong.value.get(songKey(artist, title)) || null
}

export function useLibrary() {
  return {
    tracks,
    newestTracks,
    albums,
    artists,
    playlists,
    ownPlaylists,
    sharedPlaylists,
    publicPlaylists,
    batches,
    tracksByFile,
    totalSize,
    musicVideoCount,
    musicVideoBytes,
    trackCount,
    albumCount,
    artistCount,
    loading,
    summaryLoaded,
    loaded,
    tracksComplete,
    albumsComplete,
    artistsComplete,
    error,
    load,
    refreshPlaylists,
    ensureTracks,
    ensureAlbums,
    ensureArtists,
    ensureArtistPages,
    loadPlaylistTracks,
    loadArtistTracks,
    searchTracks,
    lookupSongs,
    refreshSoon,
    forget,
    forgetByPrefix,
    forgotten,
    deleteFiles,
    deletePlaylist,
    downloadZip,
    findAlbum,
    findArtist,
    hasArtistPage,
    findPlaylist,
    hasSong,
    hasSongOnAlbum,
    findTrack,
  }
}
