// Your year in music as a story: what Rewind's slides (src/vendor/rewind)
// need, from a year report (GET /api/stats/year). `storyWords` says it all
// in the page's language; `storyStats` is Rewind's stats object, with its
// playful listening personality (ported from its js/stats.js, MIT,
// Copyright (c) 2026 Rewind contributors). Pure functions.
import { biggestMonth, dayLabel, monthLabel } from './yearRecap'

/** Fewer plays than this don't make a story. */
export const STORY_MIN_PLAYS = 10

/** Whether a year report has enough in it for the story. */
export function hasStory(report) {
  return (Number(report?.totals?.plays) || 0) >= STORY_MIN_PLAYS
}

function intl(make, fallback) {
  try {
    return make()
  } catch {
    return fallback
  }
}

/** Every text of the story, from the translator `t`. */
export function storyWords(report, t, locale = 'en') {
  const year = String(report?.year ?? '')
  const number = (value) =>
    intl(
      () => new Intl.NumberFormat(locale).format(Math.round(value)),
      String(Math.round(value))
    )
  const percent = (share) =>
    intl(
      () =>
        new Intl.NumberFormat(locale, {
          style: 'percent',
          maximumFractionDigits: 0,
        }).format(share),
      `${Math.round(share * 100)}%`
    )
  const date = (day) => dayLabel(day, locale, { day: 'numeric', month: 'long' })
  // 7 January 2001 was a Sunday, Rewind's first day of the week.
  const weekday = (index) =>
    dayLabel(`2001-01-${String(7 + index).padStart(2, '0')}`, locale, {
      weekday: 'long',
    })
  const hour = (value) =>
    intl(
      () =>
        new Date(Date.UTC(2001, 0, 1, value)).toLocaleTimeString(locale, {
          hour: 'numeric',
          timeZone: 'UTC',
        }),
      `${value}:00`
    )
  const count = (key) => (value) => t(key, { count: Math.round(value) })
  return {
    number,
    percent,
    date,
    weekday,
    hour,
    month: (index) => monthLabel(index + 1, locale),
    monthInitial: (index) => monthLabel(index + 1, locale, 'narrow'),
    title: t('yearRecap.title'),
    lede: t('yearStory.lede'),
    since: (day) => t('yearStory.since', { date: date(day) }),
    listenedFor: t('yearStory.listenedFor'),
    minutes: count('yearStory.minutes'),
    nonStop: (minutes) =>
      minutes >= 1440
        ? t('yearStory.nonStopDays', {
            count: Math.round(minutes / 144) / 10,
          })
        : t('yearStory.nonStopHours', { count: Math.round(minutes / 60) }),
    plays: count('stats.plays'),
    songCount: count('stats.songs'),
    artistCount: count('yearStory.artistCount'),
    monthByMonth: t('yearRecap.monthsTitle'),
    loudestMonth: t('yearStory.loudestMonth'),
    monthAlone: count('yearStory.monthAlone'),
    topArtist: t('yearStory.topArtist'),
    hours: count('yearStory.hours'),
    shareOfYear: (share) =>
      t('yearStory.shareOfYear', { percent: percent(share) }),
    topFive: t('yearStory.topFive'),
    artists: t('stats.tileArtists'),
    songs: t('stats.tileSongs'),
    topAlbums: t('yearStory.topAlbums'),
    howYouListened: t('yearStory.howYouListened'),
    habits: t('yearStory.habits'),
    peakHour: t('yearStory.peakHour'),
    favouriteDay: t('yearStory.favouriteDay'),
    streak: t('yearRecap.streak'),
    days: count('yearStory.days'),
    streakBody: t('yearStory.streakBody'),
    biggestDay: t('yearRecap.busiestDay'),
    onRepeat: (song) =>
      t('yearStory.onRepeat', {
        title: song.name,
        artist: song.artist,
        count: song.plays,
      }),
    personality: t('yearStory.personality'),
    thatWas: t('yearStory.thatWas', { year }),
    cardAlt: t('yearRecap.imageAlt', { year }),
    formatStory: t('yearRecap.formatStory'),
    formatSquare: t('yearRecap.formatSquare'),
    saveImage: t('yearRecap.saveImage'),
    share: t('yearRecap.share'),
    replay: t('yearStory.replay'),
    credit: t('yearStory.credit', { name: 'Rewind' }),
    previous: t('yearStory.previous'),
    next: t('yearStory.next'),
  }
}

