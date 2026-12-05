import { describe, expect, it, vi } from 'vitest'

// The model only needs the server client at call time.
vi.mock('/src/model/api', () => ({ default: {} }))
vi.mock('/src/model/auth', () => ({
  useAuth: () => ({ isAdmin: { value: true } }),
}))
import {
  badgeCount,
  isWaiting,
  memoryPercent,
  timeLeft,
  useMaintenance,
} from '/src/model/maintenance'

describe('maintenance model', () => {
  it('formats time left', () => {
    expect(timeLeft(6000)).toBe('about 1 h 40 min')
    expect(timeLeft(30)).toBe('under a minute')
    expect(timeLeft(1500)).toBe('about 25 min')
  })

  it('memory bar percentage', () => {
    expect(memoryPercent({ used: 2.1e9, budget: 4e9 })).toBe(53)
    expect(memoryPercent({ used: 2.1e9, budget: null })).toBeNull()
  })

  it('badge counts heavy running plus waiting', () => {
    const data = {
      running: [{ heavy: true }, { heavy: false }],
      waiting: [{}, {}],
    }
    expect(badgeCount(data)).toBe(3)
    const { view, badge } = useMaintenance()
    view.value = data
    expect(badge.value).toBe(3)
    view.value = null
    expect(badge.value).toBe(0)
  })

  it('recognises a waiting answer', () => {
    expect(isWaiting({ status: 202, data: { waiting: true } })).toBe(true)
    expect(isWaiting({ status: 200, data: { waiting: true } })).toBe(false)
    expect(isWaiting({ status: 202, data: {} })).toBe(false)
  })
})
