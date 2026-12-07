import { describe, expect, it, vi } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

import {
  VOLUME_SEND_MS,
  clampLevel,
  createVolumeSender,
  gainFromSlider,
  levelFromPercent,
  settled,
  sliderFromGain,
  stepLevel,
  volumeIcon,
  volumePercent,
} from '../lib/volume'

vi.mock('/src/i18n', () => ({
  useI18n: () => ({
    t: (key, params) => (params ? `${key} ${JSON.stringify(params)}` : key),
  }),
}))

import DeviceVolume from '../components/shell/DeviceVolume.vue'

describe('volume levels', () => {
  it('clamps to 0..1 and refuses what is not a number', () => {
    expect(clampLevel(0.4)).toBe(0.4)
    expect(clampLevel(-1)).toBe(0)
    expect(clampLevel(7)).toBe(1)
    expect(clampLevel('0.5')).toBe(0.5)
    for (const bad of [null, undefined, '', 'loud', NaN, true])
      expect(clampLevel(bad)).toBeNull()
  })

  it('converts between a level and a slider percent', () => {
    expect(volumePercent(0.177)).toBe(50)
    expect(volumePercent(1)).toBe(100)
    expect(volumePercent(null)).toBe(0)
    expect(levelFromPercent('50')).toBeCloseTo(0.1768, 4)
    expect(levelFromPercent(1)).toBe(0.00001)
    expect(levelFromPercent(150)).toBe(1)
    expect(levelFromPercent('x')).toBeNull()
  })

  it('takes a reported level as the asked one to the percent', () => {
    expect(settled(0.4, 0.4)).toBe(true)
    expect(settled(0.4, 0.41)).toBe(true)
    expect(settled(0.4, 0.8)).toBe(false)
    expect(settled(0.4, null)).toBe(false)
  })

  it('compares low levels on the slider, not on the gain', () => {
    // 0.0003 and 0.03 are 0.01 apart in gain but 10 % of slider apart.
    expect(settled(0.0003, 0.03)).toBe(false)
    expect(settled(0.0003, 0.0003)).toBe(true)
    // A device rounding to 4 decimals is still the same level.
    expect(settled(0.0003, 0.0003 + 0.00004)).toBe(true)
    expect(settled(0, 0.00001)).toBe(true)
  })
})

describe('the perceptual volume scale', () => {
  it('keeps the ends and refuses what is not a number', () => {
    expect(gainFromSlider(0)).toBe(0)
    expect(gainFromSlider(1)).toBe(1)
    expect(sliderFromGain(0)).toBe(0)
    expect(sliderFromGain(1)).toBe(1)
    expect(gainFromSlider(2)).toBe(1)
    expect(gainFromSlider('x')).toBeNull()
    expect(sliderFromGain(null)).toBeNull()
  })

  it('is increasing and gives the bottom of the bar room', () => {
    let last = -1
    for (let p = 0; p <= 100; p += 1) {
      const gain = gainFromSlider(p / 100)
      expect(gain).toBeGreaterThan(last)
      last = gain
    }
    // The first notch is very low, 10 % and 50 % are far below linear.
    expect(gainFromSlider(0.01)).toBeLessThan(0.0001)
    expect(gainFromSlider(0.01)).toBeGreaterThan(0)
    expect(gainFromSlider(0.1)).toBeCloseTo(0.00316, 4)
    expect(gainFromSlider(0.5)).toBeCloseTo(0.1768, 3)
  })

  it('comes back to the same percent for every notch', () => {
    for (let p = 0; p <= 100; p += 1) {
      expect(volumePercent(levelFromPercent(p))).toBe(p)
      expect(sliderFromGain(gainFromSlider(p / 100))).toBeCloseTo(p / 100, 10)
    }
  })

  it('reads the level already saved (a gain) as a position', () => {
    // The default 0.85 saved before the scale stays 0.85 of gain.
    expect(volumePercent(0.85)).toBe(94)
    expect(volumePercent(0.05)).toBe(30)
  })

  it('steps by percent of slider and stays within 0..1', () => {
    expect(volumePercent(stepLevel(0.1768, 5))).toBe(55)
    expect(volumePercent(stepLevel(0.1768, -5))).toBe(45)
    expect(stepLevel(0, -5)).toBe(0)
    expect(stepLevel(1, 5)).toBe(1)
    expect(volumePercent(stepLevel(0, 5))).toBe(5)
  })

  it('picks the speaker icon from the slider position', () => {
    expect(volumeIcon(0)).toBe('volume-mute')
    expect(volumeIcon(0.5, true)).toBe('volume-mute')
    // Gain 0.1 is far below half of the gain scale, but 40 % of the slider.
    expect(volumeIcon(0.1)).toBe('volume-low')
    // Gain 0.2 is 52 % of the slider: loud, though under 0.5 of gain.
    expect(volumeIcon(0.2)).toBe('volume')
    expect(volumeIcon(1)).toBe('volume')
  })
})

describe('createVolumeSender', () => {
  function setup() {
    vi.useFakeTimers()
    const send = vi.fn()
    return { send, sender: createVolumeSender(send) }
  }

  it('sends the first level at once, then only the latest every 150 ms', () => {
    const { send, sender } = setup()
    sender.push('a', 0.1)
    expect(send).toHaveBeenCalledWith('a', 0.1)
    sender.push('a', 0.2)
    sender.push('a', 0.3)
    sender.push('a', 0.4)
    expect(send).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(VOLUME_SEND_MS)
    expect(send).toHaveBeenCalledTimes(2)
    expect(send).toHaveBeenLastCalledWith('a', 0.4)
    // Nothing more to say: it goes quiet, and the next move sends at once.
    vi.advanceTimersByTime(VOLUME_SEND_MS * 3)
    expect(send).toHaveBeenCalledTimes(2)
    sender.push('a', 0.5)
    expect(send).toHaveBeenLastCalledWith('a', 0.5)
    vi.useRealTimers()
  })

  it('sends the waiting level when the slider is released', () => {
    const { send, sender } = setup()
    sender.push('a', 0.1)
    sender.push('a', 0.9)
    sender.flush('a')
    expect(send).toHaveBeenLastCalledWith('a', 0.9)
    expect(send).toHaveBeenCalledTimes(2)
    vi.advanceTimersByTime(VOLUME_SEND_MS * 3)
    expect(send).toHaveBeenCalledTimes(2)
    // Nothing waiting: a flush says nothing more.
    sender.push('b', 0.2)
    sender.flush('b')
    expect(send).toHaveBeenCalledTimes(3)
    vi.useRealTimers()
  })

  it('keeps each device apart', () => {
    const { send, sender } = setup()
    sender.push('a', 0.1)
    sender.push('b', 0.2)
    expect(send).toHaveBeenCalledTimes(2)
    vi.useRealTimers()
  })
})

describe('DeviceVolume', () => {
  it('names the device and says the level in percent', async () => {
    const html = await renderToString(
      createSSRApp(DeviceVolume, { name: 'Pixel 8', level: 0.1768 })
    )
    expect(html).toContain('type="range"')
    // A gain of 0.1768 is the middle of the slider.
    expect(html).toContain('value="50"')
    expect(html).toContain('max="100"')
    expect(html).toContain('Pixel 8')
    expect(html).toContain('sync.volumeOf')
    expect(html).toContain('sync.volumeValue')
    expect(html).toContain('{&quot;percent&quot;:50}')
  })
})
