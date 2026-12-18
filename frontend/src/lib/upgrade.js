// Library upgrade: run state and progress maths. Pure, so it's
// unit-testable and the view only has to render what these return.

/** Categories the backend scans for, in the order they're shown. */
export const CATEGORIES = ['artwork', 'lyrics', 'metadata']
// Opt-in kinds a scan only looks for when asked: ISRCs for older
// files (from Deezer, or by their sound with AcoustID), ReplayGain tags,
// music videos for songs without one (looked up, then downloaded), a
// check of the saved ones by their YouTube titles, the files for media
// servers next to them, more live videos for songs that have theirs,
// and Deemix's replacement audio.
const SUPPORTED_CATEGORIES = [
  ...CATEGORIES,
  'isrc',
  'acoustid',
  'replaygain',
  'music_video_lookup',
  'music_video',
  'music_video_check',
  'music_video_files',
  'music_video_live',
  'audio',
]

/** Songs one "download the picked videos" request may name. */
export const MAX_PICKED_VIDEOS = 1000

/**
 * Step 1 for songs without a music video: look each one up and list
 * what was found. Nothing is downloaded. With `files`, only those songs
 * (the ones whose saved video was just removed to look for another).
 */
export function videoLookupScan(recheckDays, files) {
  return {
    recheck_days: recheckDays,
    categories: ['music_video_lookup'],
    start_after_scan: true,
    ...(files?.length ? { files: [...files] } : {}),
  }
}

/**
 * Check the saved music videos by their YouTube titles: a playthrough or
 * the song's audio with a picture is listed to look at. Nothing is
 * downloaded or changed.
 */
export function videoCheckScan(recheckDays) {
  return {
    recheck_days: recheckDays,
    categories: ['music_video_check'],
    start_after_scan: true,
  }
}

/**
 * Write the files media servers read next to the saved music videos
 * (.nfo, poster, MP4 tags): for the videos that have none yet, or with
 * `all`, for every one again. Nothing is downloaded.
 */
export function videoFilesScan(recheckDays, { all = false } = {}) {
  return {
    recheck_days: all ? 0 : recheckDays,
    categories: ['music_video_files'],
    start_after_scan: true,
  }
}

/**
 * More live videos for the songs of the listed artists that have their
 * video: looked up and saved in one go, a few per song.
 */
export function videoLiveScan(recheckDays) {
  return {
    recheck_days: recheckDays,
    categories: ['music_video_live'],
    start_after_scan: true,
  }
}

function onlyCategory(status, name) {
  const categories = status?.options?.categories
  return (
    Array.isArray(categories) &&
    categories.length === 1 &&
    categories[0] === name
  )
}

/**
 * True for a run that only looked music videos up. It saved and changed
 * nothing, so the page must not word it as an upgrade.
 */
export function isVideoLookup(status) {
  return onlyCategory(status, 'music_video_lookup')
}

/** True for a run that only checked the saved music videos. */
export function isVideoCheck(status) {
  return onlyCategory(status, 'music_video_check')
}

/** True for a run that only wrote the files for media servers. */
export function isVideoFiles(status) {
  return onlyCategory(status, 'music_video_files')
}

const FLAGGED_REASONS = {
  other: 'upgrade.videoFlaggedOther',
  audio: 'upgrade.videoFlaggedAudio',
}

/** The message key saying why a check listed a saved video ('' if not). */
export function flaggedReason(kind) {
  return FLAGGED_REASONS[kind] || ''
}

const RUN_LABELS = {
  working: 'upgrade.working',
  paused: 'upgrade.paused',
  done: 'upgrade.done',
  cancelled: 'upgrade.cancelled',
  completed: 'upgrade.completed',
  skipped: 'upgrade.skipped',
  failed: 'upgrade.failed',
  queued: 'upgrade.queued',
}

const LOOKUP_LABELS = {
  ...RUN_LABELS,
  working: 'upgrade.videoLookupWorking',
  paused: 'upgrade.videoLookupPaused',
  done: 'upgrade.videoLookupDone',
  cancelled: 'upgrade.videoLookupCancelled',
  completed: 'upgrade.videoLookupFound',
  skipped: 'upgrade.videoLookupNone',
}

const CHECK_LABELS = {
  ...RUN_LABELS,
  working: 'upgrade.videoCheckWorking',
  paused: 'upgrade.videoCheckPaused',
  done: 'upgrade.videoCheckDone',
  cancelled: 'upgrade.videoCheckCancelled',
  completed: 'upgrade.videoCheckChecked',
  skipped: 'upgrade.videoCheckSkipped',
}

const FILES_LABELS = {
  ...RUN_LABELS,
  working: 'upgrade.videoFilesWorking',
  paused: 'upgrade.videoFilesPaused',
  done: 'upgrade.videoFilesDone',
  cancelled: 'upgrade.videoFilesCancelled',
  completed: 'upgrade.videoFilesWritten',
  skipped: 'upgrade.videoFilesSkipped',
}

