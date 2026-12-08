import { nextTick, ref } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  recordListen: vi.fn(() => Promise.resolve({})),
  recordStreamListen: vi.fn(() => Promise.resolve({})),
}))
vi.mock('/src/model/api', () => ({ default: api }))

const player = vi.hoisted(() => ({}))
vi.mock('/src/model/player', () => ({ usePlayer: () => player }))

import {
  ALL_TIME,
  STATS_PERIODS,
  bucketLabel,
  cleanPeriod,
  genreRows,
  listenReport,
  listeningTime,
  rankRows,
  seriesBars,
  utcOffsetMinutes,
} from '../lib/stats'

const libraryTrack = (extra = {}) => ({
  file: 'Air/Moon Safari/Playground Love.mp3',
  title: 'Playground Love',
  artists: ['Air', 'Gordon Tracks'],
  albumArtist: 'Air',
  album: 'Moon Safari',
  genre: 'Electronic',
  duration: 213,
  ...extra,
})

const streamTrack = (extra = {}) => ({
  file: '',
  stream: true,
  video_id: 'dQw4w9WgXcQ',
  title: 'Teardrop',
  artist: 'Massive Attack',
  albumArtist: 'Massive Attack',
  album: 'Mezzanine',
  duration: 330,
  ...extra,
})

describe('listenReport', () => {
  it('sends a library song to Discover, with what the play history needs', () => {
    expect(listenReport(libraryTrack())).toEqual({
      stream: false,
      body: {
        artist: 'Air',
        title: 'Playground Love',
        album: 'Moon Safari',
        duration: 213,
        file: 'Air/Moon Safari/Playground Love.mp3',
        genre: 'Electronic',
      },
    })
  })

  it('counts a compilation track for its own artist, like Discover', () => {
    const report = listenReport(
      libraryTrack({ albumArtist: 'Various Artists', artists: ['Beck'] })
    )
    expect(report.body.artist).toBe('Beck')
  })

  it('sends a streamed song to the play history only', () => {
    expect(listenReport(streamTrack())).toEqual({
      stream: true,
      body: {
        artist: 'Massive Attack',
        title: 'Teardrop',
        album: 'Mezzanine',
        duration: 330,
      },
    })
  })

  it('leaves out podcasts, previews and songs it cannot name', () => {
    expect(listenReport(null)).toBeNull()
    expect(listenReport(libraryTrack({ isPodcast: true }))).toBeNull()
    expect(listenReport(streamTrack({ isPreview: true }))).toBeNull()
    expect(listenReport(streamTrack({ title: ' ' }))).toBeNull()
    expect(
      listenReport(streamTrack({ artist: '', albumArtist: '' }))
    ).toBeNull()
    expect(listenReport({ title: 'No file, no stream', artist: 'A' })).toBe(
      null
    )
  })

  it('keeps the body to plain values', () => {
    const report = listenReport(
      libraryTrack({ title: undefined, album: 7, duration: 'long' })
    )
    expect(report.body).toMatchObject({ title: '', album: '', duration: 0 })
  })
})

describe('periods', () => {
  it('offers 7, 30, 90 and 365 days and all time', () => {
    expect(STATS_PERIODS).toEqual([7, 30, 90, 365, ALL_TIME])
    expect(cleanPeriod(0)).toBe(0)
    expect(cleanPeriod('90')).toBe(90)
    expect(cleanPeriod(14)).toBe(30)
    expect(cleanPeriod(undefined)).toBe(30)
  })

  it('sends the UTC offset east of UTC', () => {
    expect(utcOffsetMinutes({ getTimezoneOffset: () => -60 })).toBe(60)
    expect(utcOffsetMinutes({ getTimezoneOffset: () => 300 })).toBe(-300)
    expect(Object.is(utcOffsetMinutes({ getTimezoneOffset: () => 0 }), 0)).toBe(
      true
    )
  })
})

