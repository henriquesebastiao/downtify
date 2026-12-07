import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import { deviceKind } from '../lib/sync.js'

const api = vi.hoisted(() => ({
  clientId: 'me',
  listeners: [],
  openListeners: [],
  sent: [],
  getPlaybackSync: vi.fn(),
  getPlaybackSessions: vi.fn(),
  startPlaybackSync: vi.fn(),
  leavePlaybackSync: vi.fn(() => Promise.resolve({ data: {} })),
  stopPlaybackSync: vi.fn(() => Promise.resolve({ data: {} })),
  leadPlaybackSync: vi.fn(() => Promise.resolve({ data: {} })),
  playbackCommand: vi.fn(() => Promise.resolve({ data: {} })),
  outputPlaybackSync: vi.fn(() => Promise.resolve({ data: null })),
  send: vi.fn((m) => {
    api.sent.push(m)
    return true
  }),
  onMessage(fn) {
    api.listeners.push(fn)
    return () => {}
  },
  onOpen(fn) {
    api.openListeners.push(fn)
    return () => {}
  },
}))
const audio = vi.hoisted(() => ({
  currentTime: 0,
  paused: false,
  addEventListener: vi.fn(),
  removeEventListener: vi.fn(),
}))
const player = vi.hoisted(() => ({
  resumeQueue: vi.fn(),
  pause: vi.fn(),
  play: vi.fn(),
  next: vi.fn(),
  prev: vi.fn(),
  getAudio: () => audio,
  setRateOverride: vi.fn(),
  setFollowing: vi.fn(),
  setFollowerDelegate: vi.fn(),
  setRemoteView: vi.fn(),
  setPlayingView: vi.fn(),
  releaseAudio: vi.fn(),
}))
const toast = vi.hoisted(() => vi.fn(() => 7))
const dismiss = vi.hoisted(() => vi.fn())
const eq = vi.hoisted(() => ({ latency: null, stamp: null, graphState: null }))
const reportNow = vi.hoisted(() => vi.fn())

vi.mock('/src/model/account', () => ({ useAccount: () => ({ reportNow }) }))
vi.mock('/src/model/equalizer', async () => {
  const { ref } = await import('vue')
  eq.graphState = ref('none')
  return {
    playerOutputLatency: () => eq.latency,
    playerOutputStamp: () => eq.stamp,
    resumeEqualizer: vi.fn(),
    useEqualizer: () => ({ graphState: eq.graphState }),
  }
})
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/player', () => ({ usePlayer: () => player }))
vi.mock('/src/model/ui', () => ({ useUi: () => ({ toast, dismiss }) }))
vi.mock('/src/i18n', () => ({
  t: (key, params) => (params ? `${key} ${JSON.stringify(params)}` : key),
}))

const group = (leader, me = {}) => ({
  id: 'g1',
  leader: { id: `d:${leader}`, player: leader },
  members: [leader, 'me', 'c'].map((p) => ({
    id: `d:${p}`,
    player: p,
    ...(p === 'me' ? me : {}),
  })),
})
const trackA = { file: 'a.mp3', title: 'A', artist: 'X', duration: 200 }
const send = (frame) => api.listeners.forEach((fn) => fn(frame))
const frame = (playing) => ({
  type: 'sync_state',
  group: 'g1',
  track: trackA,
  position: 30,
  at: 1_000_000,
  playing,
  latency: 0,
})

