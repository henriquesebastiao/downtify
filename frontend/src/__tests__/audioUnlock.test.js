import { describe, expect, it, vi } from 'vitest'

import { SILENT_WAV, onFirstGesture, unlockAudio } from '../lib/audioUnlock.js'

function fakeAudio({ src = '', paused = true } = {}) {
  const el = {
    paused,
    volume: 0.7,
    muted: false,
    src,
    attrs: src ? { src } : {},
    getAttribute: (k) => el.attrs[k] ?? null,
    removeAttribute: vi.fn((k) => delete el.attrs[k]),
    pause: vi.fn(() => {
      el.paused = true
    }),
    load: vi.fn(),
    play: vi.fn(() => Promise.resolve()),
  }
  Object.defineProperty(el, 'src', {
    get: () => el.attrs.src ?? '',
    set: (v) => {
      el.attrs.src = v
    },
  })
  return el
}

describe('unlockAudio', () => {
  it('plays a silent sound on an empty element, then restores it', async () => {
    const el = fakeAudio()
    const begin = vi.fn()
    const end = vi.fn()
    let played
    el.play = vi.fn(() => {
      played = { src: el.attrs.src, muted: el.muted }
      return Promise.resolve()
    })
    expect(unlockAudio(el, { begin, end })).toBe(true)
    expect(played).toEqual({ src: SILENT_WAV, muted: true })
    await Promise.resolve()
    await Promise.resolve()
    expect(el.pause).toHaveBeenCalled()
    expect(el.attrs.src).toBeUndefined()
    expect(el.muted).toBe(false)
    expect(el.volume).toBe(0.7)
    expect(begin).toHaveBeenCalledTimes(1)
    expect(end).toHaveBeenCalledTimes(1)
  })

  it('does not unload a song started by the same gesture', async () => {
    const el = fakeAudio()
    unlockAudio(el)
    el.src = '/downloads/first.mp3'
    el.paused = false
    await Promise.resolve()
    expect(el.src).toBe('/downloads/first.mp3')
    expect(el.paused).toBe(false)
    expect(el.muted).toBe(false)
    expect(el.load).not.toHaveBeenCalled()
  })

  it('restores the element even when the browser refuses', async () => {
    const el = fakeAudio()
    el.play = vi.fn(() => Promise.reject(new Error('NotAllowed')))
    unlockAudio(el)
    await Promise.resolve()
    await Promise.resolve()
    expect(el.attrs.src).toBeUndefined()
    expect(el.muted).toBe(false)
  })

  it('leaves an element that holds a song, or plays, exactly as it is', () => {
    for (const el of [
      fakeAudio({ src: '/stream/a.mp3' }),
      fakeAudio({ src: '/stream/a.mp3', paused: false }),
    ]) {
      expect(unlockAudio(el)).toBe(false)
      expect(el.play).not.toHaveBeenCalled()
      expect(el.attrs.src).toBe('/stream/a.mp3')
    }
  })
})

describe('onFirstGesture', () => {
  function fakeTarget() {
    const handlers = {}
    return {
      handlers,
      addEventListener: vi.fn((n, fn, o) => {
        handlers[n] = { fn, o }
      }),
      removeEventListener: vi.fn((n) => {
        delete handlers[n]
      }),
    }
  }

  it('runs once on the first touch and removes its listeners', () => {
    const target = fakeTarget()
    const unlock = vi.fn()
    onFirstGesture(unlock, target)
    expect(Object.keys(target.handlers).sort()).toEqual([
      'keydown',
      'pointerdown',
      'touchend',
    ])
    expect(target.handlers.pointerdown.o.passive).toBe(true)
    target.handlers.keydown.fn()
    expect(unlock).toHaveBeenCalledTimes(1)
    expect(Object.keys(target.handlers)).toEqual([])
  })

  it('can be cancelled, and survives an unlock that throws', () => {
    const target = fakeTarget()
    const off = onFirstGesture(() => {
      throw new Error('x')
    }, target)
    target.handlers.touchend.fn()
    expect(Object.keys(target.handlers)).toEqual([])
    off()
  })
})
