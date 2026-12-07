// The real player and the real playback reports around a synchronized group:
// a member never reports `stopped` when its player empties (the end of a
// song), only when the page closes, and a follower's gestures go to its
// delegate instead of the audio.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick, ref } from 'vue'

vi.mock('/src/model/streamResolve', () => ({
  resolveTrackUrl: vi.fn(),
  warmServerCache: vi.fn(),
}))
vi.mock('/src/model/api', () => ({
  default: {
    clientId: 'me',
    reportPlayback: vi.fn(() => Promise.resolve()),
    getMe: vi.fn(),
    setPreferences: vi.fn(),
  },
}))
vi.mock('/src/model/auth', () => ({ useAuth: () => ({ user: ref(null) }) }))
vi.mock('/src/model/theme', () => ({
  useTheme: () => ({ mode: ref('system'), setMode: vi.fn() }),
}))
vi.mock('/src/i18n', () => ({
  currentLocale: ref('en'),
  setLocale: vi.fn(),
  t: (key) => key,
}))

const audios = vi.hoisted(() => ({ list: [] }))

function stubAudio() {
  const handlers = {}
  const audio = {
    src: '',
    currentTime: 0,
    duration: 0,
    volume: 1,
    playbackRate: 1,
    buffered: { length: 0, end: () => 0 },
    play: vi.fn(() => Promise.resolve()),
    pause: vi.fn(),
    removeAttribute: vi.fn(),
    addEventListener: vi.fn((event, fn) => {
      handlers[event] = fn
    }),
    fire: (event) => handlers[event]?.(),
  }
  audios.list.push(audio)
  return audio
}

const lib = (title) => ({
  file: `${title}.mp3`,
  title,
  artist: 'Artist',
  url: `/downloads/${title}.mp3`,
})

describe('a group member and the playback reports', () => {
  let player
  let account
  let api
  let pagehide

  const reports = () => api.reportPlayback.mock.calls.map(([r]) => r)

  beforeEach(async () => {
    vi.resetModules()
    audios.list.length = 0
    const listeners = {}
    globalThis.window = {
      innerWidth: 1280,
      addEventListener: (event, fn) => {
        listeners[event] = fn
      },
      location: { protocol: 'http:', hostname: 'localhost', port: '' },
    }
    pagehide = () => listeners.pagehide?.()
    globalThis.localStorage = {
      getItem: () => null,
      setItem: () => {},
      removeItem: () => {},
    }
    globalThis.Audio = function () {
      return stubAudio()
    }
    api = (await import('../model/api.js')).default
    api.reportPlayback.mockClear()
    player = (await import('../model/player.js')).usePlayer()
    account = (await import('../model/account.js')).useAccount()
    account.startPlaybackReports()
    player.resumeQueue([lib('A')], { index: 0, at: 0 })
    await nextTick()
  })

  it('reports stopped when a lone player empties (unchanged)', async () => {
    player.stop()
    await nextTick()
    expect(reports().at(-1)).toMatchObject({ state: 'stopped' })
  })

  it('does not report stopped when a member of a group empties', async () => {
    account.inSyncGroup.value = true
    api.reportPlayback.mockClear()
    player.stop()
    await nextTick()
    expect(reports().filter((r) => r.state === 'stopped')).toEqual([])
  })

  it('still reports stopped when a member closes the page', async () => {
    account.inSyncGroup.value = true
    api.reportPlayback.mockClear()
    pagehide()
    expect(reports().at(-1)).toMatchObject({ state: 'stopped' })
  })

  it('keeps a member reporting the next song after the empty moment', async () => {
    account.inSyncGroup.value = true
    player.stop()
    await nextTick()
    api.reportPlayback.mockClear()
    player.resumeQueue([lib('B')], { index: 0, at: 0 })
    audios.list[0].fire('play')
    await nextTick()
    expect(reports().at(-1)).toMatchObject({
      state: 'playing',
      track: { file: 'B.mp3' },
    })
  })

  describe('the follower delegate', () => {
    it('takes the user gestures instead of the audio', () => {
      const delegate = vi.fn(() => true)
      player.setFollowerDelegate(delegate)
      const audio = audios.list[0]
      audio.pause.mockClear()
      player.pause()
      player.play()
      player.next()
      player.prev()
      player.seek(12)
      player.toggle()
      expect(audio.pause).not.toHaveBeenCalled()
      expect(delegate.mock.calls.map(([action]) => action)).toEqual([
        'pause',
        'play',
        'next',
        'previous',
        'seek',
        'play',
      ])
      expect(delegate.mock.calls[4][1]).toEqual({ position: 0 })
    })

    it('hands a started queue over, to run once this tab leads', () => {
      const delegate = vi.fn((action, extra, run) => {
        run()
        return true
      })
      player.setFollowerDelegate(delegate)
      player.playList([lib('C'), lib('D')])
      expect(delegate).toHaveBeenCalledWith(
        'launch',
        { name: 'playList' },
        expect.any(Function)
      )
      expect(player.currentTrack.value.file).toBe('C.mp3')
      expect(player.playlist.value).toHaveLength(2)
    })

    it('lets everything through when the delegate declines or is gone', () => {
      player.setFollowerDelegate(() => false)
      player.playList([lib('C')])
      expect(player.currentTrack.value.file).toBe('C.mp3')
      player.setFollowerDelegate(null)
      const audio = audios.list[0]
      audio.pause.mockClear()
      player.pause()
      expect(audio.pause).toHaveBeenCalled()
    })
  })
})
