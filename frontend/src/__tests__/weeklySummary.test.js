import { describe, expect, it } from 'vitest'
import { summaryListeners, weekdayOptions } from '../lib/notifications'

describe('weekly summary', () => {
  const settings = (over = {}) => ({
    enabled: true,
    channels: {
      discord: { enabled: true, events: ['weekly_summary', 'memory'] },
      ntfy: { enabled: true, events: ['memory'] },
      gotify: { enabled: false, events: ['weekly_summary'] },
    },
    ...over,
  })

  it('goes to the channels that are on and have it ticked', () => {
    expect(summaryListeners(settings())).toEqual(['discord'])
    expect(summaryListeners(settings({ enabled: false }))).toEqual([])
    expect(summaryListeners(undefined)).toEqual([])
  })

  it('counts the days from Monday, as the server does', () => {
    const days = weekdayOptions('en')
    expect(days).toHaveLength(7)
    expect(days[0]).toEqual({ value: 0, label: 'Monday' })
    expect(days[6]).toEqual({ value: 6, label: 'Sunday' })
    expect(weekdayOptions('de')[0].label).toBe('Montag')
  })
})