describe('what the page draws', () => {
  const series = [
    { start: '2026-11-26', end: '2026-12-02', plays: 2, seconds: 400 },
    { start: '2026-12-03', end: '2026-12-09', plays: 0, seconds: 0 },
    { start: '2026-12-10', end: '2026-12-10', plays: 4, seconds: 900 },
  ]

  it('scales the bars to the tallest', () => {
    expect(seriesBars(series, 'plays').map((bar) => bar.height)).toEqual([
      0.5, 0, 1,
    ])
    expect(seriesBars(series, 'plays')[2]).toMatchObject({
      value: 4,
      bucket: series[2],
    })
    expect(seriesBars(null, 'plays')).toEqual([])
  })

  it('names a day, a week or a month', () => {
    expect(bucketLabel(series[2], 'day', 'en')).toBe('Dec 10')
    expect(bucketLabel(series[0], 'week', 'en')).toBe('Nov 26 – Dec 2')
    expect(bucketLabel(series[2], 'week', 'en')).toBe('Dec 10')
    expect(bucketLabel({ start: '2026-11-01' }, 'month', 'en')).toBe(
      'November 2026'
    )
    expect(bucketLabel({ start: 'nope' }, 'day', 'en')).toBe('nope')
  })

  it('ranks a top list against its first row', () => {
    const rows = rankRows([
      { name: 'Air', plays: 8 },
      { name: 'Beck', plays: 2 },
    ])
    expect(rows.map((row) => [row.rank, row.share])).toEqual([
      [1, 1],
      [2, 0.25],
    ])
    expect(rankRows([{ name: 'A', songs: 3 }], 'songs')[0].share).toBe(1)
    expect(rankRows(undefined)).toEqual([])
  })

  it('shares genres out of the plays that have one', () => {
    const genres = genreRows({
      genres: [
        { name: 'Electronic', plays: 6 },
        { name: 'Rock', plays: 2 },
      ],
      other_genres: { count: 3, plays: 2 },
      no_genre: { plays: 5 },
    })
    expect(genres.rows.map((row) => row.share)).toEqual([0.6, 0.2])
    expect(genres.other).toEqual({ count: 3, plays: 2, share: 0.2 })
    expect(genres.none).toBe(5)
    expect(genreRows({})).toEqual({
      rows: [],
      other: { count: 0, plays: 0, share: 0 },
      none: 0,
    })
  })

  it('splits listening time into hours and minutes', () => {
    expect(listeningTime(3725)).toEqual({ hours: 1, minutes: 2 })
    expect(listeningTime(-5)).toEqual({ hours: 0, minutes: 0 })
  })
})

describe('reporting a listen from the player', () => {
  afterEach(() => vi.clearAllMocks())

  async function play(track) {
    player.currentTrack.value = track
    await nextTick()
    for (let second = 1; second <= 120; second += 1) {
      player.currentTime.value = second
      await nextTick()
    }
  }

  it('counts a library song with Discover and a stream on its own, once', async () => {
    player.currentTrack = ref(null)
    player.currentTime = ref(0)
    player.duration = ref(0)
    const { useDiscover } = await import('../model/discover')
    useDiscover().startListenTracking()

    player.duration.value = 213
    await play(libraryTrack())
    expect(api.recordListen).toHaveBeenCalledTimes(1)
    expect(api.recordListen.mock.calls[0][0]).toMatchObject({
      artist: 'Air',
      file: 'Air/Moon Safari/Playground Love.mp3',
    })

    player.duration.value = 200
    await play(streamTrack({ duration: 200 }))
    expect(api.recordStreamListen).toHaveBeenCalledTimes(1)
    expect(api.recordStreamListen.mock.calls[0][0].title).toBe('Teardrop')
    expect(api.recordListen).toHaveBeenCalledTimes(1)

    // Not long enough yet: half of a 10-minute song is past 4 minutes.
    player.duration.value = 600
    await play(libraryTrack({ file: 'Long.mp3', duration: 600 }))
    expect(api.recordListen).toHaveBeenCalledTimes(1)
  })
})
