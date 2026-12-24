import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  QUIZ_DEFAULTS,
  QUIZ_SETTINGS_KEY,
  cleanSettings,
  createQuizKeyHandler,
  drawRounds,
  loadSettings,
  middlePosition,
  roundPhases,
  saveSettings,
} from '../lib/quiz'
import {
  LOCATE_MS,
  MAX_FAILURES,
  STALL_MS,
  createQuizGame,
  takeOverSound,
} from '../model/quiz'

const song = (n, extra = {}) => ({
  file: `${n}.mp3`,
  url: `/downloads/${n}.mp3`,
  title: `Title ${n}`,
  artist: `Artist ${n}`,
  album: `Album ${n}`,
  duration: 200,
  ...extra,
})
const songs = (count) => Array.from({ length: count }, (_, i) => song(i))
// Keeps the playlist's order (each swap is with itself).
const inOrder = () => 0.999999

// ── Fakes ────────────────────────────────────────────────────────────
class FakeAudio {
  constructor() {
    this.paused = true
    this.ended = false
    this.duration = NaN
    this.currentTime = 0
    this.volume = 1
    this.muted = false
    this.plays = 0
    this.listeners = new Map()
    this._src = ''
    this.refuse = null
  }
  set src(value) {
    this._src = value
    this.paused = true
    this.ended = false
    this.duration = NaN
    this.currentTime = 0
  }
  get src() {
    return this._src
  }
  play() {
    this.plays += 1
    if (this.refuse) return Promise.reject(this.refuse)
    this.paused = false
    this.ended = false
    return Promise.resolve()
  }
  pause() {
    this.paused = true
  }
  load() {}
  removeAttribute(name) {
    if (name === 'src') this._src = ''
  }
  addEventListener(type, handler) {
    if (!this.listeners.has(type)) this.listeners.set(type, new Set())
    this.listeners.get(type).add(handler)
  }
  removeEventListener(type, handler) {
    this.listeners.get(type)?.delete(handler)
  }
  emit(type) {
    for (const handler of [...(this.listeners.get(type) || [])]) handler()
  }
  count() {
    return [...this.listeners.values()].reduce((n, set) => n + set.size, 0)
  }
}

function setup(options = {}) {
  let time = 0
  let tick = null
  const elements = []
  const sentinel = {
    release: vi.fn(() => Promise.resolve()),
    addEventListener: () => {},
  }
  const lock = { request: vi.fn(() => Promise.resolve(sentinel)) }
  const doc = {
    visibilityState: 'visible',
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }
  const game = createQuizGame({
    createAudio: () => {
      const element = new FakeAudio()
      elements.push(element)
      return element
    },
    now: () => time,
    timers: {
      setInterval: (fn) => {
        tick = fn
        return 1
      },
      clearInterval: () => {
        tick = null
      },
    },
    wakeLock: () => lock,
    doc,
    rng: inOrder,
    findStart: () => 0,
    ...options,
  })
  return {
    game,
    elements,
    lock,
    sentinel,
    doc,
    get audio() {
      return elements[0]
    },
    ticking: () => tick !== null,
    advance(ms) {
      for (let done = 0; done < ms; done += 50) {
        time += 50
        tick?.()
      }
    },
  }
}

/** The element reports that the song sounds. */
const sounds = (t) => t.audio.emit('playing')
const seconds = (game) => game.state.remaining / 1000
const flush = () => new Promise((resolve) => setTimeout(resolve))

