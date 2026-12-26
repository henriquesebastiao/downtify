// Download queue: mirrors the backend's jobs (`GET /api/queue`) and the
// progress events it pushes over the WebSocket.
import { reactive, ref } from 'vue'
import {
  isDeezerPlaylistURL,
  isYouTubePlaylistURL,
  normalizeSpotifyURL,
} from '/src/model/url'

import API from '/src/model/api'
import { notifyWaiting } from '/src/model/waiting'
import { originOf } from '/src/lib/queueOrigin'
import { useSettingsManager } from '/src/model/settings'

const STATUS = {
  QUEUED: 'In Queue',
  DOWNLOADING: 'Downloading...',
  DOWNLOADED: 'Done',
  ERROR: 'Error',
}

const downloadQueue = ref([])
// Bumped on every in-place item change so computed counts refresh.
const queueVersion = ref(0)
// Keep the same reactive objects in the public array and the lookup index.
const itemsByKey = new Map()
let queueBatchDepth = 0
let queueDirty = false

function touchQueue() {
  queueDirty = true
  if (queueBatchDepth) return
  queueDirty = false
  downloadQueue.value = downloadQueue.value.slice()
  queueVersion.value += 1
}

function batchQueueChanges(change) {
  queueBatchDepth += 1
  try {
    return change()
  } finally {
    queueBatchDepth -= 1
    if (!queueBatchDepth && queueDirty) touchQueue()
  }
}

function removeItems(matches) {
  const kept = downloadQueue.value.filter((item) => !matches(item))
  if (kept.length === downloadQueue.value.length) return
  itemsByKey.clear()
  for (const item of kept) {
    if (item.key && !itemsByKey.has(item.key)) itemsByKey.set(item.key, item)
  }
  downloadQueue.value = kept
  touchQueue()
}

/** Match backend ``_register_job`` / queue keys. */
export function jobSongKey(song) {
  if (!song || typeof song !== 'object') return ''
  return String(song.song_id || song.url || '').trim()
}

class DownloadItem {
  constructor(song) {
    this.song = song
    this.web_status = STATUS.QUEUED
    this.progress = 0
    this.message = ''
    this.provider = ''
    this.web_download_url = null
    this.filename = null
    // 1-based place among the waiting jobs (`GET /api/queue`), or null.
    this.position = null
    // The Monitor watch downloading this song (see lib/queueWatches.js).
    this.watch = null
    // What else put it in the queue (see lib/queueOrigin.js).
    this.origin = originOf(song)
    // A failure's error text, and what each audio source did
    // (see lib/sourceAttempts.js).
    this.detail = ''
    this.sources = []
    this.updatedAt = Date.now()
  }
  get key() {
    return jobSongKey(this.song)
  }
  patch(values) {
    let changed = false
    for (const [name, value] of Object.entries(values)) {
      if (this[name] === value) continue
      this[name] = value
      changed = true
    }
    if (changed) touchQueue()
  }
  setStatus(status) {
    if (this.web_status === status) return
    this.patch({ web_status: status, updatedAt: Date.now() })
  }
  setDownloading() {
    this.setStatus(STATUS.DOWNLOADING)
  }
  setDownloaded() {
    batchQueueChanges(() => {
      this.patch({ progress: 100 })
      this.setStatus(STATUS.DOWNLOADED)
    })
  }
  setError() {
    this.setStatus(STATUS.ERROR)
  }
  resetForRetry() {
    this.patch({
      web_status: STATUS.QUEUED,
      progress: 0,
      message: '',
      provider: '',
      web_download_url: null,
      filename: null,
      position: null,
      detail: '',
      sources: [],
      updatedAt: Date.now(),
    })
  }
  setFile(filename) {
    if (!filename) return
    this.patch({ filename, web_download_url: API.downloadFileURL(filename) })
  }
  setWebURL(url) {
    this.patch({ web_download_url: url })
  }
  setFilename(name) {
    this.patch({ filename: name })
  }
  isQueued() {
    return this.web_status === STATUS.QUEUED
  }
  isDownloading() {
    return this.web_status === STATUS.DOWNLOADING
  }
  isDownloaded() {
    return this.web_status === STATUS.DOWNLOADED
  }
  isErrored() {
    return this.web_status === STATUS.ERROR
  }
  /** 'active' | 'queued' | 'done' | 'failed' */
  get state() {
    if (this.isErrored()) return 'failed'
    if (this.isDownloaded()) return 'done'
    if (this.isQueued()) return 'queued'
    return 'active'
  }
  wsUpdate(message) {
    const values = {}
    if (message.progress !== undefined) values.progress = message.progress
    if (message.message !== undefined) values.message = message.message
    if (message.provider) values.provider = message.provider
    if (message.reused) values.provider = ''
    if (message.watch) values.watch = message.watch
    const origin = originOf(message.song)
    if (origin && !sameOrigin(origin, this.origin)) values.origin = origin
    if (message.status === 'error') {
      values.detail = message.detail || ''
      values.sources = Array.isArray(message.sources) ? message.sources : []
    }
    this.patch(values)
  }
}

