import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

const api = vi.hoisted(() => ({
  clientId: 'tab-1',
  listeners: [],
  getPlaybackSessions: vi.fn(),
  transferPlayback: vi.fn(() => Promise.resolve({ data: { ok: true } })),
  playbackCommand: vi.fn(() => Promise.resolve({ data: { ok: true } })),
  onMessage(fn) {
    api.listeners.push(fn)
    return () => {}
  },
}))
const player = vi.hoisted(() => ({
  resumeQueue: vi.fn(),
  pause: vi.fn(),
  play: vi.fn(),
  next: vi.fn(),
  prev: vi.fn(),
  seek: vi.fn(),
  setVolume: vi.fn(),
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
    for (const fn of [
      player.pause,
      player.play,
      player.next,
      player.prev,
      player.seek,
      player.setVolume,
      api.playbackCommand,
      reportNow,
    ])
      fn.mockClear()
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
    expect(handoff.sessions.value.map((s) => s.paused)).toEqual([true])
  })

  it('says so when there is nothing it can play', () => {
    const appOnly = { ...phone, track: { track_id: 'x' }, queue: null }
    expect(handoff.continueFrom(appOnly)).toBe(false)
    expect(player.resumeQueue).not.toHaveBeenCalled()
    expect(toast).toHaveBeenCalledWith('handoff.failed', { kind: 'error' })
  })

  it('applies a volume order sent to this tab, and only to this tab', () => {
    handoff.start()
    const order = (data) => {
      for (const fn of api.listeners)
        fn({ type: 'playback_command', action: 'volume', ...data })
    }
    order({ player: 'tab-1', level: 0.35 })
    expect(player.setVolume).toHaveBeenCalledWith(0.35)
    order({ player: 'tab-1', level: 0 })
    expect(player.setVolume).toHaveBeenLastCalledWith(0)
    player.setVolume.mockClear()
    order({ player: 'other', level: 0.5 })
    order({ player: 'tab-1', level: 1.5 })
    order({ player: 'tab-1', level: 'loud' })
    order({ player: 'tab-1' })
    expect(player.setVolume).not.toHaveBeenCalled()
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

  const send = (frame) => {
    for (const fn of api.listeners) fn(frame)
  }

  it('follows playback_state frames without waiting for the poll', async () => {
    handoff.start()
    await vi.waitFor(() => expect(handoff.sessions.value).toHaveLength(1))
    send({
      type: 'playback_state',
      session: {
        id: 'dev:app',
        player: 'app',
        client: 'Pixel 8',
        paused: true,
      },
    })
    expect(handoff.sessions.value[0].paused).toBe(true)
    expect(handoff.sessions.value[0].queue).toEqual(phone.queue)
    send({ type: 'playback_state', id: 'dev:app', stopped: true })
    expect(handoff.sessions.value).toEqual([])
  })

  describe('orders received', () => {
    const order = (action, extra = {}) => ({
      type: 'playback_command',
      id: 'dev:tab-1',
      player: 'tab-1',
      from: 'Pixel 8',
      action,
      ...extra,
    })

    it.each([
      ['play', () => player.play, 'playing'],
      ['pause', () => player.pause, 'paused'],
      ['next', () => player.next, 'playing'],
      ['previous', () => player.prev, 'playing'],
    ])('%s runs the player and reports at once', (action, fn, state) => {
      handoff.start()
      send(order(action))
      expect(fn()).toHaveBeenCalledTimes(1)
      expect(reportNow).toHaveBeenCalledWith(state)
    })

    it('seeks to the position', () => {
      handoff.start()
      send(order('seek', { position: 61.5 }))
      expect(player.seek).toHaveBeenCalledWith(61.5)
      expect(reportNow).toHaveBeenCalled()
    })

    it('loads the queue at its index and position', () => {
      handoff.start()
      send(
        order('load', {
          position: 12,
          queue: {
            items: [{ track_id: 'x' }, { file: 'a.mp3' }, { file: 'b.mp3' }],
            index: 2,
          },
        })
      )
      const [rows, options] = player.resumeQueue.mock.calls[0]
      expect(rows.map((row) => row.file)).toEqual(['a.mp3', 'b.mp3'])
      expect(options).toEqual({ index: 1, at: 12 })
      expect(toast).toHaveBeenCalledWith(
        'handoff.playingFrom {"device":"Pixel 8"}'
      )
      expect(reportNow).toHaveBeenCalledWith('playing')
    })

    it('ignores orders for another player', () => {
      handoff.start()
      send(order('pause', { player: 'other' }))
      expect(player.pause).not.toHaveBeenCalled()
      expect(reportNow).not.toHaveBeenCalled()
    })
  })

  describe('driving another player', () => {
    it('sends the order', async () => {
      expect(await handoff.command(phone, 'next')).toBe(true)
      expect(api.playbackCommand).toHaveBeenCalledWith('dev:app', 'next', {})
    })

    it('toasts an error when the order fails', async () => {
      api.playbackCommand.mockRejectedValueOnce(new Error('404'))
      expect(await handoff.command(phone, 'pause')).toBe(false)
      expect(toast).toHaveBeenCalledWith(
        'handoff.commandFailed {"device":"Pixel 8"}',
        {
          kind: 'error',
        }
      )
    })

    it('sends this tab queue there, then pauses here', async () => {
      player.playlist = ref([{ file: 'a.mp3', title: 'A' }])
      player.currentIndex = ref(0)
      player.currentTime = ref(30)
      expect(handoff.canListenElsewhere()).toBe(true)
      expect(await handoff.listenThere(phone)).toBe(true)
      const [id, action, extra] = api.playbackCommand.mock.calls[0]
      expect([id, action]).toEqual(['dev:app', 'load'])
      expect(extra.position).toBe(30)
      expect(extra.queue.items[0].file).toBe('a.mp3')
      expect(player.pause).toHaveBeenCalled()
    })

    it('keeps playing here when the order fails', async () => {
      player.playlist = ref([{ file: 'a.mp3' }])
      player.currentIndex = ref(0)
      player.currentTime = ref(0)
      api.playbackCommand.mockRejectedValueOnce(new Error('404'))
      expect(await handoff.listenThere(phone)).toBe(false)
      expect(player.pause).not.toHaveBeenCalled()
    })

    it('has nothing to send without a library song', () => {
      player.playlist = ref([{ stream: true }])
      player.currentIndex = ref(0)
      expect(handoff.canListenElsewhere()).toBe(false)
    })
  })
})