describe('quiz settings', () => {
  it('falls back to the defaults and keeps durations in bounds', () => {
    expect(cleanSettings(null)).toEqual(QUIZ_DEFAULTS)
    expect(
      cleanSettings({
        mode: 'nope',
        count: 12,
        listenSeconds: 999,
        introSeconds: 0,
        thinkSeconds: '7.4',
        revealSeconds: '',
      })
    ).toEqual({
      mode: 'classic',
      count: 10,
      listenSeconds: 60,
      introSeconds: 1,
      thinkSeconds: 7,
      revealSeconds: 10,
      hints: false,
    })
    expect(cleanSettings({ hints: true }).hints).toBe(true)
  })

  it('keeps them in the storage, and survives a broken one', () => {
    const data = new Map()
    const store = {
      getItem: (key) => data.get(key) ?? null,
      setItem: (key, value) => data.set(key, value),
    }
    saveSettings(store, { mode: 'expert', count: 'all', thinkSeconds: 20 })
    expect(loadSettings(store)).toMatchObject({
      mode: 'expert',
      count: 'all',
      thinkSeconds: 20,
    })
    data.set(QUIZ_SETTINGS_KEY, '{')
    expect(loadSettings(store)).toEqual(QUIZ_DEFAULTS)
    expect(loadSettings(null)).toEqual(QUIZ_DEFAULTS)
  })
})

describe('drawing the rounds', () => {
  it('never draws the same artist and title twice, nor a fileless song', () => {
    const tracks = [
      song(1),
      song(2),
      { ...song(1), file: 'other.mp3', album: 'Best of' },
      { ...song(3), file: '' },
      { ...song(4), stream: true },
    ]
    const { rounds, reserve } = drawRounds(tracks, 'all', inOrder)
    expect(rounds.map((t) => t.file)).toEqual(['1.mp3', '2.mp3'])
    expect(reserve).toEqual([])
  })

  it('shuffles, takes the number asked for and keeps the rest', () => {
    const { rounds, reserve } = drawRounds(songs(25), 10, () => 0)
    expect(rounds).toHaveLength(10)
    expect(reserve).toHaveLength(15)
    expect(rounds[0].file).not.toBe('0.mp3')
    expect(new Set([...rounds, ...reserve]).size).toBe(25)
  })
})

describe('the phases of a round', () => {
  it('classic: listen, then the answer over the same playback', () => {
    expect(
      roundPhases('classic', { listenSeconds: 8 }).map((p) => [
        p.id,
        p.seconds,
        p.audio,
        p.revealed,
      ])
    ).toEqual([
      ['listen', 8, 'start', false],
      ['reveal', 10, 'continue', true],
    ])
  })

  it('expert: opening, silence, then the middle with the answer', () => {
    expect(
      roundPhases('expert', {}).map((p) => [p.id, p.seconds, p.audio])
    ).toEqual([
      ['intro', 5, 'start'],
      ['think', 10, 'stop'],
      ['reveal', 10, 'middle'],
    ])
  })

  it('finds the middle from the audio, else from the library', () => {
    expect(middlePosition(100, 80)).toBe(50)
    expect(middlePosition(NaN, 80)).toBe(40)
    expect(middlePosition(Infinity, 80)).toBe(40)
    expect(middlePosition(NaN, 0)).toBe(0)
  })
})

