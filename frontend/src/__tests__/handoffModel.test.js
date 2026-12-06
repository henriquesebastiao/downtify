import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

const api = vi.hoisted(() => ({
  clientId: 'tab-1',
  listeners: [],
  getPlaybackSessions: vi.fn(),
  transferPlayback: vi.fn(() => Promise.resolve({ data: { ok: true } })),
  onMessage(fn) {
    api.listeners.push(fn)
    return () => {}
  },
}))
const player = vi.hoisted(() => ({
  resumeQueue: vi.fn(),
  pause: vi.fn(),
}))
const toast = vi.hoisted(() => vi.fn())

vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/player', () => ({ usePlayer: () => player }))
vi.mock('/src/model/ui', () => ({ useUi: () => ({ toast }) }))
vi.mock('/src/i18n', () => ({
  t: (key, params) => (params ? `${key} ${JSON.stringify(params)}` : key),
}))

const phone = {
  id: 'dev:app',
  player: 'app',
  client: 'Pixel 8',
  paused: false,
  position: 42,
  track: { file: 'b.mp3', title: 'B', artist: 'Artist' },
  queue: {
    items: [
      { file: 'a.mp3', title: 'A' },
      { file: 'b.mp3', title: 'B' },
    ],
    index: 1,
  },
}

describe('Continue here', () => {
  let handoff

  beforeEach(async () => {
    vi.resetModules()
    api.listeners.length = 0
    api.getPlaybackSessions.mockReset()
    api.getPlaybackSessions.mockResolvedValue({
      data: [{ ...phone, id: ':tab-1', current: true }, phone],
    })
    api.transferPlayback.mockClear()
    player.resumeQueue.mockReset()
    player.pause.mockReset()
    player.isPlaying = ref(true)
    player.currentTrack = ref(null)
    toast.mockReset()
    const mod = await import('../model/handoff.js')
    handoff = mod.useHandoff()
  })

  it("lists the account's other players", async () => {
    await handoff.refresh()
    expect(handoff.sessions.value.map((s) => s.id)).toEqual(['dev:app'])
  })

  it('loads their queue at their position and tells them to pause', async () => {
    await handoff.refresh()
    expect(handoff.continueFrom(phone)).toBe(true)
    const [rows, options] = player.resumeQueue.mock.calls[0]
    expect(rows.map((row) => row.file)).toEqual(['a.mp3', 'b.mp3'])
    expect(rows[0].url).toBeTruthy()
    expect(options).toEqual({ index: 1, at: 42 })
    expect(api.transferPlayback).toHaveBeenCalledWith('dev:app')
    expect(handoff.sessions.value).toEqual([])
  })

  it('says so when there is nothing it can play', () => {
    const appOnly = { ...phone, track: { track_id: 'x' }, queue: null }
    expect(handoff.continueFrom(appOnly)).toBe(false)
    expect(player.resumeQueue).not.toHaveBeenCalled()
    expect(toast).toHaveBeenCalledWith('handoff.failed', { kind: 'error' })
  })

  it('pauses here when another device takes over this tab', () => {
    handoff.start()
    for (const fn of api.listeners)
      fn({ type: 'playback_transferred', player: 'tab-1', to: 'Pixel 8' })
    expect(player.pause).toHaveBeenCalled()
    expect(toast).toHaveBeenCalledWith('handoff.moved {"device":"Pixel 8"}')
  })

  it("leaves this tab alone when another player's song moves", async () => {
    handoff.start()
    await vi.waitFor(() => expect(api.getPlaybackSessions).toHaveBeenCalled())
    const calls = api.getPlaybackSessions.mock.calls.length
    for (const fn of api.listeners)
      fn({ type: 'playback_transferred', player: 'other', to: 'Pixel 8' })
    expect(player.pause).not.toHaveBeenCalled()
    expect(api.getPlaybackSessions.mock.calls.length).toBe(calls + 1)
  })
})
