import { afterEach, describe, expect, it } from 'vitest'
import { AVAILABLE_LOCALES, setLocale, t } from '../i18n'
import {
  hasStory,
  listeningPersonality,
  storyStats,
  storyWords,
} from '../lib/yearStory'
import upstream from '../vendor/rewind/UPSTREAM.json'

const months = Array.from({ length: 12 }, (_, index) => ({
  month: index + 1,
  plays: index === 2 ? 60 : 10,
  seconds: 2000,
}))

function yearReport(changes = {}) {
  const hours = Array(24).fill(0)
  hours[18] = 170
  return {
    year: 2026,
    since: null,
    totals: { plays: 170, seconds: 90000, songs: 100, artists: 30 },
    top_artists: [{ name: 'Mica Ferreira', plays: 17, seconds: 7200 }],
    top_albums: [
      { name: 'Harbour', artist: 'Mica Ferreira', plays: 9, cover_file: 'a' },
    ],
    top_songs: [
      {
        title: 'Low Tide',
        artist: 'Mica Ferreira',
        album: 'Harbour',
        plays: 5,
      },
    ],
    months,
    hours,
    weekdays: [0, 100, 0, 0, 0, 70, 0],
    active_days: 90,
    streak: { days: 4 },
    busiest_day: { date: '2026-03-14', plays: 12 },
    on_repeat: { title: 'Low Tide', artist: 'Mica Ferreira', plays: 6 },
    ...changes,
  }
}

const pictures = { artist: () => ['photo', 'cover'], cover: () => [] }

describe('the story of a year', () => {
  afterEach(() => setLocale('en'))

  it('needs a few plays', () => {
    expect(hasStory(null)).toBe(false)
    expect(hasStory(yearReport({ totals: { plays: 9 } }))).toBe(false)
    expect(hasStory(yearReport({ totals: { plays: 10 } }))).toBe(true)
  })

  it('hands Rewind the numbers of the year report', () => {
    const stats = storyStats(yearReport(), t, 'en', pictures)
    expect(stats).toMatchObject({
      year: 2026,
      totalPlays: 170,
      totalMinutes: 1500,
      peakMonth: 2,
      peakHour: 18,
      streak: 4,
      biggestDay: ['2026-03-14', 12],
      onRepeat: { name: 'Low Tide', artist: 'Mica Ferreira', plays: 6 },
    })
    expect(stats.byMonth).toHaveLength(12)
    expect(stats.topArtists[0]).toMatchObject({
      ms: 7200000,
      share: 0.1,
      imageSrc: ['photo', 'cover'],
    })
    expect(stats.topTracks[0].name).toBe('Low Tide')
  })

  it('says it in words', () => {
    const words = storyWords(yearReport(), t, 'en')
    expect(words.nonStop(1500)).toBe("That's 1 day of music, non-stop.")
    expect(words.nonStop(2200)).toBe("That's 1.5 days of music, non-stop.")
    expect(words.nonStop(120)).toBe("That's 2 hours of music, non-stop.")
    expect(words.plays(1)).toBe('1 play')
    expect(words.weekday(0)).toBe('Sunday')
    expect(words.weekday(6)).toBe('Saturday')
    expect(words.month(2)).toBe('March')
    expect(words.hour(18)).toMatch(/^6\sPM$/)
    expect(words.thatWas).toBe('That was your 2026')
  })

  it('has every text in every language', async () => {
    for (const { code } of AVAILABLE_LOCALES) {
      await setLocale(code)
      const { words, personality } = storyStats(yearReport(), t, code, pictures)
      const said = Object.values(words).map((word) =>
        typeof word === 'function' ? '' : word
      )
      const texts = [...said, personality.name, personality.text].join('\n')
      expect(texts, code).not.toMatch(/yearStory\.|yearRecap\.|\{\w+\}/)
    }
  })
})

describe('the listening personality', () => {
  const kind = (changes) => listeningPersonality(yearReport(changes)).kind
  const at = (hour) => {
    const hours = Array(24).fill(0)
    hours[hour] = 170
    return hours
  }
  const few = { plays: 170, songs: 170, artists: 10 }

  it('follows the strongest signal', () => {
    expect(
      kind({ totals: few, top_artists: [{ name: 'A', plays: 160 }] })
    ).toBe('devotee')
    expect(kind({ totals: { ...few, artists: 150 } })).toBe('explorer')
    expect(kind({ totals: few, hours: at(23) })).toBe('nightOwl')
    expect(kind({ totals: few, hours: at(7) })).toBe('earlyBird')
    expect(kind({ totals: { ...few, songs: 10 } })).toBe('repeater')
    expect(kind({ totals: few, active_days: 300 })).toBe('ritual')
  })

  it('has an answer for an empty year', () => {
    expect(
      listeningPersonality({ totals: {}, top_artists: [] }).kind
    ).toBeTruthy()
  })
})

describe("Rewind's files", () => {
  const files = import.meta.glob('../vendor/rewind/*', {
    eager: true,
    query: '?raw',
    import: 'default',
  })

  it('are all listed with the commit they came from', () => {
    expect(upstream.commit).toMatch(/^[0-9a-f]{40}$/)
    for (const name of Object.values(upstream.files)) {
      // Vitest empties style sheets: there, being listed is enough.
      expect(files, name).toHaveProperty([`../vendor/rewind/${name}`])
    }
  })

  it('say every text through the translations', () => {
    const slides = files['../vendor/rewind/slides.js']
    // Rewind's name on the first slide is the only fixed word.
    const texts = [...slides.matchAll(/\}, '([^']+)'/g)].map((m) => m[1])
    expect(texts.filter((text) => /[a-z]{3}/i.test(text))).toEqual([])
    const words = storyWords(yearReport(), t, 'en')
    for (const [, name] of slides.matchAll(/\bwords\.(\w+)/g)) {
      expect(words[name], name).toBeDefined()
    }
  })
})
