import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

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

const group = (leader, ids = ['a', 'me', 'c']) => ({
  id: 'g1',
  leader: { id: `d:${leader}`, player: leader },
  members: ids.map((p) => ({ id: `d:${p}`, player: p })),
})
const trackA = { file: 'a.mp3', title: 'A', artist: 'X', duration: 200 }
const send = (frame) => api.listeners.forEach((fn) => fn(frame))

describe('sync gesture prompt and latency', () => {
  let sync
  const state = (extra = {}) => ({
    type: 'sync_state',
    group: 'g1',
    track: trackA,
    position: 30,
    at: 1_000_000,
    playing: true,
    latency: 0,
    ...extra,
  })

  beforeEach(async () => {
    vi.useFakeTimers()
    vi.setSystemTime(1_000_000)
    // The synchronization reads performance.now(): follow the fake Date.
    vi.stubGlobal('performance', { timeOrigin: 0, now: () => Date.now() })
    vi.resetModules()
    globalThis.window = {}
    api.listeners.length = 0
    api.openListeners.length = 0
    api.sent.length = 0
    for (const fn of [api.getPlaybackSync, player.play, toast, dismiss])
      fn.mockClear()
    api.getPlaybackSync.mockResolvedValue({ data: null })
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
    send({ type: 'playback_sync', group: group('a') })
  })

  afterEach(() => {
    send({ type: 'playback_sync', group: null })
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('shows no prompt while play works', () => {
    send(state())
    expect(toast).not.toHaveBeenCalled()
    expect(sync.needsGesture.value).toBe(false)
  })

  it('shows a persistent prompt naming the leader when play is blocked', async () => {
    send(state())
    player.playBlocked.value = true
    await vi.advanceTimersByTimeAsync(0)
    expect(sync.needsGesture.value).toBe(true)
    expect(toast).toHaveBeenCalledTimes(1)
    const [text, options] = toast.mock.calls[0]
    expect(text).toBe('sync.joinPromptDevice {"device":"Desk"}')
    expect(options.timeout).toBe(0)
    expect(options.action.label).toBe('sync.join')
  })

  it('also shows it for a suspended audio context', async () => {
    send(state())
    eq.graphState.value = 'suspended'
    await vi.advanceTimersByTimeAsync(0)
    expect(toast).toHaveBeenCalledTimes(1)
  })

  it('goes away when playing resumes or the group ends', async () => {
    send(state())
    player.playBlocked.value = true
    await vi.advanceTimersByTimeAsync(0)
    player.playBlocked.value = false
    await vi.advanceTimersByTimeAsync(0)
    expect(dismiss).toHaveBeenCalledWith(7)
    toast.mockClear()
    player.playBlocked.value = true
    await vi.advanceTimersByTimeAsync(0)
    expect(toast).toHaveBeenCalledTimes(1)
    dismiss.mockClear()
    send({ type: 'playback_sync', group: null })
    await vi.advanceTimersByTimeAsync(0)
    expect(dismiss).toHaveBeenCalledWith(7)
  })

  it('does not ask play() again every 250 ms while blocked', async () => {
    send(state())
    expect(player.play).toHaveBeenCalledTimes(1)
    player.playBlocked.value = true
    player.play.mockClear()
    await vi.advanceTimersByTimeAsync(2000)
    expect(player.play).not.toHaveBeenCalled()
  })

  it('the prompt button wakes the audio and plays', async () => {
    send(state())
    player.playBlocked.value = true
    await vi.advanceTimersByTimeAsync(0)
    toast.mock.calls[0][1].action.run()
    expect(audio.play).toHaveBeenCalled()
  })

  it('reads the latency on the player context and re-measures it', async () => {
    eq.latency = 0.042
    await vi.advanceTimersByTimeAsync(30000)
    expect(sync.measuredLatency.value).toBeCloseTo(0.042)
    eq.latency = 0.12
    await vi.advanceTimersByTimeAsync(30000)
    expect(sync.measuredLatency.value).toBeCloseTo(0.12)
    eq.latency = 5
    await vi.advanceTimersByTimeAsync(30000)
    expect(sync.measuredLatency.value).toBe(1)
  })

  it('the fine buttons move the delay by 10 ms', () => {
    sync.setDelay(0)
    sync.setDelay(sync.userDelayMs.value + 10)
    sync.setDelay(sync.userDelayMs.value + 10)
    sync.setDelay(sync.userDelayMs.value - 10)
    expect(sync.userDelayMs.value).toBe(10)
  })

  it('exposes read-only diagnostics', () => {
    expect(globalThis.window.__downtifySync).toMatchObject({
      role: 'follower',
      outputClock: 'currentTime',
      samples: 0,
      driftPpm: 0,
      delayMs: null,
    })
  })

  describe('the clock', () => {
    // A pong that took `trip` ms, from a server 5000 ms ahead.
    const answer = (trip = 4) => {
      const t0 = Date.now() - trip
      const t1 = t0 + trip / 2 + 5000
      send({ type: 'clock_pong', t0, t1, t2: t1, server: t1 })
    }

    it('pings 8 times on joining, then every 2 s', () => {
      api.sent.length = 0
      vi.advanceTimersByTime(1000)
      // The burst of joining ran in beforeEach, before the clear.
      expect(api.sent.filter((m) => m.type === 'clock_ping')).toHaveLength(7)
      api.sent.length = 0
      vi.advanceTimersByTime(10000)
      expect(api.sent.filter((m) => m.type === 'clock_ping')).toHaveLength(5)
    })

    it('reads the four stamps of a pong into the diagnostics', () => {
      answer(4)
      expect(globalThis.window.__downtifySync).toMatchObject({
        clockOffsetMs: 5000,
        delayMs: 4,
        samples: 1,
        driftPpm: 0,
      })
    })

    it('rejects a slow answer among quick ones', () => {
      answer(4)
      vi.advanceTimersByTime(2000)
      answer(80)
      vi.advanceTimersByTime(2000)
      answer(5)
      expect(globalThis.window.__downtifySync.samples).toBe(2)
    })

    it('starts the window over when the socket reopens', () => {
      answer(4)
      api.openListeners.forEach((fn) => fn())
      expect(globalThis.window.__downtifySync.samples).toBe(0)
    })
  })

  describe('the output instant', () => {
    it('reads the speaker position from the audio context stamp', () => {
      eq.stamp = 0.05
      audio.paused = false
      audio.currentTime = 30.05
      send(state({ out: true }))
      expect(player.setRateOverride).toHaveBeenLastCalledWith(1)
      expect(globalThis.window.__downtifySync).toMatchObject({
        outputClock: 'output-timestamp',
        latencyMs: 50,
      })
    })

    it('does not subtract the leader latency from an output instant', () => {
      eq.stamp = 0
      audio.paused = false
      audio.currentTime = 30
      send(state({ out: true, latency: 0.2 }))
      expect(player.setRateOverride).toHaveBeenLastCalledWith(1)
    })

    it('falls back on the measured latency without a stamp', () => {
      eq.stamp = null
      eq.latency = 0.05
      audio.paused = false
      sync.measuredLatency.value = 0.05
      send({ type: 'playback_sync', group: null })
      send({ type: 'playback_sync', group: group('a') })
      audio.currentTime = 30.05
      send(state())
      expect(player.setRateOverride).toHaveBeenLastCalledWith(1)
      expect(globalThis.window.__downtifySync.outputClock).toBe('currentTime')
    })

    it('smooths the error before bending the speed', () => {
      audio.paused = false
      audio.currentTime = 30
      send(state())
      send(state({ at: 1_000_000 }))
      // One reading 40 ms off does not change the speed: the median of
      // the last readings (0, 0, 0.04) is 0.
      audio.currentTime = 30.04
      send(state())
      expect(player.setRateOverride).toHaveBeenLastCalledWith(1)
      expect(globalThis.window.__downtifySync.errMs).toBe(0)
      expect(globalThis.window.__downtifySync.rawErrMs).toBe(40)
    })
  })

  describe('as leader', () => {
    beforeEach(() => {
      player.isPlaying.value = true
      audio.currentTime = 12
      send({ type: 'playback_sync', group: null })
      api.sent.length = 0
    })

    it('sends the speaker instant, flagged `out`, when the context tells', () => {
      eq.stamp = 0.04
      send({ type: 'playback_sync', group: group('me') })
      const frame = api.sent.find((m) => m.type === 'sync_state')
      expect(frame.out).toBe(true)
      expect(frame.position).toBe(12)
      expect(frame.latency).toBe(0.04)
      expect(frame.at).toBeCloseTo(1_000_000 + 40)
    })

    it('sends the decode instant, no `out`, without a stamp', () => {
      eq.stamp = null
      send({ type: 'playback_sync', group: group('me') })
      const frame = api.sent.find((m) => m.type === 'sync_state')
      expect('out' in frame).toBe(false)
      expect(frame.at).toBeCloseTo(1_000_000)
    })
  })
})
