// "Play there" / "Play on all devices" from another device, end to end on
// the model: A leads and plays, B follows in silence (remote view). The
// server's answer is simulated by the frames it would send.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

const api = vi.hoisted(() => ({
  clientId: 'a',
  listeners: [],
  sent: [],
  getPlaybackSync: vi.fn(),
  getPlaybackSessions: vi.fn(),
  leavePlaybackSync: vi.fn(() => Promise.resolve({ data: {} })),
  outputPlaybackSync: vi.fn(),
  playbackCommand: vi.fn(() => Promise.resolve({ data: {} })),
  send: vi.fn((m) => {
    api.sent.push(m)
    return true
  }),
  onMessage(fn) {
    api.listeners.push(fn)
    return () => {}
  },
  onOpen() {
    return () => {}
  },
}))
const audio = vi.hoisted(() => ({
  currentTime: 0,
  paused: true,
  addEventListener: vi.fn(),
  removeEventListener: vi.fn(),
}))
const player = vi.hoisted(() => ({
  resumeQueue: vi.fn(),
  pause: vi.fn(),
  play: vi.fn(),
  getAudio: () => audio,
  setRateOverride: vi.fn(),
  setFollowing: vi.fn(),
  setFollowerDelegate: vi.fn(),
  setRemoteView: vi.fn(),
  releaseAudio: vi.fn(),
  unlockAudio: vi.fn(),
}))
const toast = vi.hoisted(() => vi.fn(() => 7))
const reportNow = vi.hoisted(() => vi.fn())

vi.mock('/src/model/account', () => ({
  useAccount: () => ({ reportNow }),
}))
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/player', () => ({ usePlayer: () => player }))
vi.mock('/src/model/ui', () => ({
  useUi: () => ({ toast, dismiss: vi.fn() }),
}))
vi.mock('/src/i18n', () => ({ t: (key) => key }))

const song = (n) => ({ file: `${n}.mp3`, title: n, artist: 'X', duration: 200 })
const member = (p, output) => ({ id: `d:${p}`, player: p, output })
const group = (leader, outputs) => ({
  id: 'g1',
  leader: { id: `d:${leader}`, player: leader },
  members: Object.entries(outputs).map(([p, o]) => member(p, o)),
})
const send = (frame) => api.listeners.forEach((fn) => fn(frame))
const state = (extra = {}) => ({
  type: 'sync_state',
  group: 'g1',
  track: song('a'),
  position: 30,
  at: 1_000_000,
  playing: true,
  latency: 0,
  ...extra,
})
const queue = { items: [song('a'), song('b'), song('c')], index: 0 }

async function boot(clientId) {
  api.clientId = clientId
  api.listeners.length = 0
  api.sent.length = 0
  vi.resetModules()
  for (const fn of Object.values(player)) fn.mockClear?.()
  for (const fn of [toast, reportNow, api.outputPlaybackSync]) fn.mockClear()
  player.isPlaying = ref(false)
  player.playBlocked = ref(false)
  player.currentTrack = ref(null)
  player.currentIndex = ref(-1)
  const handoff = await import('../model/handoff.js')
  handoff.useHandoff().sessions.value = []
  const sync = (await import('../model/sync.js')).useSync()
  sync.start()
  return sync
}