// "The play button stays on pause or on play": a member's button read its
// own audio (or a stale session report), which only follows the leader a
// round trip later and not at all for a silent member. It now shows the
// group's state, turns at the click, then settles on the leader's state.
describe('the group play button follows the group', () => {
  let sync
  const gesture = (action) =>
    player.setFollowerDelegate.mock.calls.at(-1)[0](action, {}, () => {})
  const lastView = () => player.setPlayingView.mock.calls.at(-1)?.[0]
  const lastRemote = () => player.setRemoteView.mock.calls.at(-1)?.[0]

  beforeEach(async () => {
    vi.useFakeTimers()
    vi.setSystemTime(1_000_000)
    vi.stubGlobal('performance', { timeOrigin: 0, now: () => Date.now() })
    vi.resetModules()
    globalThis.window = {}
    api.listeners.length = 0
    api.openListeners.length = 0
    api.sent.length = 0
    for (const fn of [
      api.getPlaybackSync,
      api.playbackCommand,
      player.setPlayingView,
      player.setRemoteView,
      player.setFollowerDelegate,
    ])
      fn.mockClear()
    api.getPlaybackSync.mockResolvedValue({ data: null })
    api.playbackCommand.mockResolvedValue({ data: {} })
    audio.currentTime = 0
    audio.paused = true
    audio.play = vi.fn(() => Promise.resolve())
    player.isPlaying = ref(false)
    player.playBlocked = ref(false)
    player.currentTrack = ref(trackA)
    player.currentIndex = ref(0)
    eq.latency = null
    eq.stamp = null
    const handoff = await import('../model/handoff.js')
    handoff.useHandoff().sessions.value = [{ id: 'd:a', client: 'Desk' }]
    sync = (await import('../model/sync.js')).useSync()
    eq.graphState.value = 'none'
    sync.start()
  })

  afterEach(() => {
    send({ type: 'playback_sync', group: null })
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('shows the leader state on a sounding follower, at the click too', async () => {
    send({ type: 'playback_sync', group: group('a') })
    send(frame(true))
    await vi.advanceTimersByTimeAsync(0)
    expect(sync.groupPlaying.value).toBe(true)
    expect(lastView()).toBe(true)

    gesture('pause')
    await vi.advanceTimersByTimeAsync(0)
    // Before any frame: the button already shows the pause.
    expect(sync.groupPlaying.value).toBe(false)
    expect(lastView()).toBe(false)
    expect(api.playbackCommand).toHaveBeenCalledWith('d:a', 'pause', {})

    // A frame sent before the leader paused doesn't turn it back.
    send(frame(true))
    await vi.advanceTimersByTimeAsync(0)
    expect(sync.groupPlaying.value).toBe(false)

    // The leader's own state confirms it.
    send(frame(false))
    await vi.advanceTimersByTimeAsync(0)
    expect(sync.groupPlaying.value).toBe(false)
    send(frame(false))
    expect(lastView()).toBe(false)
  })

  it('settles on the real state when the leader never obeys', async () => {
    send({ type: 'playback_sync', group: group('a') })
    send(frame(true))
    gesture('pause')
    await vi.advanceTimersByTimeAsync(0)
    expect(sync.groupPlaying.value).toBe(false)
    await vi.advanceTimersByTimeAsync(3100)
    expect(sync.groupPlaying.value).toBe(true)
    expect(lastView()).toBe(true)
  })

  it('goes back at once when the order fails', async () => {
    send({ type: 'playback_sync', group: group('a') })
    send(frame(true))
    api.playbackCommand.mockRejectedValue(new Error('no'))
    gesture('pause')
    await vi.advanceTimersByTimeAsync(0)
    expect(sync.groupPlaying.value).toBe(true)
  })

  it('shows the group on a silent member, which never reports itself', async () => {
    send({ type: 'playback_sync', group: group('a', { output: false }) })
    send(frame(true))
    await vi.advanceTimersByTimeAsync(300)
    expect(lastRemote().playing).toBe(true)

    gesture('pause')
    await vi.advanceTimersByTimeAsync(300)
    // The 250 ms alignment must not repaint the old state over the click.
    expect(lastRemote().playing).toBe(false)

    send(frame(false))
    await vi.advanceTimersByTimeAsync(300)
    expect(lastRemote().playing).toBe(false)
    send(frame(true))
    await vi.advanceTimersByTimeAsync(300)
    expect(lastRemote().playing).toBe(true)
  })

  it('turns at once on the leader and answers to its own player', async () => {
    send({ type: 'playback_sync', group: group('me') })
    player.isPlaying.value = true
    await vi.advanceTimersByTimeAsync(0)
    expect(sync.groupPlaying.value).toBe(true)
    await sync.controlGroup('pause')
    expect(player.pause).toHaveBeenCalled()
    expect(sync.groupPlaying.value).toBe(false)
    player.isPlaying.value = false
    await vi.advanceTimersByTimeAsync(0)
    expect(sync.groupPlaying.value).toBe(false)
  })

  it('sends the panel controls of a follower to the leader', async () => {
    send({ type: 'playback_sync', group: group('a') })
    send(frame(false))
    await sync.controlGroup('play')
    await vi.advanceTimersByTimeAsync(0)
    expect(api.leadPlaybackSync).toHaveBeenCalled()
  })

  it('adds or removes a device from the sounds, never the last one', async () => {
    send({ type: 'playback_sync', group: group('a') })
    const members = () =>
      ['a', 'me', 'c'].map((p) => ({ id: `d:${p}`, player: p }))
    // Everyone sounds: silencing one sends the others.
    await sync.toggleOutput({ id: 'd:c' })
    expect(api.outputPlaybackSync).toHaveBeenLastCalledWith(['d:a', 'd:me'])
    // Only "a" sounds: it can't be silenced, "c" can be added.
    const only = { ...group('a'), members: members() }
    only.members.forEach((m) => (m.output = m.player === 'a'))
    send({ type: 'playback_sync', group: only })
    expect(await sync.toggleOutput({ id: 'd:a' })).toBe(false)
    await sync.toggleOutput({ id: 'd:c' })
    expect(api.outputPlaybackSync).toHaveBeenLastCalledWith(['d:a', 'd:c'])
  })
})

describe('deviceKind', () => {
  it('tells a phone from a computer by its name', () => {
    expect(deviceKind('Chrome on Android')).toBe('phone')
    expect(deviceKind('Safari on iOS')).toBe('phone')
    expect(deviceKind('Firefox on Linux')).toBe('computer')
    expect(deviceKind('Living room PC')).toBe('computer')
    expect(deviceKind('GROSPC')).toBe('')
    expect(deviceKind('')).toBe('')
  })
})
