import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { gainFromSlider, volumePercent } from '../lib/volume'
import { createVolumeWheel } from '../lib/volumeWheel'

function setup({ percent = 50, muted = false } = {}) {
  const player = {
    volume: ref(gainFromSlider(percent / 100)),
    isMuted: ref(muted),
    setVolume: vi.fn((level) => {
      player.volume.value = level
      if (level > 0) player.isMuted.value = false
    }),
  }
  const onWheel = createVolumeWheel(player)
  return {
    player,
    percent: () => volumePercent(player.volume.value),
    wheel(init) {
      const event = {
        deltaMode: 0,
        deltaY: 0,
        ctrlKey: false,
        metaKey: false,
        preventDefault: vi.fn(),
        ...init,
      }
      onWheel(event)
      return event
    },
  }
}

// One notch as browsers report it: Chrome on Windows, Chrome on a Mac (a
// few pixels, the notch only in wheelDeltaY), Firefox (lines).
const NOTCH_UP = {
  'Chrome on Windows': { deltaY: -100, wheelDeltaY: 120 },
  'Chrome on Windows, zoomed page': { deltaY: -80, wheelDeltaY: 120 },
  'Chrome on a Mac': { deltaY: -4.000244140625, wheelDeltaY: 120 },
  'a Mac, turned fast': { deltaY: -400, wheelDeltaY: 2400 },
  Firefox: { deltaMode: 1, deltaY: -3 },
  'Firefox on a Mac': { deltaMode: 1, deltaY: -1 },
}

describe('the mouse wheel on the volume', () => {
  it.each(Object.entries(NOTCH_UP))('moves one step a notch: %s', (_, up) => {
    const { wheel, percent } = setup()
    wheel(up)
    expect(percent()).toBe(55)
    const down = { ...up, deltaY: -up.deltaY }
    if (up.wheelDeltaY) down.wheelDeltaY = -up.wheelDeltaY
    wheel(down)
    wheel(down)
    expect(percent()).toBe(45)
  })

  it('adds up the small steps of a touchpad', () => {
    const { wheel, percent, player } = setup()
    const nudge = { deltaY: -25, wheelDeltaY: 75 }
    wheel(nudge)
    wheel(nudge)
    wheel(nudge)
    expect(player.setVolume).not.toHaveBeenCalled()
    wheel(nudge)
    expect(percent()).toBe(55)
  })

  it('does not take a touchpad step of 40 pixels for a notch', () => {
    const { wheel, player } = setup()
    wheel({ deltaY: -40, wheelDeltaY: 120 })
    expect(player.setVolume).not.toHaveBeenCalled()
  })

  it('starts over when the direction changes', () => {
    const { wheel, percent, player } = setup()
    wheel({ deltaY: -75, wheelDeltaY: 225 })
    wheel({ deltaY: 75, wheelDeltaY: -225 })
    expect(player.setVolume).not.toHaveBeenCalled()
    wheel({ deltaY: 25, wheelDeltaY: -75 })
    expect(percent()).toBe(45)
  })

  it('stops at both ends', () => {
    const loud = setup({ percent: 98 })
    loud.wheel({ deltaMode: 1, deltaY: -3 })
    expect(loud.percent()).toBe(100)
    loud.wheel({ deltaMode: 1, deltaY: -3 })
    expect(loud.percent()).toBe(100)
    const quiet = setup({ percent: 3 })
    quiet.wheel({ deltaMode: 1, deltaY: 3 })
    expect(quiet.percent()).toBe(0)
  })

  it('goes up from silence when muted, and keeps the level going down', () => {
    const { wheel, percent, player } = setup({ percent: 60, muted: true })
    wheel({ deltaMode: 1, deltaY: 3 })
    expect(player.setVolume).not.toHaveBeenCalled()
    expect(player.isMuted.value).toBe(true)
    wheel({ deltaMode: 1, deltaY: -3 })
    expect(percent()).toBe(5)
    expect(player.isMuted.value).toBe(false)
  })

  it('keeps the page from scrolling, also between two steps', () => {
    const { wheel } = setup({ percent: 100 })
    const full = wheel({ deltaMode: 1, deltaY: -3 })
    expect(full.preventDefault).toHaveBeenCalledOnce()
    const nudge = wheel({ deltaY: 5, wheelDeltaY: -15 })
    expect(nudge.preventDefault).toHaveBeenCalledOnce()
  })

  it('leaves zooming and sideways scrolling to the browser', () => {
    const { wheel, player } = setup()
    for (const init of [
      { deltaY: -100, wheelDeltaY: 120, ctrlKey: true },
      { deltaY: -100, wheelDeltaY: 120, metaKey: true },
      { deltaX: 100, deltaY: 0, wheelDeltaY: 0 },
    ])
      expect(wheel(init).preventDefault).not.toHaveBeenCalled()
    expect(player.setVolume).not.toHaveBeenCalled()
  })
})
