import { describe, expect, it } from 'vitest'
import {
  SIDEBAR_DEFAULT,
  SIDEBAR_MAX,
  SIDEBAR_MIN,
  clampSidebarWidth,
  sidebarMax,
} from '../components/shell/sidebarWidth'

describe('sidebar width', () => {
  it('lets a wide window have the full range', () => {
    expect(sidebarMax(1920)).toBe(SIDEBAR_MAX)
    expect(clampSidebarWidth(300, 1920)).toBe(300)
    expect(clampSidebarWidth(1000, 1920)).toBe(SIDEBAR_MAX)
    expect(clampSidebarWidth(50, 1920)).toBe(SIDEBAR_MIN)
  })

  it('never takes more than 40% of a small window', () => {
    expect(sidebarMax(800)).toBe(320)
    expect(clampSidebarWidth(400, 800)).toBe(320)
    // ...but never less than the minimum either.
    expect(sidebarMax(300)).toBe(SIDEBAR_MIN)
  })

  it('rounds to whole pixels', () => {
    expect(clampSidebarWidth(250.6, 1920)).toBe(251)
  })

  it('falls back to the default for a damaged saved value', () => {
    expect(clampSidebarWidth('abc', 1920)).toBe(SIDEBAR_DEFAULT)
    expect(clampSidebarWidth(null, 1920)).toBe(SIDEBAR_DEFAULT)
    expect(clampSidebarWidth(Number.NaN, 1920)).toBe(SIDEBAR_DEFAULT)
  })

  it('without a known window size, uses the plain limits', () => {
    expect(sidebarMax(undefined)).toBe(SIDEBAR_MAX)
    expect(sidebarMax(0)).toBe(SIDEBAR_MAX)
  })
})
