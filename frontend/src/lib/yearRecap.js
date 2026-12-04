// Your year in music (GET /api/stats/year): which year cards the Stats page
// shows, the year a route asks for, and the labels and bars the recap page
// draws. Pure functions - the page does the requests.
import { sparkline } from './watchStats'

/** The first year the server can be asked for. */
export const FIRST_YEAR = 2000

/**
 * The year a route's `:year` names: a whole number from `FIRST_YEAR` to
 * next year, else `null`.
 */
export function routeYear(value, today = new Date()) {
  const text = String(value ?? '').trim()
  if (!/^\d{4}$/.test(text)) return null
  const year = Number(text)
  return year >= FIRST_YEAR && year <= today.getFullYear() + 1 ? year : null
}

/**
 * The years the Stats page offers a "Your year in music" card for, given
 * the years the account has plays in (`years`, from `GET /api/stats`): the
 * current year when it has plays, else the year before; in January the
 * year just ended too, first - it's the one complete.
 */
export function recapCardYears(years, today = new Date()) {
  const played = new Set((years || []).map(Number))
  const current = today.getFullYear()
  const previous = current - 1
  const january = today.getMonth() === 0
  const cards = []
  if (played.has(previous) && (january || !played.has(current))) {
    cards.push(previous)
  }
  if (played.has(current)) cards.push(current)
  return cards
}

/**
 * The years the recap page's picker lists: those with plays plus the one
 * shown (which may have none), newest first.
 */
export function pickerYears(years, shown) {
  const all = new Set((years || []).map(Number))
  if (shown) all.add(Number(shown))
  return [...all].filter(Number.isFinite).sort((a, b) => b - a)
}

/** Whole minutes of listening in `seconds`. */
export function minutesOf(seconds) {
  return Math.floor(Math.max(0, Number(seconds) || 0) / 60)
}

function utcDate(day) {
  const date = new Date(`${day}T00:00:00Z`)
  return Number.isNaN(date.getTime()) ? null : date
}

/**
 * A day (`'2026-03-14'`) in the page's language; `options` as for
 * `toLocaleDateString` (default: `14 March 2026`).
 */
export function dayLabel(day, locale = 'en', options = {}) {
  const date = utcDate(day)
  if (!date) return String(day || '')
  const shown = Object.keys(options).length
    ? options
    : { day: 'numeric', month: 'long', year: 'numeric' }
  try {
    return date.toLocaleDateString(locale, { ...shown, timeZone: 'UTC' })
  } catch {
    return date.toISOString().slice(0, 10)
  }
}

/** Month `month` (1-12) by name in the page's language. */
export function monthLabel(month, locale = 'en', style = 'long') {
  const date = new Date(Date.UTC(2001, Number(month) - 1, 1))
  try {
    return date.toLocaleDateString(locale, { month: style, timeZone: 'UTC' })
  } catch {
    return String(month)
  }
}

/**
 * The month with the most plays (then the most listened, then the
 * earliest): `{ month, plays, seconds }`, or `null` without plays.
 */
export function biggestMonth(months) {
  let best = null
  for (const month of months || []) {
    const plays = Number(month?.plays) || 0
    const seconds = Number(month?.seconds) || 0
    if (!plays) continue
    if (
      !best ||
      plays > best.plays ||
      (plays === best.plays && seconds > best.seconds)
    ) {
      best = { month: Number(month.month), plays, seconds }
    }
  }
  return best
}

/**
 * The month chart's bars, January first: `{ month, value, height, top }`,
 * `height` from 0 to 1 against the busiest month and `top` true for the
 * biggest one (`biggestMonth`).
 */
export function monthBars(months) {
  const list = months || []
  const best = biggestMonth(list)
  return sparkline(list.map((month) => Number(month?.plays) || 0)).map(
    (height, index) => ({
      month: Number(list[index]?.month) || index + 1,
      value: Number(list[index]?.plays) || 0,
      seconds: Number(list[index]?.seconds) || 0,
      height,
      top: Boolean(best) && best.month === Number(list[index]?.month),
    })
  )
}

/**
 * The genres the recap lists (the first `limit`), each with its `share`
 * (0 to 1) of the plays whose song has a genre.
 */
export function topGenres(report, limit = 5) {
  const genres = report?.genres || []
  const total =
    genres.reduce((sum, row) => sum + (Number(row.plays) || 0), 0) +
    (Number(report?.other_genres?.plays) || 0)
  return genres.slice(0, limit).map((row) => ({
    ...row,
    share: total ? (Number(row.plays) || 0) / total : 0,
  }))
}

/** Whether a year report holds any play. */
export function hasPlays(report) {
  return (Number(report?.totals?.plays) || 0) > 0
}
