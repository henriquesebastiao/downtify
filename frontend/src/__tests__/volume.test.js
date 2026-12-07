import { describe, expect, it, vi } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

import {
  VOLUME_SEND_MS,
  clampLevel,
  createVolumeSender,
  levelFromPercent,
  settled,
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
    expect(volumePercent(0.856)).toBe(86)
    expect(volumePercent(null)).toBe(0)
    expect(levelFromPercent('40')).toBe(0.4)
    expect(levelFromPercent(150)).toBe(1)
    expect(levelFromPercent('x')).toBeNull()
  })

  it('takes a reported level as the asked one to the percent', () => {
    expect(settled(0.4, 0.4)).toBe(true)
    expect(settled(0.4, 0.41)).toBe(true)
    expect(settled(0.4, 0.8)).toBe(false)
    expect(settled(0.4, null)).toBe(false)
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
      createSSRApp(DeviceVolume, { name: 'Pixel 8', level: 0.426 })
    )
    expect(html).toContain('type="range"')
    expect(html).toContain('value="43"')
    expect(html).toContain('max="100"')
    expect(html).toContain('Pixel 8')
    expect(html).toContain('sync.volumeOf')
    expect(html).toContain('sync.volumeValue')
    expect(html).toContain('43')
  })
})