function sameOrigin(a, b) {
  return JSON.stringify(a || null) === JSON.stringify(b || null)
}

function applyServerJob(item, job) {
  const origin = originOf(job)
  item.patch({
    ...(origin && !sameOrigin(origin, item.origin) ? { origin } : {}),
    ...(job.provider ? { provider: job.provider } : {}),
    // Only a changed list: the poll re-reads every failed job.
    ...(job.status === 'error' &&
    JSON.stringify(job.sources || []) !== JSON.stringify(item.sources)
      ? { sources: Array.isArray(job.sources) ? job.sources : [] }
      : {}),
    message: job.message || '',
    progress: job.status === 'done' ? 100 : job.progress || 0,
    position: job.position ?? null,
  })
  if (job.status === 'done') {
    item.setFile(job.filename)
    item.setDownloaded()
  } else if (job.status === 'error') {
    item.setError()
  } else if (job.status === 'downloading') {
    item.setDownloading()
  } else {
    item.setStatus(STATUS.QUEUED)
  }
}

function findItem(song) {
  const key = jobSongKey(song)
  if (!key) return null
  return itemsByKey.get(key) || null
}

function appendSong(song) {
  const item = reactive(new DownloadItem(song))
  downloadQueue.value.push(item)
  // appendSong is also public: preserve first-match behavior for duplicates.
  if (item.key && !itemsByKey.has(item.key)) itemsByKey.set(item.key, item)
  touchQueue()
  return item
}

function upsertSong(song) {
  const existing = findItem(song)
  if (existing) {
    existing.song = { ...existing.song, ...song }
    existing.resetForRetry()
    return existing
  }
  return appendSong(song)
}

export function useProgressTracker() {
  function removeSong(song) {
    const key = jobSongKey(song)
    removeItems((item) => item.key === key)
  }
  return {
    appendSong,
    removeSong,
    getBySong: findItem,
    downloadQueue,
    queueVersion,
  }
}

// ── Server sync ──────────────────────────────────────────────────────
let queuePollTimer = null

function isUnfinished(item) {
  return item.isDownloading() || item.isQueued()
}

function queueHasActiveItems() {
  return downloadQueue.value.some(isUnfinished)
}

function stopQueuePoll() {
  if (queuePollTimer) {
    clearInterval(queuePollTimer)
    queuePollTimer = null
  }
}

function ensureQueuePoll() {
  if (!queueHasActiveItems()) {
    stopQueuePoll()
    return
  }
  if (queuePollTimer) return
  queuePollTimer = setInterval(() => {
    syncQueueFromServer().catch(() => {})
  }, 3000)
}

// Whether the server's queue has been read once (or failed to be): until
// then an empty queue is "not known yet", not "nothing queued".
export const queueSynced = ref(false)

// `reconnected`: the WebSocket was down, so events may have been missed.
export async function syncQueueFromServer({ reconnected = false } = {}) {
  const asked = Date.now()
  let res
  try {
    res = await API.getQueue()
  } finally {
    queueSynced.value = true
  }
  batchQueueChanges(() => {
    const listed = new Set()
    for (const job of res.data || []) {
      if (!job.song) continue
      const item = findItem(job.song) || appendSong(job.song)
      listed.add(item.key)
      applyServerJob(item, job)
    }
    // A downloading row the server has no job for (its song's id changed
    // on the way, or the job was dropped) would never finish here; a
    // reload drops it, so do the same. Rows that started while this poll
    // was in flight stay. Monitor's songs are never listed, only events
    // tell how they go: theirs are dropped only when the end may have
    // been missed, and one still running is back with its next event.
    removeItems(
      (item) =>
        (item.watch
          ? reconnected && isUnfinished(item)
          : item.isDownloading()) &&
        item.updatedAt < asked &&
        !(listed.has(item.key) && itemsByKey.get(item.key) === item)
    )
  })
  if (queueHasActiveItems()) ensureQueuePoll()
  else stopQueuePoll()
}

