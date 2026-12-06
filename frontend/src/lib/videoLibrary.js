// The Library's Videos tab (issue #680): sorting, filtering and the
// "continue watching" rules. Pure, so tests need no DOM.

/** Seconds into a video before its place is worth remembering. */
export const RESUME_AFTER = 10
/** Share of a video past which it counts as watched (place forgotten). */
export const WATCHED_SHARE = 0.95
/** Places remembered at most (the oldest go first). */
export const MAX_REMEMBERED = 200

export function videoTitle(video) {
  return String(video?.song?.title || '').trim() || fileStem(video?.file)
}

export function videoArtist(video) {
  return String(video?.song?.artist || '').trim()
}

function fileStem(file) {
  const name =
    String(file || '')
      .split('/')
      .pop() || ''
  return name.replace(/\.[^.]+$/, '')
}

const collator = new Intl.Collator(undefined, {
  sensitivity: 'base',
  numeric: true,
})

/** `videos` in the order `key` asks for: 'added' (newest first), 'title'
 * or 'artist' (then title). Never changes the list it is given. */
export function sortVideos(videos, key = 'added') {
  const list = [...(videos || [])]
  if (key === 'title') {
    return list.sort((a, b) => collator.compare(videoTitle(a), videoTitle(b)))
  }
  if (key === 'artist') {
    return list.sort(
      (a, b) =>
        collator.compare(videoArtist(a), videoArtist(b)) ||
        collator.compare(videoTitle(a), videoTitle(b))
    )
  }
  return list.sort((a, b) =>
    String(b.added_at || '').localeCompare(String(a.added_at || ''))
  )
}

/** The videos whose title, artist or album has every word of `text`. */
export function filterVideos(videos, text) {
  const words = String(text || '')
    .toLocaleLowerCase()
    .split(/\s+/)
    .filter(Boolean)
  if (!words.length) return videos || []
  return (videos || []).filter((video) => {
    const haystack = [
      videoTitle(video),
      videoArtist(video),
      video?.song?.album,
      video?.song?.album_artist,
    ]
      .join(' ')
      .toLocaleLowerCase()
    return words.every((word) => haystack.includes(word))
  })
}

/** `videos` (sorted by artist) as `[{artist, videos}]`, for headings. */
export function groupByArtist(videos) {
  const groups = []
  for (const video of videos || []) {
    const artist = videoArtist(video)
    const last = groups[groups.length - 1]
    if (last && collator.compare(last.artist, artist) === 0) {
      last.videos.push(video)
    } else {
      groups.push({ artist, videos: [video] })
    }
  }
  return groups
}

/** How far into `place` ({t, d}) the video is, 0–1 (0 when unknown). */
export function watchedShare(place) {
  const time = Number(place?.t) || 0
  const length = Number(place?.d) || 0
  if (!length || time <= 0) return 0
  return Math.min(1, time / length)
}

/** Where to start a video: its remembered place when it is worth
 * resuming (past RESUME_AFTER, short of WATCHED_SHARE), else 0. */
export function resumeAt(place, duration = 0) {
  const time = Number(place?.t) || 0
  const length = Number(duration) || Number(place?.d) || 0
  if (time < RESUME_AFTER || !length) return 0
  return time < length * WATCHED_SHARE ? time : 0
}

/**
 * `places` ({file: {t, d, at}}) with `file`'s place set to `time` of
 * `length` at `now` — or forgotten, when it is too early or the video
 * was watched to the end. Keeps the MAX_REMEMBERED most recent.
 */
export function rememberPlace(places, file, time, length, now = Date.now()) {
  const next = { ...(places || {}) }
  const t = Number(time) || 0
  const d = Number(length) || 0
  if (!file) return next
  if (t < RESUME_AFTER || !d || t >= d * WATCHED_SHARE) {
    delete next[file]
    return next
  }
  next[file] = { t: Math.round(t), d: Math.round(d), at: now }
  const files = Object.keys(next)
  if (files.length > MAX_REMEMBERED) {
    files
      .sort((a, b) => next[a].at - next[b].at)
      .slice(0, files.length - MAX_REMEMBERED)
      .forEach((old) => delete next[old])
  }
  return next
}

/** The videos to carry on with, the most recently watched first. */
export function continueWatching(videos, places) {
  return (videos || [])
    .filter((video) => resumeAt(places?.[video.file], video.duration) > 0)
    .sort((a, b) => places[b.file].at - places[a.file].at)
}

/** `list` shuffled (Fisher–Yates); `random` is injectable for tests. */
export function shuffled(list, random = Math.random) {
  const out = [...(list || [])]
  for (let i = out.length - 1; i > 0; i -= 1) {
    const j = Math.floor(random() * (i + 1))
    ;[out[i], out[j]] = [out[j], out[i]]
  }
  return out
}
