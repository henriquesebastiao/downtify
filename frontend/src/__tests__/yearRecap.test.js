import { describe, expect, it } from 'vitest'
import {
  biggestMonth,
  dayLabel,
  hasPlays,
  minutesOf,
  monthBars,
  monthLabel,
  pickerYears,
  recapCardYears,
  routeYear,
  topGenres,
} from '../lib/yearRecap'

const january = new Date(2027, 0, 12)
const december = new Date(2026, 11, 4)

describe('which year cards Stats shows', () => {
  it('shows the current year once it has plays', () => {
    expect(recapCardYears([2025, 2026], december)).toEqual([2026])
    expect(recapCardYears([2026], december)).toEqual([2026])
  })

  it('adds the year just ended in January, first', () => {
    expect(recapCardYears([2026, 2027], january)).toEqual([2026, 2027])
    expect(recapCardYears([2026], january)).toEqual([2026])
  })

  it('falls back to last year while this one has no plays', () => {
    expect(recapCardYears([2024, 2025], december)).toEqual([2025])
  })

  it('shows none without recent plays', () => {
    expect(recapCardYears([2023], december)).toEqual([])
    expect(recapCardYears([], january)).toEqual([])
    expect(recapCardYears(undefined, january)).toEqual([])
  })
})

describe('the year a route asks for', () => {
  it('takes four-digit years from 2000 to next year', () => {
    expect(routeYear('2026', december)).toBe(2026)
    expect(routeYear(2027, december)).toBe(2027)
    expect(routeYear('2000', december)).toBe(2000)
  })

  it('refuses anything else', () => {
    for (const value of ['1999', '2028', 'abc', '', undefined, '2026.5']) {
      expect(routeYear(value, december)).toBeNull()
    }
  })

  it('lists the years with plays and the one shown, newest first', () => {
    expect(pickerYears([2024, 2026], 2025)).toEqual([2026, 2025, 2024])
    expect(pickerYears([2026], 2026)).toEqual([2026])
    expect(pickerYears(undefined)).toEqual([])
  })
})

describe('what the recap page shows', () => {
  const months = Array.from({ length: 12 }, (_, index) => ({
    month: index + 1,
    plays: 0,
    seconds: 0,
  }))

  it('finds the biggest month by plays, then time, then the earliest', () => {
    const year = months.map((month) => ({ ...month }))
    year[2] = { month: 3, plays: 9, seconds: 100 }
    year[6] = { month: 7, plays: 9, seconds: 900 }
    year[9] = { month: 10, plays: 9, seconds: 900 }

    expect(biggestMonth(year)).toEqual({ month: 7, plays: 9, seconds: 900 })
    expect(biggestMonth(months)).toBeNull()
    expect(biggestMonth(undefined)).toBeNull()
  })

  it('draws a bar per month and marks the biggest', () => {
    const year = months.map((month) => ({ ...month }))
    year[0] = { month: 1, plays: 2, seconds: 60 }
    year[4] = { month: 5, plays: 8, seconds: 60 }

    const bars = monthBars(year)

    expect(bars).toHaveLength(12)
    expect(bars[4]).toMatchObject({ month: 5, value: 8, height: 1, top: true })
    expect(bars[0]).toMatchObject({ value: 2, height: 0.25, top: false })
    expect(bars.filter((bar) => bar.top)).toHaveLength(1)
    expect(monthBars(months).some((bar) => bar.top)).toBe(false)
  })

  it('counts whole minutes', () => {
    expect(minutesOf(3599)).toBe(59)
    expect(minutesOf(3600)).toBe(60)
    expect(minutesOf(-5)).toBe(0)
    expect(minutesOf(undefined)).toBe(0)
  })

  it('labels days and months in the page language', () => {
    expect(dayLabel('2026-03-14', 'en')).toBe('March 14, 2026')
    expect(dayLabel('2026-03-14', 'it')).toBe('14 marzo 2026')
    expect(
      dayLabel('2026-03-14', 'en', { day: 'numeric', month: 'short' })
    ).toBe('Mar 14')
    expect(dayLabel('not a day')).toBe('not a day')
    expect(monthLabel(1, 'en')).toBe('January')
    expect(monthLabel(12, 'de', 'short')).toMatch(/^Dez/)
    expect(monthLabel(3, 'en', 'narrow')).toBe('M')
  })

  it('lists the top genres with their share of the plays with a genre', () => {
    const report = {
      genres: [
        { name: 'Trip Hop', plays: 6 },
        { name: 'House', plays: 2 },
        { name: 'Jazz', plays: 1 },
      ],
      other_genres: { count: 2, plays: 1 },
    }

    const rows = topGenres(report, 2)

    expect(rows.map((row) => row.name)).toEqual(['Trip Hop', 'House'])
    expect(rows[0].share).toBeCloseTo(0.6)
    expect(topGenres({})).toEqual([])
  })

  it('tells a year with plays from an empty one', () => {
    expect(hasPlays({ totals: { plays: 3 } })).toBe(true)
    expect(hasPlays({ totals: { plays: 0 } })).toBe(false)
    expect(hasPlays(null)).toBe(false)
  })
})