/**
 * The message keys of a run's titles, tallies and job badges: a lookup
 * "found" videos, a check "checked" them and the files run "wrote" them
 * where an upgrade "upgraded" tracks.
 */
export function runLabels(status) {
  if (isVideoLookup(status)) return LOOKUP_LABELS
  if (isVideoCheck(status)) return CHECK_LABELS
  if (isVideoFiles(status)) return FILES_LABELS
  return RUN_LABELS
}

/**
 * Step 2: download the found videos, all of them or only those of the
 * songs in `files`.
 */
export function videoDownloadScan(files) {
  return {
    categories: ['music_video'],
    start_after_scan: true,
    ...(files?.length ? { files: [...files] } : {}),
  }
}

/** The found videos whose song, artist, album or video matches `query`. */
export function filterVideoFinds(finds, query) {
  const needle = String(query || '')
    .trim()
    .toLowerCase()
  if (!needle) return finds
  return finds.filter((find) =>
    [
      find.song_title,
      find.song_artist,
      find.album,
      find.video_title,
      find.video_artist,
    ]
      .join('\n')
      .toLowerCase()
      .includes(needle)
  )
}

/**
 * The found videos by video: `{ videoId, video, files, finds }` for each,
 * where its first song comes. `video` is that song's row (the video's
 * title, length and badges); a video found for an album's song and the
 * single's is one group of two, downloaded once.
 */
export function groupVideoFinds(finds) {
  const groups = new Map()
  for (const find of finds) {
    const key = find.video_id || `file:${find.file}`
    let group = groups.get(key)
    if (!group) {
      group = { videoId: find.video_id, video: find, files: [], finds: [] }
      groups.set(key, group)
    }
    group.files.push(find.file)
    group.finds.push(find)
  }
  return [...groups.values()]
}

/** Whether a group's video is the official one of a song that has a live
 * video already (`beside`): it is saved next to that one. */
export function besideLive(group) {
  return group.finds.some((find) => find.beside === 'live')
}

/** Whether `picked` holds `'all'`, `'some'` or `'none'` of `files`. */
export function pickedState(picked, files) {
  const set = new Set(picked)
  const ticked = files.filter((file) => set.has(file)).length
  if (!ticked) return 'none'
  return ticked === files.length ? 'all' : 'some'
}

/**
 * How many downloads the ticked songs cost: with `shared` `'link'`
 * (`music_video_shared`) a video several of them share is one, with
 * `'download'` each song downloads its own.
 */
export function downloadsFor(finds, picked, shared) {
  const ticked = new Set(picked)
  const songs = finds.filter((find) => ticked.has(find.file))
  if (shared === 'download') return songs.length
  return new Set(songs.map((find) => find.video_id || find.file)).size
}

/** `picked` with `files` all ticked (`on`) or all unticked. */
export function pickFiles(picked, files, on) {
  const these = new Set(files)
  const kept = picked.filter((file) => !these.has(file))
  return on ? [...kept, ...files] : kept
}

/** Only explicit catalog tracks can override an old album label. */
export function deezerRecordingId(value) {
  try {
    const url = new URL(String(value || '').trim())
    if (
      url.protocol !== 'https:' ||
      !['deezer.com', 'www.deezer.com'].includes(url.hostname) ||
      url.username ||
      url.password ||
      url.port
    )
      return ''
    return (
      url.pathname.match(
        /^\/(?:[a-z]{2}\/)?track\/([1-9][0-9]{0,19})\/?$/
      )?.[1] || ''
    )
  } catch {
    return ''
  }
}

/** Where artwork may come from; `highest` compares every source. */
export const ARTWORK_SOURCES = ['highest', 'spotify', 'itunes', 'youtube-music']

/** Target sizes offered for "upgrade artwork below". */
export const ARTWORK_SIZES = [300, 600, 1000, 1200, 1400]

const EMPTY_COUNTS = {
  total: 0,
  queued: 0,
  running: 0,
  completed: 0,
  skipped: 0,
  failed: 0,
  finished: 0,
  processed_bytes: 0,
}

