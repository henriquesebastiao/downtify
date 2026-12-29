import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('/src/model/api', () => ({
  default: {
    getTrackLoudness: vi.fn(async () => ({ data: { state: 'unanalysed' } })),
  },
}))
vi.mock('/src/model/streamResolve', () => ({
  resolveTrackUrl: vi.fn(),
  warmServerCache: vi.fn(),
}))
const resumeEqualizer = vi.hoisted(() => vi.fn())
vi.mock('/src/model/equalizer', () => ({
  attachEqualizer: vi.fn(),
  resumeEqualizer,
  fadeInput: (deck) => deck.input,
}))

const decks = []
class Deck extends EventTarget {
  duration = 100
  currentTime = 0
  seekable = { length: 1 }
  paused = true
  input = {
    context: { currentTime: 0 },
    gain: {
      cancelScheduledValues: vi.fn(),
      setValueAtTime: vi.fn(),
      linearRampToValueAtTime: vi.fn(),
    },
  }
  constructor() {
    super()
    decks.push(this)
  }
  async play() {
    this.lastStart = { muted: this.muted, src: this.src }
    this.paused = false
    this.dispatchEvent(new Event('play'))
  }
  pause() {
    if (this.paused) return
    this.paused = true
    this.dispatchEvent(new Event('pause'))
  }
  load() {}
  removeAttribute() {
    this.src = ''
  }
  tick(at) {
    this.currentTime = at
    this.dispatchEvent(new Event('timeupdate'))
  }
}

