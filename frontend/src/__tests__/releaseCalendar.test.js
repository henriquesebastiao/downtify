import { describe, expect, it } from 'vitest'
import {
  dayTitle,
  daysOf,
  firstWeekday,
  monthCells,
  monthRange,
  monthTitle,
  nextMonthWith,
  shiftMonth,
  shownReleases,
  sometimeIn,
  sometimeInYear,
  weekdayNames,
} from '../lib/releaseCalendar.js'

const release = (name, release_date, extra = {}) => ({
  name,
  release_date,
  wanted: true,
  have: 0,
  ...extra,
})

describe('the release calendar', () => {
  it('moves between months and years', () => {
    expect(shiftMonth('2026-12', 1)).toBe('2027-01')
    expect(shiftMonth('2027-01', -1)).toBe('2026-12')
    expect(monthRange('2028-02')).toEqual({
      start: '2028-02-01',
      end: '2028-02-29',
    })
  })

  it('starts the grid on the week’s first day', () => {
    // 1 December 2026 is a Tuesday.
    const monday = monthCells('2026-12', 1)
    expect(monday.indexOf('2026-12-01')).toBe(1)
    expect(monday).toHaveLength(32)
    expect(monthCells('2026-12', 7).indexOf('2026-12-01')).toBe(2)
    // 1 November 2026 is a Sunday.
    expect(monthCells('2026-11', 7)[0]).toBe('2026-11-01')
    expect(monthCells('2026-11', 1).indexOf('2026-11-01')).toBe(6)
  })

  it('names months, days and weekdays', () => {
    expect(monthTitle('2026-12', 'en')).toBe('December 2026')
    expect(dayTitle('2026-12-04', 'en-GB')).toMatch(/Friday.*4 December/)
    expect(weekdayNames('en', 1)[0]).toBe('Mon')
    expect(weekdayNames('en', 7)[0]).toBe('Sun')
    expect(firstWeekday('not a locale')).toBe(1)
  })

  it('shows what is downloaded or owned, or everything', () => {
    const list = [
      release('wanted', '2026-12-04'),
      release('live', '2026-12-04', { wanted: false }),
      release('owned', '2026-12-04', { wanted: false, have: 3 }),
      // Switched off by hand: still there, to switch on again.
      release('off', '2026-12-04', { wanted: false, state: 'off' }),
    ]
    expect(shownReleases(list).map((r) => r.name)).toEqual([
      'wanted',
      'owned',
      'off',
    ])
    expect(shownReleases(list, true)).toHaveLength(4)
  })

  it('puts releases on their day, month or year', () => {
    const list = [
      release('b', '2026-12-18'),
      release('a', '2026-12-04'),
      release('a2', '2026-12-04'),
      release('someday', '2026-12'),
      release('later', '2027-03-05'),
      release('someyear', '2027'),
    ]
    expect(
      daysOf(list, '2026-12').map(({ day, releases }) => [
        day,
        releases.map((r) => r.name),
      ])
    ).toEqual([
      ['2026-12-04', ['a', 'a2']],
      ['2026-12-18', ['b']],
    ])
    expect(sometimeIn(list, '2026-12').map((r) => r.name)).toEqual(['someday'])
    expect(sometimeInYear(list, '2027-01').map((r) => r.name)).toEqual([
      'someyear',
    ])
    expect(sometimeInYear(list, '2026-12')).toEqual([])
    expect(nextMonthWith(list, '2026-12')).toBe('2027-03')
    expect(nextMonthWith(list, '2027-03')).toBe('')
  })
})