/** A `GET /api/library/upgrade` payload with every field present. */
export function normalizeStatus(payload) {
  const data = payload || {}
  const run = data.run || null
  return {
    state: String(data.state || 'idle'),
    deemixAvailable: Boolean(data.deemix_available),
    finalizationError: String(data.finalization_error || ''),
    // Why the run paused itself (disk at its limit, YouTube said no).
    pauseReason: String(data.pause_reason || ''),
    // Music videos looked up and waiting to be picked.
    musicVideosFound: Number(data.music_videos_found) || 0,
    musicVideosFlagged: Number(data.music_videos_flagged) || 0,
    // How many artists the lookup is limited to (0 = every artist).
    musicVideoArtists: Number(data.music_video_artists) || 0,
    // Whether the files for media servers are written (Settings).
    musicVideoMediaFiles: Boolean(data.music_video_media_files),
    // Whether more live videos are looked for (Settings).
    musicVideoMoreLive: Boolean(data.music_video_more_live),
    replacements: data.replacements || {},
    run,
    counts: { ...EMPTY_COUNTS, ...(data.counts || {}) },
    scan: {
      scanned: Number(data.scan?.scanned) || 0,
      total: Number(data.scan?.total) || 0,
    },
    summary: {
      categories: data.summary?.categories || {},
      categoryBytes: data.summary?.category_bytes || {},
      tracks: Number(data.summary?.tracks) || 0,
      // Tracks the scan didn't read because every category had been
      // looked at recently enough.
      recentlyChecked: Number(data.summary?.recently_checked) || 0,
      // Of the tracks missing lyrics, those with only unsynced ones
      // (Time-synced lyrics only).
      plainLyricsOnly: Number(data.summary?.plain_lyrics_only) || 0,
      libraryTracks: Number(data.summary?.library_tracks) || 0,
      libraryBytes: Number(data.summary?.library_bytes) || 0,
    },
    options: run?.options || {},
    // How the lyrics part of the run went.
    lyrics: {
      added: Number(data.lyrics?.added) || 0,
      notFound: Number(data.lyrics?.not_found) || 0,
      failed: Number(data.lyrics?.failed) || 0,
      pending: Number(data.lyrics?.pending) || 0,
    },
  }
}

export function isScanning(state) {
  return state === 'scanning'
}

export function isRunning(state) {
  return state === 'running'
}

/** True while a scan or a run is working: the UI shows progress. */
export function isBusy(state) {
  return isScanning(state) || isRunning(state)
}

/** A finished scan with something to do is waiting for confirmation. */
export function isWaitingToStart(status) {
  return status.state === 'ready' && status.counts.total > 0
}

export function canScan(state) {
  return !isBusy(state)
}

export function canPause(state) {
  return isRunning(state)
}

export function canResume(state) {
  return state === 'paused'
}

/**
 * Only a run that has actually started can be stopped. A scan waiting
 * for confirmation is dropped by scanning again, not by "Stop", which
 * next to the start button would read as "don't upgrade anything".
 */
export function canCancel(state) {
  return isRunning(state) || state === 'paused'
}

function pct(done, total) {
  if (!total) return 0
  return Math.max(0, Math.min(100, Math.round((done / total) * 100)))
}

/** `{ done, total, pct }` over the tracks queued for this run. */
export function trackProgress(counts) {
  return {
    done: counts.finished,
    total: counts.total,
    pct: pct(counts.finished, counts.total),
  }
}

/**
 * `{ done, total, pct }` in bytes. Sizes come from the queued files, so
 * this is an estimate — it's here because "8 of 51 GB" reads better than
 * a track count on a library that takes hours.
 */
export function byteProgress(counts, queuedBytes) {
  return {
    done: counts.processed_bytes,
    total: queuedBytes,
    pct: pct(counts.processed_bytes, queuedBytes),
  }
}

export function scanProgress(scan) {
  return { ...scan, pct: pct(scan.scanned, scan.total) }
}

/** Total bytes of the tracks a scan queued, for the byte estimate. */
export function queuedBytes(summary) {
  return SUPPORTED_CATEGORIES.reduce(
    (max, name) => Math.max(max, Number(summary.categoryBytes[name]) || 0),
    0
  )
}

/** Categories a scan actually found something for. */
export function foundCategories(summary) {
  return SUPPORTED_CATEGORIES.filter(
    (name) => (summary.categories[name] || 0) > 0
  )
}

/**
 * The categories to pre-tick: everything the scan found. The user
 * unticks what they don't want before starting.
 */
export function defaultSelection(summary) {
  return foundCategories(summary)
}

export function toggleCategory(selected, name, on) {
  const next = new Set(selected)
  if (on) next.add(name)
  else next.delete(name)
  return SUPPORTED_CATEGORIES.filter((item) => next.has(item))
}

/** Tracks that would run, given a selection (a track may need several). */
export function selectedTrackCount(summary, selected) {
  return selected.reduce(
    (max, name) => Math.max(max, Number(summary.categories[name]) || 0),
    0
  )
}

const STATUS_ORDER = ['running', 'failed', 'queued', 'done', 'skipped']

/** Group job rows by status, in the order the UI lists them. */
export function groupJobs(jobs) {
  const groups = new Map(STATUS_ORDER.map((status) => [status, []]))
  for (const job of jobs || []) {
    const bucket = groups.get(job.status)
    if (bucket) bucket.push(job)
  }
  return STATUS_ORDER.map((status) => ({
    status,
    jobs: groups.get(status),
  })).filter((group) => group.jobs.length > 0)
}

/** `artwork 1200px (itunes)` -> `1200px`, for a compact row badge. */
export function artworkSizeFromDetail(detail) {
  const match = /(\d+)px/.exec(String(detail || ''))
  return match ? `${match[1]}px` : ''
}