describe('a game', () => {
  let t
  beforeEach(() => {
    t = setup()
  })

  it('counts only while the song sounds', () => {
    t.game.start(songs(3), { listenSeconds: 10 })
    expect(t.audio.plays).toBe(1)
    expect(t.game.state.loading).toBe(true)
    t.advance(4000)
    expect(seconds(t.game)).toBe(10)
    sounds(t)
    t.advance(3000)
    expect(seconds(t.game)).toBe(7)
    t.audio.emit('waiting')
    t.advance(5000)
    expect(seconds(t.game)).toBe(7)
    sounds(t)
    t.advance(2000)
    expect(seconds(t.game)).toBe(5)
  })

  it('plays a classic round: the answer over the same playback', () => {
    t.game.start(songs(3), { listenSeconds: 3, revealSeconds: 3 })
    sounds(t)
    expect(t.game.answer.value).toBeNull()
    t.advance(3000)
    expect(t.game.state.phase).toBe('reveal')
    expect(t.game.answer.value.title).toBe('Title 0')
    expect(t.audio.plays).toBe(1)
    expect(t.audio.paused).toBe(false)
    t.advance(3000)
    expect(t.game.state.index).toBe(1)
    expect(t.game.answer.value).toBeNull()
    expect(t.audio.src).toBe('/downloads/1.mp3')
    expect(t.audio.plays).toBe(2)
    // The next one is fetched ahead, never played.
    expect(t.elements).toHaveLength(2)
    expect(t.elements[1].src).toBe('/downloads/2.mp3')
    expect(t.elements[1].plays).toBe(0)
  })

  it('plays an expert round: opening, silence, then the middle', () => {
    t.game.start(songs(2), {
      mode: 'expert',
      introSeconds: 2,
      thinkSeconds: 3,
      revealSeconds: 3,
    })
    t.audio.duration = 180
    sounds(t)
    t.advance(2000)
    expect(t.game.state.phase).toBe('think')
    expect(t.audio.paused).toBe(true)
    expect(t.audio.currentTime).toBe(90)
    expect(t.game.answer.value).toBeNull()
    // The silence counts down by itself.
    t.advance(3000)
    expect(t.game.state.phase).toBe('reveal')
    expect(t.audio.paused).toBe(false)
    expect(t.audio.currentTime).toBe(90)
    sounds(t)
    t.advance(3000)
    expect(t.game.state.index).toBe(1)
    expect(t.game.state.phase).toBe('intro')
  })

  it('runs the countdown to its end when a short song is over', () => {
    t.game.start(songs(2), { listenSeconds: 10 })
    sounds(t)
    t.advance(2000)
    t.audio.paused = true
    t.audio.ended = true
    t.audio.emit('pause')
    t.audio.emit('ended')
    expect(t.game.state.paused).toBe(false)
    t.advance(8000)
    expect(t.game.state.phase).toBe('reveal')
    t.advance(10000)
    expect(t.game.state.index).toBe(1)
  })

  it('pauses and resumes the sound and the countdown', () => {
    t.game.start(songs(2), {})
    sounds(t)
    t.advance(4000)
    t.game.togglePause()
    expect(t.audio.paused).toBe(true)
    t.advance(30000)
    expect(seconds(t.game)).toBe(6)
    t.game.togglePause()
    expect(t.audio.paused).toBe(false)
    sounds(t)
    t.advance(1000)
    expect(seconds(t.game)).toBe(5)
  })

  it('waits when the system pauses the song', () => {
    t.game.start(songs(2), {})
    sounds(t)
    t.audio.paused = true
    t.audio.emit('pause')
    expect(t.game.state.paused).toBe(true)
  })

  it('skips to the answer, then to the next song', () => {
    t.game.start(songs(2), {})
    sounds(t)
    t.game.skip()
    expect(t.game.state.phase).toBe('reveal')
    expect(t.game.answer.value.title).toBe('Title 0')
    t.game.skip()
    expect(t.game.state.index).toBe(1)
    t.game.skip()
    t.game.skip()
    expect(t.game.state.status).toBe('finished')
    expect(t.game.history.value.map((s) => s.title)).toEqual([
      'Title 0',
      'Title 1',
    ])
    expect(t.game.answer.value).toBeNull()
  })

  it('skips the silence of expert mode into the middle of the song', () => {
    t.game.start(songs(2), { mode: 'expert' })
    sounds(t)
    t.game.skip()
    expect(t.game.state.phase).toBe('reveal')
    // No duration from the audio yet: the library's.
    expect(t.audio.currentTime).toBe(100)
    expect(t.audio.paused).toBe(false)
  })

  it('replaces a song that cannot be played', () => {
    t.game.start(songs(12), { count: 10 })
    t.audio.emit('error')
    expect(t.game.state.status).toBe('playing')
    expect(t.game.state.index).toBe(0)
    expect(t.game.state.total).toBe(10)
    expect(t.audio.src).toBe('/downloads/10.mp3')
  })

  it('gives up a song still loading after 15 s', () => {
    t.game.start(songs(3), {})
    t.advance(STALL_MS - 100)
    expect(t.audio.src).toBe('/downloads/0.mp3')
    t.advance(200)
    expect(t.audio.src).toBe('/downloads/1.mp3')
    expect(t.game.state.total).toBe(2)
  })

  it('stops after several failures in a row instead of looping', () => {
    t.game.start(songs(30), {})
    for (let i = 0; i < MAX_FAILURES; i++) t.audio.emit('error')
    expect(t.game.state.status).toBe('error')
    expect(t.ticking()).toBe(false)
    expect(t.audio.src).toBe('')
    expect(t.audio.count()).toBe(0)
  })

  it('stops with an error when no song of a short list plays', () => {
    t.game.start(songs(1), {})
    t.audio.emit('error')
    expect(t.game.state.status).toBe('error')
  })

  it('keeps counting when the song breaks after the answer', () => {
    t.game.start(songs(2), {})
    sounds(t)
    t.game.skip()
    t.audio.emit('error')
    expect(t.game.state.index).toBe(0)
    t.advance(10000)
    expect(t.game.state.index).toBe(1)
  })

  it('ignores a late event or refusal of an earlier round', async () => {
    t.game.start(songs(3), {})
    const late = [...t.audio.listeners.get('error')][0]
    t.game.skip()
    t.game.skip()
    late()
    expect(t.game.state.index).toBe(1)
    expect(t.audio.src).toBe('/downloads/1.mp3')
  })

  it('waits for a tap when the browser refuses to play', async () => {
    t.game.start(songs(2), {})
    t.audio.refuse = Object.assign(new Error('no'), {
      name: 'NotAllowedError',
    })
    t.game.skip()
    t.game.skip()
    await Promise.resolve()
    expect(t.game.state.blocked).toBe(true)
    expect(t.game.state.paused).toBe(true)
    t.audio.refuse = null
    t.game.resume()
    expect(t.game.state.blocked).toBe(false)
    expect(t.audio.paused).toBe(false)
  })

  it('fades out at the end of the answer, then plays at full volume', () => {
    t.game.start(
      songs(2),
      { listenSeconds: 3, revealSeconds: 5 },
      { volume: 0.8 }
    )
    sounds(t)
    // Nothing fades before the answer is out.
    t.advance(2950)
    expect(t.audio.volume).toBe(0.8)
    t.advance(3050)
    expect(t.audio.volume).toBe(0.8)
    t.advance(1000)
    expect(t.audio.volume).toBeCloseTo(0.2)
    t.advance(950)
    expect(t.audio.volume).toBeLessThan(0.01)
    t.advance(50)
    expect(t.game.state.index).toBe(1)
    expect(t.audio.volume).toBe(0.8)
    // The last song fades too; a replay starts again at the given volume.
    sounds(t)
    t.advance(8000)
    expect(t.game.state.status).toBe('finished')
    t.game.replay()
    expect(t.audio.volume).toBe(0.8)
  })

  it('starts a song where it becomes audible, unheard until then', async () => {
    const found = []
    t = setup({
      findStart: () => new Promise((resolve) => found.push(resolve)),
    })
    t.game.start(songs(3), { listenSeconds: 5, revealSeconds: 3 })
    sounds(t)
    expect(t.audio.muted).toBe(true)
    t.advance(1000)
    expect(t.game.state.loading).toBe(true)
    expect(seconds(t.game)).toBe(5)
    found[0](4.4)
    found[1](7)
    await flush()
    expect(t.audio.currentTime).toBe(4.4)
    expect(t.audio.muted).toBe(false)
    t.advance(1000)
    expect(seconds(t.game)).toBe(4)
    // The next one was looked at ahead: no wait.
    t.game.skip()
    t.game.skip()
    expect(t.audio.src).toBe('/downloads/1.mp3')
    expect(t.audio.currentTime).toBe(7)
    expect(t.audio.muted).toBe(false)
  })

  it('plays from the beginning when the start takes too long', async () => {
    let found
    t = setup({ findStart: () => new Promise((resolve) => (found = resolve)) })
    t.game.start(songs(1), { listenSeconds: 5 })
    sounds(t)
    t.advance(LOCATE_MS + 1000)
    expect(t.audio.muted).toBe(false)
    expect(seconds(t.game)).toBe(4)
    found(9)
    await flush()
    expect(t.audio.currentTime).toBe(0)
  })

  it('is heard when the answer is asked for while looking', () => {
    t = setup({ findStart: () => new Promise(() => {}) })
    t.game.start(songs(1), { mode: 'expert' }, { volume: 1 })
    sounds(t)
    t.game.skip()
    expect(t.game.state.phase).toBe('reveal')
    expect(t.audio.muted).toBe(false)
  })

  it('gives the title from 25% of the listening, the artist from 50%', () => {
    t.game.start(songs(2), { listenSeconds: 10, hints: true })
    sounds(t)
    const { titleHint, artistHint } = t.game
    t.advance(2400)
    expect(titleHint.value).toBeNull()
    t.advance(1600)
    expect(titleHint.value.text).toBe('Title 0')
    expect(titleHint.value.progress).toBeCloseTo(0.2)
    expect(artistHint.value).toBeNull()
    t.advance(3500)
    expect(titleHint.value.progress).toBeCloseTo(2 / 3)
    expect(artistHint.value.progress).toBeCloseTo(0.5)
    t.game.pause()
    t.advance(3000)
    expect(artistHint.value.progress).toBeCloseTo(0.5)
    t.game.skip()
    expect(titleHint.value).toBeNull()
    // The next song starts without any.
    t.game.skip()
    expect(titleHint.value).toBeNull()
  })

  it('gives no hint unless asked, nor in expert mode', () => {
    for (const options of [{}, { mode: 'expert', hints: true }]) {
      t.game.start(songs(1), options)
      sounds(t)
      t.advance(4900)
      t.advance(4900)
      expect(t.game.titleHint.value).toBeNull()
      expect(t.game.artistHint.value).toBeNull()
    }
  })

  it('shows the songs played when left midway, then closes', () => {
    t.game.start(songs(3), {})
    sounds(t)
    t.game.skip()
    t.game.skip()
    expect(t.game.leave()).toBe(false)
    expect(t.game.state.status).toBe('finished')
    expect(t.game.history.value.map((s) => s.title)).toEqual(['Title 0'])
    expect(t.audio.paused).toBe(true)
    expect(t.ticking()).toBe(false)
    expect(t.game.leave()).toBe(true)
    expect(t.game.state.status).toBe('idle')
  })

  it('plays the songs of the list one at a time, without leaving it', () => {
    t.game.start(songs(2), {}, { volume: 0.6 })
    for (let i = 0; i < 4; i++) t.game.skip()
    const { state, listen } = t.game
    expect(state.status).toBe('finished')
    listen(1)
    expect(t.audio.src).toBe('/downloads/1.mp3')
    expect(t.audio.paused).toBe(false)
    expect(t.audio.volume).toBe(0.6)
    expect([state.listening, state.sounding]).toEqual([1, true])
    // Again: pause, then on from the same place.
    t.audio.currentTime = 42
    listen(1)
    expect(t.audio.paused).toBe(true)
    expect(state.sounding).toBe(false)
    t.game.togglePause()
    expect(t.audio.paused).toBe(false)
    expect(t.audio.currentTime).toBe(42)
    listen(0)
    expect(t.audio.src).toBe('/downloads/0.mp3')
    expect(state.listening).toBe(0)
    t.audio.emit('ended')
    expect(state.listening).toBe(-1)
    expect(state.status).toBe('finished')
    listen(0)
    expect(t.game.leave()).toBe(true)
    expect(t.audio.paused).toBe(true)
    expect(state.sounding).toBe(false)
  })

  it('closes at once when left before any answer', () => {
    t.game.start(songs(3), {})
    expect(t.game.leave()).toBe(true)
    expect(t.game.state.status).toBe('idle')
  })

  it('takes the volume and the mute given', () => {
    t.game.start(songs(2), {}, { volume: 0.3, muted: true })
    expect(t.audio.volume).toBe(0.3)
    expect(t.audio.muted).toBe(true)
    t.game.setMuted(false)
    expect(t.audio.muted).toBe(false)
  })

  it('cleans everything up on quit', async () => {
    t.game.start(songs(3), {})
    await Promise.resolve()
    expect(t.lock.request).toHaveBeenCalledWith('screen')
    t.game.quit()
    expect(t.game.state.status).toBe('idle')
    expect(t.ticking()).toBe(false)
    expect(t.audio.paused).toBe(true)
    expect(t.audio.src).toBe('')
    expect(t.elements[1].src).toBe('')
    expect(t.audio.count()).toBe(0)
    expect(t.sentinel.release).toHaveBeenCalled()
    expect(t.doc.removeEventListener).toHaveBeenCalledWith(
      'visibilitychange',
      expect.any(Function)
    )
  })

  it('releases a wake lock granted after the game was left', async () => {
    t.game.start(songs(3), {})
    t.game.quit()
    await Promise.resolve()
    await Promise.resolve()
    expect(t.sentinel.release).toHaveBeenCalled()
  })

  it('draws again on replay, on the same element', () => {
    t.game.start(songs(1), {})
    t.game.skip()
    t.game.skip()
    expect(t.game.state.status).toBe('finished')
    t.game.replay()
    expect(t.game.state.status).toBe('playing')
    expect(t.game.history.value).toEqual([])
    expect(t.elements).toHaveLength(1)
  })

  it('does not start without a song to play', () => {
    expect(t.game.start([], {})).toBe(false)
    expect(t.game.state.status).toBe('idle')
    expect(t.elements).toHaveLength(0)
  })
})