API.onMessage((data) => {
  if (!data) return
  if (data.type === 'queue_reload') {
    syncQueueFromServer().catch(() => {})
    return
  }
  if (!data.song) return
  batchQueueChanges(() => {
    const item = findItem(data.song) || appendSong(data.song)
    item.wsUpdate(data.status === 'done' ? { ...data, progress: 100 } : data)
    if (data.status === 'done') {
      item.setFile(data.filename)
      item.setDownloaded()
    } else if (data.status === 'error' || data.status === 'failed') {
      // `failed`: a song the download policy keeps an artist watch from.
      item.setError()
    } else if (data.status === 'queued') {
      item.setStatus(STATUS.QUEUED)
    } else {
      item.setDownloading()
    }
  })
  // Progress messages can arrive many times a second across parallel
  // downloads; the poll (not every message) reconciles with /api/queue.
  ensureQueuePoll()
})

API.onOpen?.(() => {
  if (downloadQueue.value.some((item) => item.watch && isUnfinished(item)))
    syncQueueFromServer({ reconnected: true }).catch(() => {})
})

syncQueueFromServer().catch(() => {})

// ── Actions ──────────────────────────────────────────────────────────
function isPlaylistLink(url) {
  return (
    normalizeSpotifyURL(url).includes('://open.spotify.com/playlist/') ||
    isYouTubePlaylistURL(url) ||
    isDeezerPlaylistURL(url)
  )
}

const loading = ref(false)

