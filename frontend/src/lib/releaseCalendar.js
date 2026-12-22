// The Monitor page's Calendar tab (GET /api/monitor/calendar): the watched
// artists' releases by date. Pure, so it's unit-testable. Months are
// 'YYYY-MM' and days 'YYYY-MM-DD', as the server writes them.
import { isOn } from './artistReleases'

const pad = (n) => String(n).padStart(2, '0')

export function monthOf(day) {
  return String(day || '').slice(0, 7)
}

/** The month `by` months after (or before) `month`. */
export function shiftMonth(month, by) {
  const [year, number] = month.split('-').map(Number)
  const at = new Date(Date.UTC(year, number - 1 + by, 1))
  return `${at.getUTCFullYear()}-${pad(at.getUTCMonth() + 1)}`
}

/** First and last day of a month: `{ start, end }`. */
export function monthRange(month) {
  const [year, number] = month.split('-').map(Number)
  const last = new Date(Date.UTC(year, number, 0)).getUTCDate()
  return { start: `${month}-01`, end: `${month}-${pad(last)}` }
}

/** The weekday a week starts on in `locale`: 1 Monday ... 7 Sunday. */
export function firstWeekday(locale) {
  try {
    const at = new Intl.Locale(locale)
    return (at.getWeekInfo?.() || at.weekInfo)?.firstDay || 1
  } catch {
    return 1
  }
}

/** The cells of a month's grid: '' before its first day, then its days. */
export function monthCells(month, first = 1) {
  const [year, number] = month.split('-').map(Number)
  const weekday = new Date(Date.UTC(year, number - 1, 1)).getUTCDay() || 7
  const days = Number(monthRange(month).end.slice(8))
  return [
    ...Array((weekday - first + 7) % 7).fill(''),
    ...Array.from({ length: days }, (_, i) => `${month}-${pad(i + 1)}`),
  ]
}

/** Weekday names ('Mon'...), starting with `first`. */
export function weekdayNames(locale, first = 1) {
  // 5 January 2026 is a Monday.
  return Array.from({ length: 7 }, (_, i) =>
    format(`2026-01-${pad(5 + ((first - 1 + i) % 7))}`, locale, {
      weekday: 'short',
    })
  )
}

function format(day, locale, options) {
  const [year, month = 1, date = 1] = day.split('-').map(Number)
  const at = new Date(Date.UTC(year, month - 1, date))
  const utc = { ...options, timeZone: 'UTC' }
  try {
    return new Intl.DateTimeFormat(locale, utc).format(at)
  } catch {
    return new Intl.DateTimeFormat('en', utc).format(at)
  }
}

/** 'December 2026'. */
export function monthTitle(month, locale) {
  return format(month, locale, { month: 'long', year: 'numeric' })
}

/** 'Friday 4 December'. */
export function dayTitle(day, locale) {
  return format(day, locale, { weekday: 'long', day: 'numeric', month: 'long' })
}

/**
 * The releases the calendar shows: what the watches download, what the
 * library has something of and what was switched off by hand (so it can be
 * switched on again), or with `all` everything the artists release.
 */
export function shownReleases(releases, all = false) {
  return all
    ? releases
    : releases.filter(
        (release) =>
          isOn(release) || release.have > 0 || release.state === 'off'
      )
}

/** The releases of `month` with an exact day: `[{ day, releases }]`. */
export function daysOf(releases, month) {
  const days = new Map()
  for (const release of releases) {
    const day = release.release_date
    if (day.length !== 10 || monthOf(day) !== month) continue
    if (!days.has(day)) days.set(day, [])
    days.get(day).push(release)
  }
  return [...days.keys()]
    .sort()
    .map((day) => ({ day, releases: days.get(day) }))
}

/** The releases known to come in `month`, but not on which day. */
export function sometimeIn(releases, month) {
  return releases.filter((release) => release.release_date === month)
}

/** The releases announced for `month`'s year, with nothing closer. */
export function sometimeInYear(releases, month) {
  return releases.filter(
    (release) => release.release_date === month.slice(0, 4)
  )
}

/** The first month after `month` with a release in it, or ''. */
export function nextMonthWith(releases, month) {
  return (
    releases
      .map((release) => monthOf(release.release_date))
      .filter((at) => at.length === 7 && at > month)
      .sort()[0] || ''
  )
}