describe('Play there from another device', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(1_000_000)
    vi.stubGlobal('performance', { timeOrigin: 0, now: () => Date.now() })
    globalThis.window = {}
    const store = {}
    globalThis.localStorage = {
      getItem: (k) => store[k] ?? null,
      setItem: (k, v) => {
        store[k] = String(v)
      },
      removeItem: (k) => delete store[k],
    }
    api.getPlaybackSync.mockResolvedValue({ data: null })
    api.getPlaybackSessions.mockResolvedValue({ data: [] })
  })

  afterEach(() => {
    send({ type: 'playback_sync', group: null })
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('the silent device loads the leader queue and plays when handed the output', async () => {
    const b = await boot('b')
    send({ type: 'playback_sync', group: group('a', { a: true, b: false }) })
    send(state())
    expect(b.sounds.value).toBe(false)
    expect(player.releaseAudio).toHaveBeenCalled()
    expect(player.setRemoteView.mock.calls.at(-1)[0].track.file).toBe('a.mp3')
    // A pressed "Play there" on B: B now leads and sounds.
    send({
      type: 'playback_sync',
      group: group('b', { b: true, a: false }),
      handover: {
        from: 'd:a',
        queue,
        state: state({ position: 40 }),
        reason: 'output',
      },
    })
    expect(b.role.value).toBe('leader')
    expect(b.sounds.value).toBe(true)
    const [rows, options] = player.resumeQueue.mock.calls[0]
    expect(rows.map((r) => r.file)).toEqual(['a.mp3', 'b.mp3', 'c.mp3'])
    expect(options.index).toBe(0)
    expect(options.at).toBeGreaterThanOrEqual(40)
    expect(player.pause).not.toHaveBeenCalled()
    expect(player.setRemoteView).toHaveBeenLastCalledWith(null)
    expect(toast).not.toHaveBeenCalled()
  })

  it('still plays the leader song when its queue was never known', async () => {
    const b = await boot('b')
    send({ type: 'playback_sync', group: group('a', { a: true, b: false }) })
    send(state())
    send({
      type: 'playback_sync',
      group: group('b', { b: true, a: false }),
      handover: { from: 'd:a', queue: null, state: state(), reason: 'output' },
    })
    expect(b.role.value).toBe('leader')
    expect(player.resumeQueue).toHaveBeenCalledTimes(1)
    const [rows, options] = player.resumeQueue.mock.calls[0]
    expect(rows.map((r) => r.file)).toEqual(['a.mp3'])
    expect(options.index).toBe(0)
  })

  it('the leader that gives the sound away goes silent and shows the remote view', async () => {
    const a = await boot('a')
    send({ type: 'playback_sync', group: group('a', { a: true, b: false }) })
    player.currentTrack.value = song('a')
    player.isPlaying.value = true
    api.outputPlaybackSync.mockResolvedValue({
      data: group('b', { b: true, a: false }),
    })
    player.releaseAudio.mockClear()
    await a.playThere({ id: 'd:b' })
    expect(api.outputPlaybackSync).toHaveBeenCalledWith(['d:b'])
    expect(a.role.value).toBe('follower')
    expect(a.sounds.value).toBe(false)
    expect(player.releaseAudio).toHaveBeenCalled()
    // The new leader's state fills the remote view; no sound here.
    send(state())
    expect(player.setRemoteView.mock.calls.at(-1)[0].track.file).toBe('a.mp3')
    expect(player.play).not.toHaveBeenCalled()
  })

  it('"Play on all devices" makes the silent device sound too', async () => {
    const b = await boot('b')
    send({ type: 'playback_sync', group: group('a', { a: true, b: false }) })
    send(state())
    api.outputPlaybackSync.mockResolvedValue({
      data: group('a', { a: true, b: true }),
    })
    await b.playAll()
    expect(api.outputPlaybackSync).toHaveBeenCalledWith('all')
    expect(b.sounds.value).toBe(true)
    expect(player.setRemoteView).toHaveBeenLastCalledWith(null)
    send(state())
    expect(player.resumeQueue).toHaveBeenCalledTimes(1)
  })

  it('shows every failure instead of swallowing it', async () => {
    const a = await boot('a')
    send({ type: 'playback_sync', group: group('a', { a: true, b: false }) })
    api.outputPlaybackSync.mockRejectedValue(new Error('404'))
    expect(await a.playThere({ id: 'd:b' })).toBe(false)
    expect(toast).toHaveBeenLastCalledWith('sync.failed', { kind: 'error' })
    toast.mockClear()
    expect(await a.playThere({})).toBe(false)
    expect(toast).toHaveBeenLastCalledWith('sync.failed', { kind: 'error' })
  })

  it('asks to tap to listen, and says it is not playing, when the browser refuses', async () => {
    const b = await boot('b')
    send({ type: 'playback_sync', group: group('a', { a: true, b: false }) })
    send(state())
    send({
      type: 'playback_sync',
      group: group('b', { b: true, a: false }),
      handover: { from: 'd:a', queue, state: state(), reason: 'output' },
    })
    player.currentTrack.value = song('a')
    player.isPlaying.value = true
    player.playBlocked.value = true
    await vi.advanceTimersByTimeAsync(300)
    expect(b.needsGesture.value).toBe(true)
    expect(toast.mock.calls.at(-1)[0]).toBe('sync.tapToListen')
    expect(reportNow).toHaveBeenCalledWith('paused')
  })

  it('announces the name the user gave, keeps it, and forgets it when emptied', async () => {
    const a = await boot('a')
    expect(api.sent.at(-1)).toMatchObject({ type: 'presence', name: '' })
    expect(a.setDeviceName('  Salon \n PC ')).toBe('Salon PC')
    expect(api.sent.at(-1)).toMatchObject({
      type: 'presence',
      name: 'Salon PC',
    })
    expect(globalThis.localStorage.getItem('downtify-device-name')).toBe(
      'Salon PC'
    )
    expect(a.setDeviceName('x'.repeat(80))).toHaveLength(40)
    expect(a.setDeviceName('')).toBe('')
    expect(globalThis.localStorage.getItem('downtify-device-name')).toBeNull()
    expect(api.sent.at(-1)).toMatchObject({ name: '' })
  })
})
