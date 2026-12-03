// The Stats page (GET /api/stats): the periods it offers, what the player
// reports when a song has played long enough, and the rows and bars the
// page draws. Pure functions - the page and the player do the requests.
import { listenArtist } from './discover'
import { groupingArtistName } from './library'
import { splitLength } from './format'
import { sparkline } from './watchStats'

/** The periods the page offers, in days; `0` is all time. */
export const STATS_PERIODS = [7, 30, 90, 365, 0]
export const ALL_TIME = 0
export const DEFAULT_PERIOD = 30

/** A stored period, or the default when it isn't one the page offers. */
export function cleanPeriod(value) {
  const days = Number(value)
  return STATS_PERIODS.includes(days) ? days : DEFAULT_PERIOD
}

/** The viewer's UTC offset in minutes east of UTC (`60` for UTC+1). */
export function utcOffsetMinutes(date = new Date()) {
  return -date.getTimezoneOffset() || 0
}

function text(value) {
  return typeof value === 'string' ? value.trim() : ''
}

/**
 * What the player reports once `track` has played long enough to count,
 * or `null` for what doesn't count (no track, a podcast episode, a
 * preview, a song with no artist):
 *
 * - a library file: `{ stream: false, body }` for
 *   `POST /api/discover/listens` - Discover counts it under the artist
 *   the Library groups it by, and the play history takes the song from
 *   the library (`file`); the rest is there in case it can't;
 * - a streamed song that isn't in the library: `{ stream: true, body }`
 *   for `POST /api/stats/listens` - the play history only.
 */
export function listenReport(track) {
  if (!track || track.isPodcast || track.isPreview) return null
  // A library file counts for Discover's own artist (listenArtist).
  const artist = track.file ? listenArtist(track) : groupingArtistName(track)
  if (!artist) return null
  const song = {
    artist,
    title: text(track.title),
    album: text(track.album),
    duration: Math.max(0, Number(track.duration) || 0),
  }
  if (track.file) {
    return {
      stream: false,
      body: { ...song, file: track.file, genre: text(track.genre) },
    }
  }
  if (track.stream && song.title) return { stream: true, body: song }
  return null
}

/** `seconds` of listening as `{ hours, minutes }` (see `splitLength`). */
export function listeningTime(seconds) {
  return splitLength(Math.max(0, Number(seconds) || 0))
}

/**
 * The chart's bars for `key` (`plays`, `seconds`, `songs`, `bytes`) of
 * each bucket of `series`, oldest first: `{ value, height, bucket }`,
 * `height` from 0 to 1 against the tallest.
 */
export function seriesBars(series, key) {
  const list = series || []
  return sparkline(list.map((bucket) => Number(bucket?.[key]) || 0)).map(
    (height, index) => ({
      value: Number(list[index]?.[key]) || 0,
      height,
      bucket: list[index],
    })
  )
}

function utcDate(day) {
  const date = new Date(`${day}T00:00:00Z`)
  return Number.isNaN(date.getTime()) ? null : date
}

function formatDate(day, locale, options) {
  const date = utcDate(day)
  if (!date) return String(day || '')
  try {
    return date.toLocaleDateString(locale, { ...options, timeZone: 'UTC' })
  } catch {
    return date.toISOString().slice(0, 10)
  }
}

/**
 * What a bar covers, in the page's language: a day (`Dec 2`), a week
 * (`Nov 26 – Dec 2`) or a month (`November 2026`).
 */
export function bucketLabel(bucket, unit, locale = 'en') {
  const short = { month: 'short', day: 'numeric' }
  if (unit === 'month') {
    return formatDate(bucket?.start, locale, {
      month: 'long',
      year: 'numeric',
    })
  }
  const start = formatDate(bucket?.start, locale, short)
  if (unit === 'week' && bucket?.end && bucket.end !== bucket.start) {
    return `${start} – ${formatDate(bucket.end, locale, short)}`
  }
  return start
}

/**
 * A top list as the page shows it: each row with its place (`rank`, from
 * 1) and `share` of the first row's `key`, for the thin bar under it.
 */
export function rankRows(rows, key = 'plays') {
  const list = rows || []
  const top = Math.max(1, ...list.map((row) => Number(row?.[key]) || 0))
  return list.map((row, index) => ({
    ...row,
    rank: index + 1,
    share: (Number(row?.[key]) || 0) / top,
  }))
}

/**
 * The genre breakdown: each listed genre with its `share` (0 to 1) of
 * the plays whose song has a genre - the ones not listed by name
 * included - and the plays with none apart.
 */
export function genreRows(listening) {
  const genres = listening?.genres || []
  const other = listening?.other_genres || { count: 0, plays: 0 }
  const total =
    genres.reduce((sum, row) => sum + (Number(row.plays) || 0), 0) +
    (Number(other.plays) || 0)
  return {
    rows: genres.map((row) => ({
      ...row,
      share: total ? (Number(row.plays) || 0) / total : 0,
    })),
    other: {
      count: Number(other.count) || 0,
      plays: Number(other.plays) || 0,
      share: total ? (Number(other.plays) || 0) / total : 0,
    },
    none: Number(listening?.no_genre?.plays) || 0,
  }
}