describe('automatic library crossfade', () => {
  let player, prefs
  beforeEach(async () => {
    vi.resetModules()
    vi.stubGlobal('Audio', Deck)
    vi.stubGlobal('localStorage', {
      getItem: () => null,
      setItem: vi.fn(),
      removeItem: vi.fn(),
    })
    player = (await import('../model/player')).usePlayer()
    prefs = (await import('../model/playerPrefs')).usePlayerPrefs()
    player.playList(['a.mp3', 'b.mp3', 'c.mp3'])
  })
  afterEach(() => {
    player.stop()
    decks.length = 0
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  async function enable() {
    prefs.crossfade.value = 4
    await Promise.resolve()
  }

  function lockScreen(userAgent = 'iPhone') {
    const actions = {}
    const session = {
      setPositionState: vi.fn(),
      setActionHandler: (action, handler) => (actions[action] = handler),
    }
    vi.stubGlobal('navigator', { mediaSession: session, userAgent })
    player.playList(['first.mp3', 'second.mp3', 'third.mp3'])
    decks[0].dispatchEvent(new Event('loadedmetadata'))
    return { actions, session }
  }

  it('publishes the seek action once the song has a usable timeline', async () => {
    const { actions, session } = lockScreen('desktop')
    await Promise.resolve()
    actions.nexttrack()
    await Promise.resolve()
    expect(actions.seekto).toBeNull()
    const order = []
    session.setPositionState.mockImplementation(() => order.push('position'))
    session.setActionHandler = (action, handler) => {
      actions[action] = handler
      order.push(action)
    }
    decks[0].dispatchEvent(new Event('loadedmetadata'))
    await Promise.resolve()
    expect(order).toEqual(['position', 'seekto'])
    actions.seekto({ seekTime: 56 })
    expect(decks[0].currentTime).toBe(56)
  })

  it('adds iOS seeking when the active song advances into a seekable range', async () => {
    const { actions, session } = lockScreen()
    const deck = decks[0]
    // WebKit can cache an unavailable command until the action set changes.
    let enabled = false
    const register = session.setActionHandler
    session.setActionHandler = vi.fn((action, handler) => {
      if (action === 'seekto' && !!actions[action] !== !!handler)
        enabled = !!handler && deck.currentTime > 0 && deck.seekable.length > 0
      register(action, handler)
    })
    await Promise.resolve()
    expect(actions.seekto).toBeNull()
    expect(actions.nexttrack).toBeTypeOf('function')
    deck.tick(0)
    deck.seekable.length = 0
    deck.tick(0.1)
    expect(actions.seekto).toBeNull()
    deck.seekable.length = 1
    deck.tick(0.4)
    await Promise.resolve()
    expect(enabled).toBe(true)
    session.setActionHandler.mockClear()
    deck.tick(1)
    await Promise.resolve()
    expect(session.setActionHandler).not.toHaveBeenCalled()
    actions.seekto({ seekTime: 53.5 })
    expect(deck.currentTime).toBe(53.5)
    actions.nexttrack()
    await Promise.resolve()
    expect(actions.seekto).toBeNull()
    deck.dispatchEvent(new Event('loadedmetadata'))
    await Promise.resolve()
    expect(actions.seekto).toBeNull()
    deck.tick(0.2)
    await Promise.resolve()
    expect(enabled).toBe(true)
  })

  it('lets the lock screen scrub and skip the active deck after a fade', async () => {
    const { actions, session } = lockScreen()
    await enable()
    expect(session.setPositionState).toHaveBeenLastCalledWith()
    expect(actions.seekforward).toBeNull()
    expect(actions.stop).toBeNull()
    decks[0].tick(97)
    await Promise.resolve()
    await Promise.resolve()
    expect(session.setPositionState).toHaveBeenLastCalledWith({
      duration: 100,
      position: 0,
      playbackRate: 1,
    })
    decks[1].tick(0.5)
    await Promise.resolve()
    actions.seekto({ seekTime: 71.5 })
    expect(decks[1].currentTime).toBe(71.5)
    expect(decks[0].paused).toBe(true)
    expect(session.setPositionState).toHaveBeenLastCalledWith()
    actions.nexttrack()
    await Promise.resolve()
    expect(player.currentTrack.value.file).toBe('third.mp3')
    // Writing it, even once, takes the seek command away from the song.
    expect(session).not.toHaveProperty('playbackState')
  })

  it('keeps a paused seek paused and clears the timeline on stop', async () => {
    const { actions, session } = lockScreen('desktop')
    await Promise.resolve()
    expect(actions.stop).toBeTypeOf('function')
    actions.pause()
    await Promise.resolve()
    actions.seekto({ seekTime: 83 })
    decks[0].dispatchEvent(new Event('seeked'))
    expect(session.playbackState).toBe('paused')
    expect(session.setPositionState).toHaveBeenLastCalledWith({
      duration: 100,
      position: 83,
      playbackRate: 1,
    })
    actions.seekto({})
    expect(decks[0].currentTime).toBe(83)
    actions.seekto({ seekTime: 0 })
    expect(decks[0].currentTime).toBe(0)
    player.stop()
    await Promise.resolve()
    expect(session.setPositionState).toHaveBeenLastCalledWith()
    expect(session.playbackState).toBe('none')
  })

  it('fetches a missing loudness profile after Play next and fades on a later tick', async () => {
    await enable()
    prefs.normalizeVolume.value = true
    player.playNext(['later.mp3'])
    decks[0].tick(96)
    expect(decks).toHaveLength(1)
    await new Promise((resolve) => setTimeout(resolve, 0))
    decks[0].tick(97)
    await Promise.resolve()
    expect(player.currentTrack.value.file).toBe('later.mp3')
    expect(decks[0].paused).toBe(false)
  })

  it('starts off and keeps both decks under transport and volume control', async () => {
    const first = decks[0]
    first.tick(97)
    expect(decks).toHaveLength(1)
    await enable()
    first.tick(97)
    await Promise.resolve()
    const second = decks[1]
    expect(player.getAudio()).toBe(second)
    expect(first.paused).toBe(false)
    expect(second.input.gain.linearRampToValueAtTime).toHaveBeenLastCalledWith(
      1,
      3
    )
    expect(
      first.input.gain.linearRampToValueAtTime.mock.lastCall[0]
    ).toBeCloseTo(0)
    player.setVolume(0.3)
    player.toggleMute()
    for (const deck of decks) {
      expect(deck.volume).toBe(0.3)
      expect(deck.muted).toBe(true)
    }
    first.dispatchEvent(new Event('ended'))
    expect(player.currentIndex.value).toBe(1)
    expect(first.src).toBe('')
    second.tick(96)
    await Promise.resolve()
    expect(player.getAudio()).toBe(first)
    player.pause()
    expect(decks.every((deck) => deck.paused)).toBe(true)
  })

  it.each([
    ['repeat one', (p) => p.setRepeat('one')],
    ['sleep after track', (p) => p.setSleepTimer('track')],
    ['sync leader', (p) => p.setRateOverride(1)],
    ['follower', (p) => p.setFollowing(true)],
    [
      'podcast',
      (p) => {
        p.playlist.value[1].podcastEpisodeId = 23
      },
    ],
    [
      'stream',
      (p) => {
        p.playlist.value[1].stream = true
      },
    ],
    ['last track', (p) => p.clearUpcoming()],
  ])('does not overlap for %s', async (_, setup) => {
    await enable()
    setup(player)
    decks[0].tick(97)
    expect(decks).toHaveLength(1)
  })

  it('uses the shuffled queue and skips tracks too short to overlap', async () => {
    await enable()
    player.setShuffle(true)
    const next = player.upcoming.value[0]
    decks[0].duration = 6
    decks[0].tick(4)
    expect(decks).toHaveLength(1)
    decks[0].duration = 100
    decks[0].tick(97)
    await Promise.resolve()
    expect(player.currentTrack.value.file).toBe(next.track.file)
  })

  it('primes the spare on a gesture when WebKit requires per-element activation', async () => {
    const audioSession = { type: 'auto' }
    const userActivation = { isActive: true }
    vi.stubGlobal('navigator', { audioSession, userActivation })
    await enable()
    expect(audioSession.type).toBe('playback')
    expect(decks[1].lastStart).toEqual({
      muted: true,
      src: expect.stringMatching(/^data:audio/),
    })
    expect(decks[1].paused).toBe(true)
    expect(decks[1].src).toBe('')
    userActivation.isActive = false
    decks[0].tick(97)
    await Promise.resolve()
    expect(player.getAudio()).toBe(decks[1])
    expect(decks[1].src).toContain('b.mp3')
    expect(decks[1].muted).toBe(false)
  })

  it('retries a rejected spare unlock on the next play gesture', async () => {
    vi.stubGlobal('navigator', {
      audioSession: { type: 'auto' },
      userActivation: { isActive: true },
    })
    vi.spyOn(Deck.prototype, 'play').mockRejectedValueOnce(new Error('blocked'))
    await enable()
    expect(decks[1].src).toBe('')
    player.pause()
    player.play()
    await Promise.resolve()
    expect(decks[2].lastStart.muted).toBe(true)
    expect(decks[2].paused).toBe(true)
    expect(decks[0].paused).toBe(false)
  })

  it('mutes only the deck that is not in use', async () => {
    const { actions } = lockScreen()
    await enable()
    decks[0].tick(97)
    await Promise.resolve()
    expect(decks.map((deck) => deck.muted)).toEqual([false, false])
    player.toggleMute()
    expect(decks.map((deck) => deck.muted)).toEqual([true, true])
    player.toggleMute()
    decks[0].dispatchEvent(new Event('ended'))
    // WebKit offers an unloaded deck as the playing song unless it is muted.
    expect(decks.map((deck) => deck.muted)).toEqual([true, false])
    player.toggleMute()
    player.toggleMute()
    expect(decks.map((deck) => deck.muted)).toEqual([true, false])
    actions.seekto({ seekTime: 74 })
    expect(decks[1].currentTime).toBe(74)
    decks[1].tick(97)
    await Promise.resolve()
    expect(player.getAudio()).toBe(decks[0])
    expect(decks[0].muted).toBe(false)
  })

  it('starts the song after a sleeping equalizer on iOS', async () => {
    const { actions } = lockScreen()
    await Promise.resolve()
    const wakeUp = async (action) => {
      let awake
      resumeEqualizer.mockReturnValueOnce(new Promise((done) => (awake = done)))
      actions.pause()
      actions.play()
      expect(decks[0].paused).toBe(true)
      action?.()
      awake()
      await new Promise((done) => setTimeout(done))
      return !decks[0].paused
    }
    expect(await wakeUp()).toBe(true)
    // Paused again meanwhile: it stays paused.
    expect(await wakeUp(actions.pause)).toBe(false)
    // It never wakes up, for example during a call: play anyway.
    vi.useFakeTimers()
    resumeEqualizer.mockReturnValueOnce(new Promise(() => {}))
    actions.play()
    await vi.advanceTimersByTimeAsync(500)
    vi.useRealTimers()
    expect(decks[0].paused).toBe(false)
  })

  it('allows silent remote controls and ends the overlap when another output joins', async () => {
    await enable()
    player.setRateOverride(1)
    player.setSoleOutput(true)
    decks[0].tick(97)
    await Promise.resolve()
    expect(player.getAudio()).toBe(decks[1])
    player.setSoleOutput(false)
    expect(decks[0].paused).toBe(true)
    expect(decks[1].paused).toBe(false)
    decks[1].tick(97)
    await Promise.resolve()
    expect(player.currentIndex.value).toBe(1)
  })

  it('keeps the normal end transition when autoplay is denied', async () => {
    await enable()
    vi.spyOn(Deck.prototype, 'play').mockRejectedValueOnce(new Error('blocked'))
    decks[0].tick(97)
    await Promise.resolve()
    expect(player.currentIndex.value).toBe(0)
    expect(decks[0].paused).toBe(false)
    decks[0].dispatchEvent(new Event('ended'))
    expect(player.currentIndex.value).toBe(1)
    expect(player.getAudio()).toBe(decks[0])
  })

  it.each(['pause', 'seek', 'next', 'removeAt'])(
    'discards a late start after %s',
    async (action) => {
      await enable()
      decks[0].tick(97)
      player[action](1)
      await Promise.resolve()
      expect(player.getAudio()).toBe(decks[0])
      expect(decks[1].paused).toBe(true)
      expect(decks[1].src).toBe('')
    }
  )
})