/**
 * The strongest signal of the year, as Rewind scores it: which of
 * `devotee`, `explorer`, `nightOwl`, `earlyBird`, `repeater` and `ritual`,
 * and the numbers its text names.
 */
export function listeningPersonality(report) {
  const totals = report?.totals || {}
  const plays = Math.max(1, Number(totals.plays) || 0)
  const songs = Math.max(1, Number(totals.songs) || 0)
  const artists = Number(totals.artists) || 0
  const top = report?.top_artists?.[0]
  const hours = report?.hours || []
  const share = (list) =>
    list.reduce((sum, hour) => sum + (Number(hours[hour]) || 0), 0) / plays
  const top1 = (Number(top?.plays) || 0) / plays
  const night = share([22, 23, 0, 1, 2, 3, 4])
  const morning = share([5, 6, 7, 8, 9])
  const repeat = plays / songs
  const active = Number(report?.active_days) || 0
  return [
    { kind: 'devotee', score: top1 * 4, artist: top?.name, share: top1 },
    { kind: 'explorer', score: (artists / plays) * 5, count: artists },
    { kind: 'nightOwl', score: night * 2.2, share: night },
    { kind: 'earlyBird', score: morning * 2.6, share: morning },
    {
      kind: 'repeater',
      score: Math.min(1, (repeat - 1) / 6),
      times: Math.round(repeat * 10) / 10,
    },
    { kind: 'ritual', score: (active / 365) * 0.9, count: active },
  ].sort((a, b) => b.score - a.score)[0]
}

function personalityText(report, t, words) {
  const { kind, artist, share, count, times } = listeningPersonality(report)
  return {
    name: t(`yearStory.${kind}`),
    text: t(`yearStory.${kind}Body`, {
      artist: artist || '',
      percent: words.percent(share || 0),
      count: count ?? 0,
      times: times ?? 0,
    }),
  }
}

/**
 * Rewind's stats object. `pictures` gives the picture URLs to try, best
 * first, for a row of the report: `{ artist(row), cover(row) }`.
 */
export function storyStats(report, t, locale, pictures) {
  const words = storyWords(report, t, locale)
  const totals = report.totals
  const byMonth = (report.months || []).map((month) => month.plays)
  const byHour = report.hours || []
  const repeat = report.on_repeat
  return {
    words,
    year: report.year,
    since: report.since,
    totalPlays: totals.plays,
    totalMinutes: Math.floor(totals.seconds / 60),
    uniqueArtists: totals.artists,
    uniqueTracks: totals.songs,
    topArtists: (report.top_artists || []).map((row) => ({
      name: row.name,
      plays: row.plays,
      ms: row.seconds * 1000,
      share: totals.plays ? row.plays / totals.plays : 0,
      imageSrc: pictures.artist(row),
    })),
    topAlbums: (report.top_albums || []).map((row) => ({
      name: row.name,
      artist: row.artist,
      plays: row.plays,
      coverSrc: pictures.cover(row),
    })),
    topTracks: (report.top_songs || []).map((row) => ({
      name: row.title,
      artist: row.artist,
      album: row.album,
      plays: row.plays,
      coverSrc: pictures.cover(row),
    })),
    byMonth,
    byHour,
    byWeekday: report.weekdays || [],
    peakMonth: (biggestMonth(report.months)?.month || 1) - 1,
    peakHour: Math.max(0, byHour.indexOf(Math.max(...byHour))),
    streak: report.streak?.days || 0,
    biggestDay: report.busiest_day
      ? [report.busiest_day.date, report.busiest_day.plays]
      : null,
    onRepeat: repeat
      ? { name: repeat.title, artist: repeat.artist, plays: repeat.plays }
      : null,
    personality: personalityText(report, t, words),
  }
}