describe('taking the speakers over', () => {
  function fakes() {
    const element = { muted: false }
    const player = {
      pause: vi.fn(),
      getAudio: () => element,
      isMuted: { value: false },
      refreshMediaSession: vi.fn(),
    }
    const handlers = new Map()
    const session = {
      metadata: { title: 'A song' },
      setActionHandler: (action, handler) => handlers.set(action, handler),
    }
    class Metadata {
      constructor(data) {
        Object.assign(this, data)
      }
    }
    const game = { pause: () => {}, resume: () => {}, skip: () => {} }
    return { element, player, session, handlers, Metadata, game }
  }

  it('pauses the player and names only the quiz to the system', () => {
    const f = fakes()
    const sound = takeOverSound({ ...f, title: 'Music quiz' })
    expect(f.player.pause).toHaveBeenCalledOnce()
    expect(f.element.muted).toBe(false)
    expect(f.session.metadata).toEqual({
      title: 'Music quiz',
      artist: 'Downtify',
    })
    expect(f.handlers.get('pause')).toBe(f.game.pause)
    expect(f.handlers.get('seekto')).toBeNull()
    sound.restore()
    expect(f.handlers.get('pause')).toBeNull()
    expect(f.player.refreshMediaSession).toHaveBeenCalledOnce()
  })

  it('only mutes this tab in a group, so no other device is paused', () => {
    const f = fakes()
    const sound = takeOverSound({ ...f, title: 'Quiz', inGroup: () => true })
    expect(f.player.pause).not.toHaveBeenCalled()
    expect(f.element.muted).toBe(true)
    sound.restore()
    expect(f.element.muted).toBe(false)
  })
})

describe('the keyboard', () => {
  function press(key, extra = {}) {
    const actions = { togglePause: vi.fn(), skip: vi.fn(), quit: vi.fn() }
    const event = {
      key,
      target: { tagName: 'DIV' },
      preventDefault: vi.fn(),
      stopPropagation: vi.fn(),
      ...extra,
    }
    createQuizKeyHandler(actions)(event)
    return { actions, event }
  }

  it('pauses, skips and quits', () => {
    expect(press(' ').actions.togglePause).toHaveBeenCalledOnce()
    expect(press('ArrowRight').actions.skip).toHaveBeenCalledOnce()
    expect(press('Escape').actions.quit).toHaveBeenCalledOnce()
  })

  it('keeps every other key from the player', () => {
    for (const key of ['m', 's', 'ArrowUp', 'g', '?', ' ', 'Escape']) {
      expect(press(key).event.stopPropagation).toHaveBeenCalled()
    }
  })

  it('leaves Space to a focused button', () => {
    const { actions, event } = press(' ', { target: { tagName: 'BUTTON' } })
    expect(actions.togglePause).not.toHaveBeenCalled()
    expect(event.preventDefault).not.toHaveBeenCalled()
  })
})
