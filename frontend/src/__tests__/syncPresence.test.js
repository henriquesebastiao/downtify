// Devices are connected by default: this tab announces its presence, an
// idle device joins the group on the first sync_state, the switch leaves,
// and a member that doesn't sound follows muted.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

const api = vi.hoisted(() => ({
  clientId: 'me',
  listeners: [],
  openListeners: [],
  sent: [],
  getPlaybackSync: vi.fn(),
  getPlaybackSessions: vi.fn(),
  leavePlaybackSync: vi.fn(() => Promise.resolve({ data: {} })),
  leadPlaybackSync: vi.fn(() => Promise.resolve({ data: {} })),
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
  onOpen(fn) {
    api.openListeners.push(fn)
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
}))
const toast = vi.hoisted(() => vi.fn(() => 7))
const dismiss = vi.hoisted(() => vi.fn())

vi.mock('/src/model/account', () => ({
  useAccount: () => ({ reportNow: vi.fn() }),
}))
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/player', () => ({ usePlayer: () => player }))
vi.mock('/src/model/ui', () => ({ useUi: () => ({ toast, dismiss }) }))
vi.mock('/src/i18n', () => ({ t: (key) => key }))

const member = (p, output) => ({ id: `d:${p}`, player: p, output })
const group = (leader, outputs = { a: true, me: false }) => ({
  id: 'g1',
  leader: { id: `d:${leader}`, player: leader },
  members: Object.entries(outputs).map(([p, o]) => member(p, o)),
})
const trackA = { file: 'a.mp3', title: 'A', artist: 'X', duration: 200 }
const send = (frame) => api.listeners.forEach((fn) => fn(frame))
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
const presences = () => api.sent.filter((m) => m.type === 'presence')

describe('presence and automatic sync', () => {
  let sync
  const store = {}

  beforeEach(async () => {
    vi.useFakeTimers()
    vi.setSystemTime(1_000_000)
    // The synchronization reads performance.now(): follow the fake Date.
    vi.stubGlobal('performance', { timeOrigin: 0, now: () => Date.now() })
    vi.resetModules()
    globalThis.window = {}
    globalThis.localStorage = {
      getItem: (k) => store[k] ?? null,
      setItem: (k, v) => {
        store[k] = String(v)
      },
    }
    for (const k of Object.keys(store)) delete store[k]
    api.listeners.length = 0
    api.openListeners.length = 0
    api.sent.length = 0
    for (const fn of [
      api.getPlaybackSync,
      api.leavePlaybackSync,
      api.outputPlaybackSync,
      player.play,
      player.resumeQueue,
      player.setRemoteView,
      player.releaseAudio,
      toast,
      dismiss,
    ])
      fn.mockClear()
    api.getPlaybackSync.mockResolvedValue({ data: null })
    api.getPlaybackSessions.mockResolvedValue({ data: [] })
    audio.currentTime = 0
    audio.paused = true
    audio.play = vi.fn(() => Promise.resolve())
    // An idle tab: nothing loaded, nothing ever played.
    player.isPlaying = ref(false)
    player.playBlocked = ref(false)
    player.currentTrack = ref(null)
    player.currentIndex = ref(-1)
    const handoff = await import('../model/handoff.js')
    handoff.useHandoff().sessions.value = [{ id: 'd:a', client: 'Desk' }]
    sync = (await import('../model/sync.js')).useSync()
    sync.start()
  })

  afterEach(() => {
    send({ type: 'playback_sync', group: null })
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('announces its presence on starting, on (re)opening and every 30 s', async () => {
    expect(presences()).toHaveLength(1)
    expect(presences()[0]).toMatchObject({ auto_sync: true })
    expect(presences()[0].browser).toBeTruthy()
    api.openListeners.forEach((fn) => fn())
    expect(presences()).toHaveLength(2)
    await vi.advanceTimersByTimeAsync(30000)
    expect(presences()).toHaveLength(3)
    await vi.advanceTimersByTimeAsync(30000)
    expect(presences()).toHaveLength(4)
  })

  it('announces the switch and keeps it', async () => {
    await sync.setAutoSync(false)
    expect(presences().at(-1)).toMatchObject({ auto_sync: false })
    expect(store['downtify-sync-auto']).toBe('false')
    await sync.setAutoSync(true)
    expect(presences().at(-1)).toMatchObject({ auto_sync: true })
    expect(sync.autoSync.value).toBe(true)
  })

  it('turning the switch off leaves the group, after saying so', async () => {
    send({ type: 'playback_sync', group: group('a') })
    await sync.setAutoSync(false)
    expect(presences().at(-1)).toMatchObject({ auto_sync: false })
    expect(api.leavePlaybackSync).toHaveBeenCalledWith('d:me')
    expect(sync.group.value).toBeNull()
  })

  it('leaving by hand also stops joining by itself', async () => {
    send({ type: 'playback_sync', group: group('a') })
    await sync.leave()
    expect(sync.autoSync.value).toBe(false)
    expect(presences().at(-1)).toMatchObject({ auto_sync: false })
  })

  it('lists the connected devices of other tabs', () => {
    send({
      type: 'presence',
      devices: [
        { id: 'd:me', player: 'me', auto_sync: true },
        { id: 'd:z', player: 'z', auto_sync: true },
      ],
    })
    expect(sync.others.value.map((d) => d.player)).toEqual(['z'])
    expect(sync.idleDevices([{ id: 'd:a' }]).map((d) => d.id)).toEqual(['d:z'])
  })

  it("an idle device loads the leader's song and plays on the first sync_state", () => {
    send({ type: 'playback_sync', group: group('a', { a: true, me: true }) })
    send(state())
    expect(player.resumeQueue).toHaveBeenCalledTimes(1)
    expect(player.resumeQueue.mock.calls[0][0][0].file).toBe('a.mp3')
    // It loaded: the next alignment plays it.
    player.currentTrack.value = trackA
    vi.advanceTimersByTime(300)
    expect(player.play).toHaveBeenCalled()
  })

  it('shows the "Join the sync" prompt when the browser blocks the idle device', async () => {
    send({ type: 'playback_sync', group: group('a', { a: true, me: true }) })
    send(state())
    player.currentTrack.value = trackA
    player.playBlocked.value = true
    await vi.advanceTimersByTimeAsync(300)
    expect(sync.needsGesture.value).toBe(true)
    expect(toast.mock.calls[0][0]).toBe('sync.joinPromptDevice')
    expect(toast.mock.calls[0][1].action.label).toBe('sync.join')
  })

  describe('a member that does not sound', () => {
    it('downloads nothing: no audio, a remote view of the leader', async () => {
      send({ type: 'playback_sync', group: group('a') })
      expect(sync.sounds.value).toBe(false)
      expect(player.releaseAudio).toHaveBeenCalled()
      send(state({ position: 30, playing: true }))
      const view = player.setRemoteView.mock.calls.at(-1)[0]
      expect(view.track.file).toBe('a.mp3')
      expect(view.playing).toBe(true)
      expect(view.position).toBeCloseTo(30, 0)
      // The view moves with the shared clock, the audio is never touched.
      await vi.advanceTimersByTimeAsync(2000)
      const later = player.setRemoteView.mock.calls.at(-1)[0]
      expect(later.position).toBeGreaterThan(view.position + 1)
      expect(player.resumeQueue).not.toHaveBeenCalled()
      expect(player.play).not.toHaveBeenCalled()
      expect(sync.needsGesture.value).toBe(false)
      expect(toast).not.toHaveBeenCalled()
    })

    it('shows a pause as a pause', () => {
      send({ type: 'playback_sync', group: group('a') })
      send(state({ playing: false, position: 41 }))
      const view = player.setRemoteView.mock.calls.at(-1)[0]
      expect(view).toMatchObject({ playing: false, position: 41 })
    })

    it('loads the leader song when it gets the sound, "Tap to listen" if blocked', async () => {
      send({ type: 'playback_sync', group: group('a') })
      send(state())
      player.resumeQueue.mockClear()
      send({
        type: 'playback_sync',
        group: group('a', { a: true, me: true }),
      })
      expect(player.setRemoteView).toHaveBeenLastCalledWith(null)
      send(state())
      expect(player.resumeQueue).toHaveBeenCalledTimes(1)
      expect(player.resumeQueue.mock.calls[0][0][0].file).toBe('a.mp3')
      player.currentTrack.value = trackA
      player.playBlocked.value = true
      await vi.advanceTimersByTimeAsync(300)
      expect(toast.mock.calls[0][0]).toBe('sync.tapToListen')
    })

    it('leaves the view when the group ends', () => {
      send({ type: 'playback_sync', group: group('a') })
      send({ type: 'playback_sync', group: null })
      expect(player.setRemoteView).toHaveBeenLastCalledWith(null)
    })
  })

  describe('the sound buttons', () => {
    beforeEach(() => {
      send({ type: 'playback_sync', group: group('a') })
      api.outputPlaybackSync.mockImplementation((ids) =>
        Promise.resolve({
          data: group(
            ids === 'all' ? 'a' : 'me',
            ids === 'all' ? { a: true, me: true } : { me: true, a: false }
          ),
        })
      )
    })

    it('"Play here" lets this device alone sound', async () => {
      await sync.playHere()
      expect(api.outputPlaybackSync).toHaveBeenCalledWith(['d:me'])
      expect(sync.sounds.value).toBe(true)
      expect(sync.role.value).toBe('leader')
    })

    it('"Play there" lets that device alone sound', async () => {
      await sync.playThere({ id: 'd:a' })
      expect(api.outputPlaybackSync).toHaveBeenCalledWith(['d:a'])
    })

    it('"Play on all devices" lets every member sound', async () => {
      await sync.playAll()
      expect(api.outputPlaybackSync).toHaveBeenCalledWith('all')
      expect(sync.soundsOn({ id: 'd:a' })).toBe(true)
      expect(sync.soundsOn({ id: 'd:me' })).toBe(true)
    })
  })
})
