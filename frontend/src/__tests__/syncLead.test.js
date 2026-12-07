// The device the user touches leads: a follower sends its transport gestures
// to the leader, and starting a song on it takes the lead. Also what keeps a
// group alive across the end of a song.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

const api = vi.hoisted(() => ({
  clientId: 'me',
  listeners: [],
  sent: [],
  getPlaybackSync: vi.fn(),
  getPlaybackSessions: vi.fn(),
  leadPlaybackSync: vi.fn(),
  playbackCommand: vi.fn(() => Promise.resolve({ data: {} })),
  send: vi.fn((m) => {
    api.sent.push(m)
    return true
  }),
  onMessage(fn) {
    api.listeners.push(fn)
    return () => {}
  },
  onOpen: () => () => {},
}))
const audio = vi.hoisted(() => ({
  currentTime: 0,
  duration: 200,
  paused: false,
  ended: false,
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
const toast = vi.hoisted(() => vi.fn())
const account = vi.hoisted(() => ({ inSyncGroup: null, reportNow: vi.fn() }))

vi.mock('/src/model/account', async () => {
  const { ref } = await import('vue')
  account.inSyncGroup = ref(false)
  return { useAccount: () => account }
})
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/player', () => ({ usePlayer: () => player }))
vi.mock('/src/model/ui', () => ({ useUi: () => ({ toast }) }))
vi.mock('/src/i18n', () => ({ t: (key) => key }))

const group = (leader, ids = ['a', 'me', 'c']) => ({
  id: 'g1',
  leader: { id: `d:${leader}`, player: leader },
  members: ids.map((p) => ({ id: `d:${p}`, player: p })),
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

describe('the device the user touches leads', () => {
  let sync
  let delegate

  beforeEach(async () => {
    vi.useFakeTimers()
    vi.setSystemTime(1_000_000)
    // The synchronization reads performance.now(): follow the fake Date.
    vi.stubGlobal('performance', { timeOrigin: 0, now: () => Date.now() })
    vi.resetModules()
    api.listeners.length = 0
    api.sent.length = 0
    for (const fn of Object.values(player)) fn.mockClear?.()
    for (const fn of [api.leadPlaybackSync, api.playbackCommand, toast]) {
      fn.mockClear()
    }
    api.getPlaybackSync.mockResolvedValue({ data: null })
    api.getPlaybackSessions.mockResolvedValue({ data: [] })
    api.leadPlaybackSync.mockImplementation((id) =>
      Promise.resolve({ data: group(id.split(':')[1], ['me', 'a', 'c']) })
    )
    Object.assign(audio, {
      currentTime: 0,
      duration: 200,
      paused: false,
      ended: false,
    })
    player.isPlaying = ref(true)
    player.currentTrack = ref(trackA)
    player.currentIndex = ref(0)
    player.currentTime = ref(0)
    player.playlist = ref([{ ...trackA, artists: ['X'] }])
    sync = (await import('../model/sync.js')).useSync()
    sync.start()
    send({ type: 'playback_sync', group: group('a') })
    delegate = player.setFollowerDelegate.mock.calls.at(-1)[0]
    // The leader is playing: nothing to claim.
    send(state())
    api.playbackCommand.mockClear()
    api.sent.length = 0
  })

  afterEach(() => {
    send({ type: 'playback_sync', group: null })
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('hands the gestures to the delegate only while following', () => {
    expect(delegate).toBeTypeOf('function')
    send({ type: 'playback_sync', group: null })
    expect(player.setFollowerDelegate).toHaveBeenLastCalledWith(null)
  })

  it.each([
    ['play', {}],
    ['pause', {}],
    ['next', {}],
    ['previous', {}],
    ['seek', { position: 42 }],
  ])('sends %s to the leader', (action, extra) => {
    expect(delegate(action, extra)).toBe(true)
    return vi.waitFor(() =>
      expect(api.playbackCommand).toHaveBeenCalledWith('d:a', action, extra)
    )
  })

  it('lets the synchronization own calls through', () => {
    // align() calls the player's own functions while a frame is handled.
    player.currentTrack.value = { file: 'z.mp3' }
    player.resumeQueue.mockImplementation(() => {
      expect(delegate('launch', { name: 'resumeQueue' }, () => {})).toBe(false)
    })
    send(state({ track: { ...trackA, file: 'b.mp3' } }))
    expect(player.resumeQueue).toHaveBeenCalledTimes(1)
    expect(api.leadPlaybackSync).not.toHaveBeenCalled()
  })

  it('sends a started song to the leader as a load, playing it first', async () => {
    const run = vi.fn()
    expect(delegate('launch', { name: 'playList' }, run)).toBe(true)
    expect(run).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(0)
    // The leader is playing: this device doesn't take over.
    expect(api.leadPlaybackSync).not.toHaveBeenCalled()
    expect(api.playbackCommand).toHaveBeenCalledWith(
      'd:a',
      'load',
      expect.objectContaining({
        queue: expect.objectContaining({ index: 0 }),
        position: 0,
      })
    )
    expect(sync.role.value).toBe('follower')
  })

  it('does not follow the old leader back while it loads', async () => {
    let done
    api.playbackCommand.mockImplementationOnce(
      () => new Promise((resolve) => (done = resolve))
    )
    delegate('launch', { name: 'playList' }, () => {
      player.currentTrack.value = { file: 'new.mp3' }
    })
    await vi.advanceTimersByTimeAsync(0)
    send(state())
    vi.advanceTimersByTime(1000)
    expect(player.resumeQueue).not.toHaveBeenCalled()
    done({ data: {} })
  })

  it('a silent member sends a started song to the leader and lets go of the audio', async () => {
    send({
      type: 'playback_sync',
      group: {
        ...group('a'),
        members: [
          { id: 'd:a', player: 'a', output: true },
          { id: 'd:me', player: 'me', output: false },
        ],
      },
    })
    send(state())
    player.releaseAudio.mockClear()
    const run = vi.fn()
    delegate('launch', { name: 'playList' }, run)
    await vi.advanceTimersByTimeAsync(0)
    expect(run).toHaveBeenCalledTimes(1)
    expect(player.releaseAudio).toHaveBeenCalled()
    expect(api.playbackCommand).toHaveBeenCalledWith(
      'd:a',
      'load',
      expect.objectContaining({ position: 0 })
    )
  })

  describe('when the leader is a forgotten device', () => {
    beforeEach(() => {
      send(state({ playing: false, position: 10 }))
      api.leadPlaybackSync.mockImplementation((id) =>
        Promise.resolve({ data: group(id.split(':')[1], ['me', 'a', 'c']) })
      )
    })

    it('claims the lead for a launched song and sounds alone', async () => {
      const run = vi.fn()
      delegate('launch', { name: 'playList' }, run)
      await vi.waitFor(() => expect(sync.role.value).toBe('leader'))
      expect(run).toHaveBeenCalledTimes(1)
      expect(api.leadPlaybackSync).toHaveBeenCalledWith('d:me', { claim: true })
      expect(api.playbackCommand).not.toHaveBeenCalled()
    })

    it('claims the lead for a play, then plays here', async () => {
      expect(delegate('play', {})).toBe(true)
      await vi.waitFor(() => expect(sync.role.value).toBe('leader'))
      expect(player.play).toHaveBeenCalled()
      expect(api.playbackCommand).not.toHaveBeenCalled()
    })

    it('sends to the leader when the claim is refused (409)', async () => {
      api.leadPlaybackSync.mockRejectedValueOnce({ response: { status: 409 } })
      delegate('play', {})
      await vi.advanceTimersByTimeAsync(0)
      expect(api.playbackCommand).toHaveBeenCalledWith('d:a', 'play', {})
      expect(sync.role.value).toBe('follower')
    })
  })

  it('goes on playing here when the group is gone', async () => {
    send(state({ playing: false }))
    api.leadPlaybackSync.mockRejectedValueOnce({ response: { status: 404 } })
    const run = vi.fn()
    delegate('launch', { name: 'playList' }, run)
    await vi.advanceTimersByTimeAsync(0)
    expect(run).toHaveBeenCalled()
    expect(toast).not.toHaveBeenCalled()
  })

  it('the old leader becomes a follower of the new one', () => {
    send({ type: 'playback_sync', group: group('me', ['me', 'a', 'c']) })
    expect(sync.role.value).toBe('leader')
    send({ type: 'playback_sync', group: group('a', ['a', 'me', 'c']) })
    expect(sync.role.value).toBe('follower')
    expect(player.setFollowerDelegate).toHaveBeenLastCalledWith(
      expect.any(Function)
    )
  })

  it('a leader gesture is not delegated', () => {
    send({ type: 'playback_sync', group: group('me', ['me', 'a', 'c']) })
    expect(player.setFollowerDelegate).toHaveBeenLastCalledWith(null)
  })

  it('tells the account it is in a group, so a stop is not sent', () => {
    expect(account.inSyncGroup.value).toBe(true)
    send({ type: 'playback_sync', group: null })
    expect(account.inSyncGroup.value).toBe(false)
  })

  describe('at the end of a song', () => {
    it('waits for the leader instead of restarting the ended song', () => {
      audio.ended = true
      audio.paused = true
      audio.currentTime = 199.9
      send(state({ position: 199.5 }))
      expect(player.play).not.toHaveBeenCalled()
      expect(audio.currentTime).toBe(199.9)
    })

    it('still restarts a song the leader repeats', () => {
      audio.ended = true
      audio.paused = true
      audio.currentTime = 200
      send(state({ position: 0.5 }))
      expect(player.play).toHaveBeenCalled()
    })

    it('loads the next song as the leader announces it', () => {
      audio.ended = true
      audio.paused = true
      const next = { file: 'b.mp3', title: 'B', artist: 'X', duration: 180 }
      send(state({ track: next, position: 0, index: 1 }))
      expect(player.resumeQueue).toHaveBeenCalledTimes(1)
      expect(player.resumeQueue.mock.calls[0][0][0].file).toBe('b.mp3')
      expect(sync.group.value).not.toBeNull()
    })

    it('stays in the group when the leader reaches the end of its queue', () => {
      send(state({ playing: false, position: 200 }))
      expect(sync.group.value?.id).toBe('g1')
      expect(sync.role.value).toBe('follower')
      // Anyone starting something takes over from there.
      const run = vi.fn()
      expect(delegate('launch', { name: 'playList' }, run)).toBe(true)
      expect(run).toHaveBeenCalled()
    })
  })
})
