import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'

const present = vi.hoisted(() => ({ value: null }))
const handoff = vi.hoisted(() => ({
  sessions: null,
  command: vi.fn(() => Promise.resolve(true)),
}))
const player = vi.hoisted(() => ({ setVolume: vi.fn(), volume: null }))

vi.mock('/src/model/sync', () => ({
  useSync: () => ({ present }),
}))
vi.mock('/src/model/handoff', () => ({ useHandoff: () => handoff }))
vi.mock('/src/model/player', () => ({ usePlayer: () => player }))

describe('the devices volume', () => {
  let volume

  beforeEach(async () => {
    vi.resetModules()
    vi.useFakeTimers()
    present.value = ref([]).value
    const presentRef = ref([
      { id: 'd:tab', player: 'tab', label: 'Kitchen', volume: 0.3 },
      { id: 'd:old', player: 'old', label: 'Old app' },
    ])
    Object.defineProperty(present, 'value', {
      configurable: true,
      get: () => presentRef.value,
      set: (v) => (presentRef.value = v),
    })
    handoff.sessions = ref([{ id: 'd:phone', client: 'Pixel', volume: 0.6 }])
    handoff.command.mockClear()
    handoff.command.mockImplementation(() => Promise.resolve(true))
    player.setVolume.mockClear()
    player.volume = ref(0.85)
    volume = (await import('../model/deviceVolume.js')).useDeviceVolume()
  })

  it('shows this tab, what a device reported and nothing for an old client', () => {
    expect(volume.levelOf('x', true)).toBe(0.85)
    expect(volume.levelOf('d:tab')).toBe(0.3)
    expect(volume.levelOf('d:phone')).toBe(0.6)
    expect(volume.levelOf('d:old')).toBeNull()
  })

  it("sets this tab's own player directly, without an order", () => {
    volume.setLevel('x', 'This device', true, 0.5)
    expect(player.setVolume).toHaveBeenCalledWith(0.5)
    expect(handoff.command).not.toHaveBeenCalled()
  })

  it('shows the picked level at once and sends a volume order', () => {
    volume.setLevel('d:phone', 'Pixel', false, 0.9)
    expect(volume.levelOf('d:phone')).toBe(0.9)
    expect(handoff.command).toHaveBeenCalledWith(
      { id: 'd:phone', client: 'Pixel' },
      'volume',
      { level: 0.9 }
    )
    expect(player.setVolume).not.toHaveBeenCalled()
  })

  it('limits the orders of a drag and sends the last one on release', () => {
    for (const level of [0.1, 0.2, 0.3, 0.4])
      volume.setLevel('d:tab', 'Kitchen', false, level)
    expect(handoff.command).toHaveBeenCalledTimes(1)
    volume.commit('d:tab')
    expect(handoff.command).toHaveBeenCalledTimes(2)
    expect(handoff.command).toHaveBeenLastCalledWith(
      { id: 'd:tab', client: 'Kitchen' },
      'volume',
      { level: 0.4 }
    )
  })

  it('goes back to the reported level once the device confirms or time passes', async () => {
    volume.setLevel('d:tab', 'Kitchen', false, 0.8)
    expect(volume.levelOf('d:tab')).toBe(0.8)
    // The device reports another level: the pick stands for a while.
    present.value = [{ id: 'd:tab', player: 'tab', volume: 0.3 }]
    await nextTick()
    expect(volume.levelOf('d:tab')).toBe(0.8)
    // It reports the asked level: its own value takes over.
    present.value = [{ id: 'd:tab', player: 'tab', volume: 0.8 }]
    await nextTick()
    expect(volume.levelOf('d:tab')).toBe(0.8)
    present.value = [{ id: 'd:tab', player: 'tab', volume: 0.5 }]
    await nextTick()
    expect(volume.levelOf('d:tab')).toBe(0.5)

    volume.setLevel('d:tab', 'Kitchen', false, 0.1)
    vi.advanceTimersByTime(3100)
    expect(volume.levelOf('d:tab')).toBe(0.5)
  })

  it('keeps a very low pick until the device reports that very level', async () => {
    volume.setLevel('d:tab', 'Kitchen', false, 0.0003)
    // 0.3 % of gain is a long way up the slider: not the same level.
    present.value = [{ id: 'd:tab', player: 'tab', volume: 0.03 }]
    await nextTick()
    expect(volume.levelOf('d:tab')).toBe(0.0003)
    present.value = [{ id: 'd:tab', player: 'tab', volume: 0.0003 }]
    await nextTick()
    expect(volume.levelOf('d:tab')).toBe(0.0003)
    present.value = [{ id: 'd:tab', player: 'tab', volume: 0.7 }]
    await nextTick()
    expect(volume.levelOf('d:tab')).toBe(0.7)
  })

  it('drops the picked level when the order fails', async () => {
    handoff.command.mockImplementation(() => Promise.resolve(false))
    volume.setLevel('d:phone', 'Pixel', false, 0.1)
    await Promise.resolve()
    await Promise.resolve()
    expect(volume.levelOf('d:phone')).toBe(0.6)
  })
})