export function useDownloadManager() {
  const settingsManager = useSettingsManager()

  function generateM3u() {
    return settingsManager.settings.value.generate_m3u !== false
  }

  /**
   * Queue already-resolved songs as one batch. `playlistUrl` makes it a
   * playlist download (folder, M3U, playlist tracking). Without a real
   * playlist behind it (an artist's top songs), `playlistName` and
   * `coverUrl` name the playlist and its cover instead, and `m3u`
   * overrides the "generate M3U" setting for this batch. `asAlbum` saves
   * the playlist as one album named after it, with `coverUrl` as its
   * cover (issue #531).
   */
  async function fromSongs(
    list,
    {
      playlistUrl = '',
      playlistName = '',
      coverUrl = '',
      m3u,
      asAlbum = false,
    } = {}
  ) {
    const hints = playlistUrl ? { downtify_playlist_url: playlistUrl } : {}
    const songs = list.map((song, i) => ({
      ...song,
      ...hints,
      downtify_track_order: song.downtify_track_order ?? i,
    }))
    batchQueueChanges(() => {
      for (const song of songs) upsertSong(song)
    })
    ensureQueuePoll()
    await API.downloadBatch({
      songs,
      playlist_url: playlistUrl,
      playlist_name: playlistName,
      cover_url: coverUrl,
      generate_m3u: m3u ?? generateM3u(),
      ...(asAlbum ? { as_album: true } : {}),
    })
    await syncQueueFromServer().catch(() => {})
    return songs.length
  }

  /** Resolve a link and queue everything it points at. */
  async function fromURL(url) {
    loading.value = true
    try {
      const res = await API.open(url)
      const data = res.data
      if (Array.isArray(data)) {
        return await fromSongs(data, {
          playlistUrl: isPlaylistLink(url) ? url : '',
        })
      }
      queue(data)
      return 1
    } finally {
      loading.value = false
    }
  }

  function readFileAsText(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result || ''))
      reader.onerror = () => reject(reader.error || new Error('Read failed'))
      reader.readAsText(file)
    })
  }

  async function fromCsvFile(file, playlistName) {
    loading.value = true
    try {
      const csv = await readFileAsText(file)
      const res = await API.downloadCsv({
        csv,
        playlist_name: playlistName || '',
        generate_m3u: generateM3u(),
      })
      syncQueueFromServer().catch(() => {})
      return res.data
    } finally {
      loading.value = false
    }
  }

  async function download(song) {
    const item = findItem(song) || appendSong(song)
    // Waiting until the server gives it a download slot: its WebSocket
    // `downloading` frame moves it to In progress (issue #678).
    if (!item.isDownloading()) item.setStatus(STATUS.QUEUED)
    ensureQueuePoll()
    try {
      const res = await API.download(song)
      item.setFile(res.data)
      item.setDownloaded()
      return { song, filename: res.data }
    } catch (err) {
      item.message = err?.response?.data?.detail || item.message
      item.setError()
      return { song, filename: null }
    }
  }

  function queue(song, beginDownload = true) {
    upsertSong(song)
    if (beginDownload) return download(song)
    return Promise.resolve({ song, filename: null })
  }

  // A job that replaced a library file's audio (song.replace) is retried
  // by replacing again - never by downloading the song as a new track.
  async function replaceAgain(song, videoId) {
    const item = findItem(song)
    if (item) item.resetForRetry()
    try {
      // Waiting its turn behind other library jobs: said once; the item
      // follows the job when it starts.
      notifyWaiting(await API.replaceAudio(song.replace.file, videoId))
    } catch (err) {
      if (item) {
        item.message = err?.response?.data?.detail || item.message
        item.setError()
      }
    }
  }

  // A job that replaced a low-bitrate file (song.low_bitrate) is retried
  // with the same Soulseek copy - never by downloading a new track.
  async function replaceLowBitrateAgain(song) {
    const item = findItem(song)
    if (item) item.resetForRetry()
    try {
      const res = await API.lowBitrateReplace([song.low_bitrate])
      notifyWaiting(res)
      const refused = res?.data?.refused?.[0]
      if (refused && item) {
        item.message = refused.code
        item.setError()
      }
    } catch (err) {
      if (item) {
        item.message = err?.response?.data?.detail?.code || item.message
        item.setError()
      }
    }
  }

  // Puts a song the URL endpoint can't take, as it has no URL, back in the
  // provider search queue. `sent` is the song as the server gets it.
  async function requeueWithoutUrl(song, sent) {
    const queuedItem = upsertSong(song)
    ensureQueuePoll()
    try {
      await API.downloadBatch({ songs: [sent], generate_m3u: false })
      await syncQueueFromServer().catch(() => {})
    } catch (err) {
      queuedItem.patch({
        message: err?.response?.data?.detail || err?.message || '',
      })
      queuedItem.setError()
    }
  }

  // `audio` is a YouTube video id, or a SoundCloud track URL when `source`
  // is 'soundcloud'. Setting one clears the other, so a link pasted on an
  // earlier retry can't win over this one.
  function retryWithAudio(song, audio, source = 'youtube') {
    if (song.replace) return replaceAgain(song, audio)
    if (song.low_bitrate) return replaceLowBitrateAgain(song)
    const audioOverride = {
      youtube_id: source === 'soundcloud' ? undefined : audio,
      soundcloud_url: source === 'soundcloud' ? audio : undefined,
      // The link says which audio to take. A song still marked to be
      // matched by its metadata is searched for again instead, and the
      // server drops the video it was given.
      _match_by_metadata: undefined,
      download_by_metadata: undefined,
    }
    const chosen = { ...song, ...audioOverride }
    if (!song.url?.trim()) return requeueWithoutUrl(chosen, chosen)
    const item = findItem(song)
    if (item) {
      item.song = { ...item.song, ...audioOverride }
      item.resetForRetry()
    }
    return download(chosen)
  }

  function remove(song) {
    const songId = jobSongKey(song)
    removeItems((item) => item.key === songId)
    if (songId) API.removeQueueItem(songId).catch(() => {})
  }

  async function clearAll() {
    await API.clearQueue()
    removeItems(() => true)
  }

  async function clearCompleted() {
    await API.clearCompletedQueue()
    removeItems((item) => item.isDownloaded())
  }

  async function retry(song) {
    if (song.replace) return replaceAgain(song, song.replace.video_id)
    if (song.low_bitrate) return replaceLowBitrateAgain(song)
    const item = findItem(song)
    if (song.url?.trim()) {
      if (item) item.resetForRetry()
      return download(song)
    }

    // CSV imports can have metadata but no URL. Submit them to the same
    // provider search queue as the import instead of the URL endpoint.
    return requeueWithoutUrl(song, {
      ...song,
      _match_by_metadata: true,
      soundcloud_url: undefined,
    })
  }

  function retryAllFailed() {
    const failed = downloadQueue.value.filter((item) => item.isErrored())
    for (const item of failed) retry(item.song)
    return failed.length
  }

  return {
    fromURL,
    fromSongs,
    fromCsvFile,
    download,
    queue,
    retry,
    retryWithAudio,
    retryAllFailed,
    remove,
    clearAll,
    clearCompleted,
    loading,
  }
}
