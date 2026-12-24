import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { TAB_ID_KEY, takeTabId } from '../lib/tabId'

function page() {
  const on = {}
  return {
    addEventListener: (name, fn) => (on[name] = fn),
    fire: (name, event = {}) => on[name]?.(event),
  }
}

describe('the id of a tab', () => {
  let kept
  beforeEach(() => {
    kept = new Map()
    vi.stubGlobal('sessionStorage', {
      getItem: (key) => kept.get(key) ?? null,
      setItem: (key, value) => kept.set(key, value),
      removeItem: (key) => kept.delete(key),
    })
  })
  afterEach(() => vi.unstubAllGlobals())

  it('stays the same after a reload', () => {
    const before = page()
    const id = takeTabId(before)
    before.fire('pagehide')
    expect(takeTabId(page())).toBe(id)
  })

  it('is not shared with a tab duplicated from a live one', () => {
    const id = takeTabId(page())
    expect(kept.has(TAB_ID_KEY)).toBe(false)
    expect(takeTabId(page())).not.toBe(id)
  })

  it('is taken back when the page returns from the back/forward cache', () => {
    const tab = page()
    takeTabId(tab)
    tab.fire('pagehide')
    tab.fire('pageshow', { persisted: true })
    expect(kept.has(TAB_ID_KEY)).toBe(false)
  })

  it('works without storage', () => {
    vi.stubGlobal('sessionStorage', undefined)
    expect(takeTabId(page())).toBeTruthy()
  })
})
