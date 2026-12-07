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
  adoptQueue: vi.fn(),
  pause: vi.fn(),
  play: vi.fn(),
  next: vi.fn(),
  prev: vi.fn(),
  getAudio: () => audio,
  setRateOverride: vi.fn(),
  setFollowing: vi.fn(),
  setFollowerDelegate: vi.fn(),
}))
const toast = vi.hoisted(() => vi.fn())
const reportNow = vi.hoisted(() => vi.fn())

vi.mock('/src/model/account', () => ({ useAccount: () => ({ reportNow }) }))
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/player', () => ({ usePlayer: () => player }))
vi.mock('/src/model/ui', () => ({ useUi: () => ({ toast }) }))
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

describe('synchronized playback model', () => {
  let sync
  let sessions

  beforeEach(async () => {
    vi.useFakeTimers()
    vi.setSystemTime(1_000_000)
    // The synchronization reads performance.now(): follow the fake Date.
    vi.stubGlobal('performance', { timeOrigin: 0, now: () => Date.now() })
    vi.resetModules()
    api.listeners.length = 0
    api.openListeners.length = 0
    api.sent.length = 0
    for (const fn of [
      api.getPlaybackSync,
      api.startPlaybackSync,
      api.leavePlaybackSync,
      api.stopPlaybackSync,
      api.leadPlaybackSync,
      api.playbackCommand,
      api.send,
      player.resumeQueue,
      player.adoptQueue,
      player.pause,
      player.play,
      player.setRateOverride,
      player.setFollowing,
      toast,
      reportNow,
    ])
      fn.mockClear()
    api.getPlaybackSync.mockResolvedValue({ data: null })
    api.getPlaybackSessions.mockResolvedValue({ data: [] })
    api.startPlaybackSync.mockImplementation((leader, members) =>
      Promise.resolve({
        data: {
          id: 'g1',
          leader: { id: leader, player: leader.split(':')[1] },
          members: members.map((id) => ({ id, player: id.split(':')[1] })),
        },
      })
    )
    audio.currentTime = 0
    audio.paused = false
    player.isPlaying = ref(true)
    player.currentTrack = ref(trackA)
    player.currentIndex = ref(0)
    const handoff = await import('../model/handoff.js')
    sessions = handoff.useHandoff().sessions
    sessions.value = []
    sync = (await import('../model/sync.js')).useSync()
  })

  afterEach(() => {
    send({ type: 'playback_sync', group: null })
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('loads the group at start and from frames', async () => {
    api.getPlaybackSync.mockResolvedValue({ data: group('a') })
    sync.start()
    await vi.waitFor(() => expect(sync.group.value?.id).toBe('g1'))
    expect(sync.role.value).toBe('follower')
    expect(player.setFollowing).toHaveBeenCalledWith(true)
    expect(player.setRateOverride).toHaveBeenCalledWith(1)
    send({ type: 'playback_sync', group: null })
    expect(sync.group.value).toBeNull()
    expect(player.setFollowing).toHaveBeenLastCalledWith(false)
    expect(player.setRateOverride).toHaveBeenLastCalledWith(null)
  })

  it('pings the clock in a burst of 8 on joining', () => {
    sync.start()
    send({ type: 'playback_sync', group: group('a') })
    vi.advanceTimersByTime(1000)
    expect(api.sent.filter((m) => m.type === 'clock_ping')).toHaveLength(8)
  })

  describe('as leader', () => {
    it('emits its state on joining and every second while playing', () => {
      sync.start()
      audio.currentTime = 12.5
      send({ type: 'playback_sync', group: group('me') })
      const first = api.sent.find((m) => m.type === 'sync_state')
      expect(first).toMatchObject({
        group: 'g1',
        position: 12.5,
        playing: true,
        track: { file: 'a.mp3', title: 'A', artist: 'X', duration: 200 },
        index: 0,
      })
      expect(Number.isFinite(first.at)).toBe(true)
      api.sent.length = 0
      vi.advanceTimersByTime(3000)
      expect(api.sent.filter((m) => m.type === 'sync_state')).toHaveLength(3)
    })

    it('stays quiet while paused', () => {
      sync.start()
      send({ type: 'playback_sync', group: group('me') })
      player.isPlaying.value = false
      api.sent.length = 0
      vi.advanceTimersByTime(3000)
      expect(api.sent.filter((m) => m.type === 'sync_state')).toHaveLength(0)
    })
  })

  describe('as follower', () => {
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
    beforeEach(() => {
      sync.start()
      send({ type: 'playback_sync', group: group('a') })
    })

    it('jumps when far off, with a small lead', () => {
      audio.currentTime = 5
      send(state())
      expect(audio.currentTime).toBeCloseTo(30.15)
    })

    it('bends the speed when slightly off', () => {
      audio.currentTime = 30.1
      send(state())
      expect(player.setRateOverride).toHaveBeenLastCalledWith(
        expect.closeTo(0.95, 5)
      )
      expect(audio.currentTime).toBe(30.1)
    })

    it('plays at 1 when in sync', () => {
      audio.currentTime = 30.005
      send(state())
      expect(player.setRateOverride).toHaveBeenLastCalledWith(1)
    })

    it('applies the leader latency and the sync delay', () => {
      send(state({ latency: 0.1 }))
      player.setRateOverride.mockClear()
      sync.setDelay(100)
      audio.currentTime = 30 - 0.1 + 0.1
      vi.advanceTimersByTime(250)
      // expected = 30.25 + (0 - 0.1) + 0.1 = 30.25 at +250 ms
      expect(audio.currentTime).toBe(30)
      expect(player.setRateOverride).toHaveBeenCalled()
    })

    it('realigns every 250 ms, extrapolating the last state', () => {
      audio.currentTime = 30
      send(state())
      vi.advanceTimersByTime(250)
      // 250 ms later the target is 30.25: 0.25 behind sits on the edge
      expect(player.setRateOverride).toHaveBeenLastCalledWith(
        expect.closeTo(1.05, 5)
      )
    })

    it('loads a different song, once', () => {
      player.currentTrack.value = { file: 'z.mp3' }
      send(state())
      send(state())
      vi.advanceTimersByTime(500)
      expect(player.resumeQueue).toHaveBeenCalledTimes(1)
      const [rows, options] = player.resumeQueue.mock.calls[0]
      expect(rows[0].file).toBe('a.mp3')
      expect(options.at).toBeCloseTo(30)
    })

    it('says once when the song is not in the library here', () => {
      player.currentTrack.value = { file: 'z.mp3' }
      const unknown = { track_id: 'spot:1', title: 'S' }
      send(state({ track: unknown }))
      send(state({ track: unknown }))
      expect(player.resumeQueue).not.toHaveBeenCalled()
      expect(toast).toHaveBeenCalledTimes(1)
      expect(toast).toHaveBeenCalledWith('sync.noSong', { kind: 'error' })
    })

    it('pauses and places itself when the leader pauses', () => {
      audio.currentTime = 10
      send(state({ playing: false, position: 20 }))
      expect(player.pause).toHaveBeenCalled()
      expect(audio.currentTime).toBe(20)
    })

    it('starts playing when it was not', () => {
      audio.paused = true
      send(state())
      expect(player.play).toHaveBeenCalled()
      expect(audio.currentTime).toBeCloseTo(30.15)
    })

    it('ignores frames of another group', () => {
      audio.currentTime = 5
      send(state({ group: 'other' }))
      expect(audio.currentTime).toBe(5)
    })

    it('does not emit sync_state', () => {
      api.sent.length = 0
      send(state())
      vi.advanceTimersByTime(3000)
      expect(api.sent.filter((m) => m.type === 'sync_state')).toHaveLength(0)
    })
  })

  describe('leader handover', () => {
    const state = {
      type: 'sync_state',
      group: 'g1',
      track: { file: 'b.mp3' },
      position: 40,
      at: 1_000_000,
      playing: true,
      latency: 0,
    }
    const queue = {
      items: [{ file: 'a.mp3' }, { file: 'b.mp3' }, { file: 'c.mp3' }],
      index: 0,
    }

    it('the new leader loads the queue where the old one was, and emits', () => {
      sync.start()
      send({ type: 'playback_sync', group: group('a') })
      player.currentTrack.value = { file: 'z.mp3' }
      send({
        type: 'playback_sync',
        group: { ...group('me', ['me', 'c']), id: 'g1' },
        handover: { from: 'd:a', queue, state },
      })
      expect(sync.role.value).toBe('leader')
      const [rows, options] = player.resumeQueue.mock.calls[0]
      expect(rows.map((r) => r.file)).toEqual(['a.mp3', 'b.mp3', 'c.mp3'])
      expect(options.index).toBe(1)
      expect(toast).toHaveBeenCalledWith(
        'sync.tookOver {"device":"sync.thisDevice"}'
      )
      expect(api.sent.some((m) => m.type === 'sync_state')).toBe(true)
    })

    it('keeps the sound when already on that song', () => {
      sync.start()
      send({ type: 'playback_sync', group: group('a') })
      player.currentTrack.value = { file: 'b.mp3' }
      send({
        type: 'playback_sync',
        group: group('me', ['me', 'c']),
        handover: { from: 'd:a', queue, state },
      })
      expect(player.resumeQueue).not.toHaveBeenCalled()
      expect(sync.role.value).toBe('leader')
    })

    it('a chosen output loads the whole queue and tells nothing', () => {
      sync.start()
      send({ type: 'playback_sync', group: group('a') })
      player.currentTrack.value = { file: 'z.mp3' }
      send({
        type: 'playback_sync',
        group: group('me', ['me', 'c']),
        handover: { from: 'd:a', queue, state, reason: 'output' },
      })
      expect(sync.role.value).toBe('leader')
      const [rows, options] = player.resumeQueue.mock.calls[0]
      // The song after the playing one is there to go on with.
      expect(rows.map((r) => r.file).slice(options.index)).toEqual([
        'b.mp3',
        'c.mp3',
      ])
      expect(options.at).toBeGreaterThanOrEqual(40)
      expect(toast).not.toHaveBeenCalled()
    })

    it('keeps the sound but takes the queue when already on that song', () => {
      sync.start()
      send({ type: 'playback_sync', group: group('a') })
      player.currentTrack.value = { file: 'b.mp3' }
      send({
        type: 'playback_sync',
        group: group('me', ['me', 'c']),
        handover: { from: 'd:a', queue, state, reason: 'claim' },
      })
      expect(player.resumeQueue).not.toHaveBeenCalled()
      const [rows, index] = player.adoptQueue.mock.calls[0]
      expect(rows.map((r) => r.file)).toEqual(['a.mp3', 'b.mp3', 'c.mp3'])
      expect(index).toBe(1)
      expect(toast).not.toHaveBeenCalled()
    })

    it('a departure still says who took over', () => {
      sync.start()
      send({ type: 'playback_sync', group: group('a') })
      player.currentTrack.value = { file: 'z.mp3' }
      send({
        type: 'playback_sync',
        group: group('me', ['me', 'c']),
        handover: { from: 'd:a', queue, state, reason: 'gone' },
      })
      expect(player.resumeQueue).toHaveBeenCalled()
      expect(toast).toHaveBeenCalledWith(
        'sync.tookOver {"device":"sync.thisDevice"}'
      )
    })

    it('a follower just follows the new leader', () => {
      sync.start()
      send({ type: 'playback_sync', group: group('a') })
      sessions.value = [{ id: 'd:b', client: 'Pixel' }]
      send({
        type: 'playback_sync',
        group: group('b', ['b', 'me']),
        handover: { from: 'd:a', queue, state },
      })
      expect(sync.role.value).toBe('follower')
      expect(player.resumeQueue).not.toHaveBeenCalled()
      expect(toast).toHaveBeenCalledWith('sync.tookOver {"device":"Pixel"}')
    })
  })

  describe('silent leader', () => {
    const heard = {
      type: 'sync_state',
      group: 'g1',
      track: trackA,
      position: 30,
      at: 1_000_000,
      playing: true,
      latency: 0,
    }

    it('the successor asks for the lead after 4 s, then every 4 s', () => {
      sync.start()
      // `me` is the first member after the leader.
      send({ type: 'playback_sync', group: group('a', ['a', 'me', 'c']) })
      send(heard)
      vi.advanceTimersByTime(3900)
      expect(api.leadPlaybackSync).not.toHaveBeenCalled()
      vi.advanceTimersByTime(500)
      expect(api.leadPlaybackSync).toHaveBeenCalledWith('d:me')
      expect(api.leadPlaybackSync).toHaveBeenCalledTimes(1)
      vi.advanceTimersByTime(4000)
      expect(api.leadPlaybackSync).toHaveBeenCalledTimes(2)
    })

    it('the others wait, and nobody stops playing', () => {
      sync.start()
      send({ type: 'playback_sync', group: group('a', ['a', 'c', 'me']) })
      send(heard)
      vi.advanceTimersByTime(9000)
      expect(api.leadPlaybackSync).not.toHaveBeenCalled()
      expect(player.pause).not.toHaveBeenCalled()
    })

    it('a leader that spoke again resets the wait', () => {
      sync.start()
      send({ type: 'playback_sync', group: group('a', ['a', 'me', 'c']) })
      send(heard)
      vi.advanceTimersByTime(3000)
      send(heard)
      vi.advanceTimersByTime(3000)
      expect(api.leadPlaybackSync).not.toHaveBeenCalled()
    })
  })

  describe('actions', () => {
    const devices = [
      { id: 'd:me', player: 'me', client: 'This', paused: false, track: {} },
      { id: 'd:ph', player: 'ph', client: 'Pixel', paused: true, track: {} },
    ]

    it('starts a group with this tab leading, leader first', async () => {
      expect(await sync.startGroup([devices[1], devices[0]])).toBe(true)
      expect(api.startPlaybackSync).toHaveBeenCalledWith('d:me', [
        'd:me',
        'd:ph',
      ])
      expect(sync.role.value).toBe('leader')
    })

    it('needs two devices', async () => {
      expect(await sync.startGroup([devices[0]])).toBe(false)
      expect(api.startPlaybackSync).not.toHaveBeenCalled()
    })

    it('toasts when the server refuses', async () => {
      api.startPlaybackSync.mockRejectedValueOnce(new Error('404'))
      expect(await sync.startGroup(devices)).toBe(false)
      expect(toast).toHaveBeenCalledWith('sync.failed', { kind: 'error' })
    })

    it('leaves and stops', async () => {
      await sync.startGroup(devices)
      expect(await sync.leave()).toBe(true)
      expect(api.leavePlaybackSync).toHaveBeenCalledWith('d:me')
      expect(sync.group.value).toBeNull()
      await sync.startGroup(devices)
      expect(await sync.stop()).toBe(true)
      expect(api.stopPlaybackSync).toHaveBeenCalled()
      expect(sync.group.value).toBeNull()
    })

    it('knows its own session from the list', async () => {
      api.getPlaybackSessions.mockResolvedValue({
        data: [{ ...devices[0], current: true }, devices[1]],
      })
      await sync.refreshSelf()
      expect(sync.selfSession.value.id).toBe('d:me')
    })

    it('keeps the delay within 500 ms, on this device', () => {
      sync.setDelay(900)
      expect(sync.userDelayMs.value).toBe(500)
      sync.setDelay(-20)
      expect(sync.userDelayMs.value).toBe(-20)
    })

    it('sends an order meant for a follower to the leader', async () => {
      sync.start()
      send({ type: 'playback_sync', group: group('a', ['a', 'me', 'c']) })
      sessions.value = [
        { id: 'd:a', client: 'Kitchen' },
        { id: 'd:c', client: 'Bedroom' },
      ]
      await sync.drive({ id: 'd:c', client: 'Bedroom' }, 'next')
      expect(api.playbackCommand).toHaveBeenCalledWith('d:a', 'next', {})
      await sync.drive({ id: 'd:z', client: 'Other' }, 'next')
      expect(api.playbackCommand).toHaveBeenLastCalledWith('d:z', 'next', {})
    })

    it('runs it here when this tab leads', async () => {
      await sync.startGroup(devices)
      await sync.drive(devices[1], 'next')
      expect(player.next).toHaveBeenCalled()
      expect(reportNow).toHaveBeenCalledWith('playing')
      expect(api.playbackCommand).not.toHaveBeenCalled()
    })
  })
})
