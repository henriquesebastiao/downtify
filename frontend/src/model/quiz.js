// A quiz game: its rounds, the countdown and an audio element of its own.
// The player's element and queue are never used (see takeOverSound).
import { computed, reactive, ref, shallowRef } from 'vue'

import {
  HINT_ARTIST_AT,
  HINT_TITLE_AT,
  cleanSettings,
  drawRounds,
  hintProgress,
  middlePosition,
  roundPhases,
} from '../lib/quiz'
import { findSongStart } from '../lib/songStart'

export const TICK_MS = 50
/** A song still not playing after this long is given up on. */
export const STALL_MS = 15000
/** This many songs in a row that can't be played end the game. */
export const MAX_FAILURES = 3
/** The song fades out over the end of its answer (half of it at most). */
export const FADE_MS = 2000
/** Looking for where a song becomes audible may take this long. */
export const LOCATE_MS = 4000

const EVENTS = ['playing', 'waiting', 'pause', 'ended', 'error']

/**
 * The game. Everything it touches can be replaced (tests): the audio
 * element, the clock, the timers, the screen wake lock and the random draw.
 *
 * The countdown of a phase with sound only runs while the sound does: it
 * starts on `playing`, stands still on `waiting`, and runs on alone once a
 * short song is over. Time is read from `now()`, never summed from ticks.
 */
export function createQuizGame({
  createAudio = () => new Audio(),
  now = () => performance.now(),
  timers = {
    setInterval: (fn, ms) => setInterval(fn, ms),
    clearInterval: (id) => clearInterval(id),
  },
  wakeLock = () => globalThis.navigator?.wakeLock,
  doc = globalThis.document,
  rng = Math.random,
  findStart = findSongStart,
} = {}) {
  const state = reactive({
    status: 'idle', // 'idle' | 'playing' | 'finished' | 'error'
    mode: 'classic',
    hints: false,
    phase: '',
    revealed: false,
    paused: false,
    // The browser refused to play without a touch.
    blocked: false,
    loading: false,
    muted: false,
    index: 0,
    total: 0,
    // The phase's countdown, in ms.
    remaining: 0,
    length: 0,
    // The song played again from the list at the end: its place there (-1:
    // none), and whether it sounds.
    listening: -1,
    sounding: false,
  })
  const current = shallowRef(null)
  const history = ref([])
  // The answer, and only once it may be shown.
  const answer = computed(() => (state.revealed ? current.value : null))

  // What Classic gives away while the song plays: each text only from its
  // own moment on, with how far it has come into focus.
  const hint = (text, from) => {
    if (!state.hints || state.phase !== 'listen' || !text) return null
    const progress = hintProgress(state.remaining, state.length, from)
    return progress === null ? null : { text, progress }
  }
  const titleHint = computed(() => hint(current.value?.title, HINT_TITLE_AT))
  const artistHint = computed(() => hint(current.value?.artist, HINT_ARTIST_AT))

  let audio = null
  let preloader = null
  let listeners = []
  let token = 0
  let ticker = null
  let lock = null
  let lockWanted = false
  let pool = []
  let settings = cleanSettings()
  let rounds = []
  let reserve = []
  let phases = []
  let phaseIndex = 0
  let failures = 0
  // The game's volume, that the fade starts from.
  let level = 1
  // The countdown: what is left, and since when it runs.
  let left = 0
  let since = null
  // Since when the song has been asked for without sounding.
  let stallSince = null
  let live = false
  // Nothing more to wait for: the song ended, or broke after the reveal.
  let soundOver = false
  let atMiddle = false
  // Where each song becomes audible, by URL: a promise, then the seconds.
  let starts = new Map()
  // Since when the round waits for that. The song already plays, muted: the
  // browser only allows it inside the click that starts the game.
  let locatingSince = null

  const phase = () => phases[phaseIndex]
  const wantsSound = () =>
    state.status === 'playing' &&
    !state.paused &&
    phase()?.audio !== 'stop' &&
    !soundOver

  function freeze() {
    if (since === null) return
    left = Math.max(0, left - (now() - since))
    since = null
    state.remaining = left
  }

  /** Start or stop the countdown, after anything that may change it. */
  function update() {
    const running =
      state.status === 'playing' &&
      !state.paused &&
      (phase()?.audio === 'stop' ||
        soundOver ||
        (live && locatingSince === null))
    if (!running) freeze()
    else if (since === null) since = now()
    state.loading = wantsSound() && (!live || locatingSince !== null)
    if (!state.loading) stallSince = null
    else if (stallSince === null) stallSince = now()
  }

  /** Lower the sound as the answer's countdown runs out. Where the page
   * can't set the volume (iPhone), the song just stops. */
  function fade() {
    if (!state.revealed) return
    const span = Math.min(FADE_MS, state.length / 2)
    const ratio = Math.min(1, state.remaining / span)
    // Squared: evenly quieter to the ear.
    audio.volume = level * ratio ** 2
  }

  function tick() {
    if (state.status !== 'playing') return
    if (locatingSince !== null && now() - locatingSince >= LOCATE_MS) {
      located(0)
    }
    if (stallSince !== null && now() - stallSince >= STALL_MS) {
      fail()
      return
    }
    if (since === null) return
    state.remaining = Math.max(0, left - (now() - since))
    fade()
    if (state.remaining > 0) return
    if (phaseIndex + 1 < phases.length) enterPhase(phaseIndex + 1)
    else goTo(state.index + 1)
  }

  function play() {
    const mine = token
    let result
    try {
      result = audio.play()
    } catch (error) {
      refused(error)
      return
    }
    result?.catch?.((error) => {
      if (mine === token) refused(error)
    })
  }

  function refused(error) {
    // Anything else shows up as an `error` event, or as a stall.
    if (error?.name !== 'NotAllowedError') return
    if (state.status === 'finished') {
      state.sounding = false
      return
    }
    state.blocked = true
    state.paused = true
    update()
  }

  function onAudio(type) {
    if (state.status === 'finished') onListening(type)
    if (state.status !== 'playing') return
    if (type === 'playing') {
      if (audio.paused) return
      live = true
      failures = 0
    } else if (type === 'waiting') {
      live = false
    } else if (type === 'ended') {
      live = false
      soundOver = true
    } else if (type === 'pause') {
      // Paused by someone else (a call, the system): the game waits. Our
      // own pauses and the end of a song come through here too.
      if (!audio.paused || audio.ended || !wantsSound()) return
      live = false
      state.paused = true
    } else if (type === 'error') {
      fail()
      return
    }
    update()
  }

  function detach() {
    token += 1
    for (const [type, handler] of listeners) {
      audio?.removeEventListener(type, handler)
    }
    listeners = []
  }

  function attach() {
    const mine = token
    for (const type of EVENTS) {
      const handler = () => {
        // A late event of an earlier round.
        if (mine === token) onAudio(type)
      }
      audio.addEventListener(type, handler)
      listeners.push([type, handler])
    }
  }

  function seekMiddle() {
    const position = middlePosition(audio.duration, current.value?.duration)
    try {
      audio.currentTime = position
    } catch {
      // Not seekable yet: it plays from where it is.
    }
    atMiddle = true
  }

  /** Look for where a song becomes audible, once per song. */
  function locate(track) {
    const { url } = track
    if (starts.has(url)) return starts.get(url)
    const known = starts
    const found = findStart(url)
    if (typeof found === 'number') {
      known.set(url, found)
      return found
    }
    const search = found.then(
      (seconds) => {
        known.set(url, seconds)
        return seconds
      },
      () => {
        known.set(url, 0)
        return 0
      }
    )
    known.set(url, search)
    return search
  }

  function hear() {
    locatingSince = null
    audio.muted = state.muted
  }

  /** The start is known: play the song from there, for everyone to hear. */
  function located(seconds) {
    if (locatingSince === null) return
    try {
      audio.currentTime = seconds
    } catch {
      // Not seekable yet: it plays from where it is.
    }
    hear()
    update()
  }

  function enterPhase(index) {
    // The answer asked for before the song was heard.
    if (index > 0 && locatingSince !== null) hear()
    since = null
    stallSince = null
    phaseIndex = index
    const next = phase()
    left = next.seconds * 1000
    state.phase = next.id
    state.length = left
    state.remaining = left
    state.revealed = next.revealed
    if (next.revealed) history.value = [...history.value, current.value]
    if (next.audio === 'stop') {
      live = false
      audio.pause()
      seekMiddle()
    } else if (next.audio === 'middle') {
      live = false
      soundOver = false
      // Paused first, so that playing again always says `playing`.
      audio.pause()
      if (!atMiddle) seekMiddle()
      if (!state.paused) play()
    } else if (next.audio === 'continue') {
      if (!state.paused && !soundOver && audio.paused && !audio.ended) play()
    }
    update()
  }

  /** Have the browser fetch the next song, without playing it. */
  function preload(track) {
    if (!track) return
    preloader ||= createAudio()
    preloader.preload = 'auto'
    preloader.muted = true
    preloader.src = track.url
    preloader.load?.()
    void locate(track)
  }

  function loadRound(index) {
    detach()
    since = null
    stallSince = null
    live = false
    soundOver = false
    atMiddle = false
    state.revealed = false
    state.index = index
    state.total = rounds.length
    current.value = rounds[index]
    audio.pause()
    audio.volume = level
    audio.src = current.value.url
    attach()
    const start = locate(current.value)
    if (typeof start === 'number') {
      hear()
      // Before the song is loaded, this is where it will start.
      if (start > 0) audio.currentTime = start
    } else {
      locatingSince = now()
      audio.muted = true
      const mine = token
      void start.then((seconds) => {
        if (mine === token) located(seconds)
      })
    }
    enterPhase(0)
    if (!state.paused) play()
    preload(rounds[index + 1])
  }

  function goTo(index) {
    if (index < rounds.length) loadRound(index)
    else end(history.value.length ? 'finished' : 'error')
  }

  /** The song can't be played. */
  function fail() {
    // The answer is out: the countdown just runs on in silence.
    if (state.revealed) {
      soundOver = true
      update()
      return
    }
    failures += 1
    if (failures >= MAX_FAILURES) {
      end('error')
      return
    }
    // Another song takes the round; with none left, the game is shorter.
    if (reserve.length) rounds[state.index] = reserve.shift()
    else rounds.splice(state.index, 1)
    goTo(state.index)
  }

  function unload(element) {
    if (!element) return
    element.pause?.()
    element.removeAttribute?.('src')
    element.load?.()
  }

  function releaseLock() {
    lock?.release?.()?.catch?.(() => {})
    lock = null
  }

  async function requestLock() {
    if (!lockWanted || lock) return
    try {
      const sentinel = await wakeLock()?.request?.('screen')
      if (!sentinel) return
      sentinel.addEventListener?.('release', () => {
        if (lock === sentinel) lock = null
      })
      // Over (or already held) by the time it was granted.
      if (!lockWanted || lock) sentinel.release?.()?.catch?.(() => {})
      else lock = sentinel
    } catch {
      // No wake lock: the screen follows the system's own settings.
    }
  }

  const onVisibility = () => {
    if (doc?.visibilityState === 'visible') void requestLock()
  }

  /** Everything that runs while a game does. */
  function halt() {
    detach()
    if (ticker !== null) timers.clearInterval(ticker)
    ticker = null
    since = null
    stallSince = null
    locatingSince = null
    live = false
    unload(audio)
    unload(preloader)
    lockWanted = false
    releaseLock()
    doc?.removeEventListener?.('visibilitychange', onVisibility)
  }

  function end(status) {
    halt()
    current.value = null
    Object.assign(state, {
      status,
      phase: '',
      revealed: false,
      paused: false,
      blocked: false,
      loading: false,
      listening: -1,
      sounding: false,
    })
  }

  /** From the list at the end: play a song whole, or pause and resume the
   * one playing. One at a time, and the list stays where it is. */
  function listen(index) {
    const track = history.value[index]
    if (state.status !== 'finished' || !track) return
    if (index !== state.listening) {
      detach()
      audio.pause()
      audio.src = track.url
      audio.volume = level
      audio.muted = state.muted
      state.listening = index
      attach()
    } else if (state.sounding) {
      audio.pause()
      state.sounding = false
      return
    }
    state.sounding = true
    play()
  }

  /** What the element says of a song played from the list. */
  function onListening(type) {
    if (type === 'playing') state.sounding = !audio.paused
    else if (type === 'pause') state.sounding = !audio.paused
    else if (type === 'ended' || type === 'error') {
      state.listening = -1
      state.sounding = false
    }
  }

  /**
   * Start a game. Call it from a click: the browser only lets the audio
   * element, created and played here, sound after one. `false` when no
   * song can be played.
   */
  function start(tracks, options, { volume = 1, muted = false } = {}) {
    halt()
    pool = tracks
    settings = cleanSettings(options)
    ;({ rounds, reserve } = drawRounds(pool, settings.count, rng))
    if (!rounds.length) {
      end('idle')
      return false
    }
    audio ||= createAudio()
    audio.preload = 'auto'
    level = volume
    phases = roundPhases(settings.mode, settings)
    failures = 0
    starts = new Map()
    history.value = []
    Object.assign(state, {
      status: 'playing',
      mode: settings.mode,
      hints: settings.hints && settings.mode === 'classic',
      paused: false,
      blocked: false,
      listening: -1,
      sounding: false,
      muted,
    })
    ticker = timers.setInterval(tick, TICK_MS)
    lockWanted = true
    void requestLock()
    doc?.addEventListener?.('visibilitychange', onVisibility)
    loadRound(0)
    return true
  }

  /** The same playlist and settings, a new draw. */
  function replay() {
    return start(pool, settings, {
      volume: level,
      muted: state.muted,
    })
  }

  function pause() {
    if (state.sounding) listen(state.listening)
    if (state.status !== 'playing' || state.paused) return
    state.paused = true
    live = false
    audio.pause()
    update()
  }

  function resume() {
    if (state.listening >= 0 && !state.sounding) listen(state.listening)
    if (state.status !== 'playing' || !state.paused) return
    state.paused = false
    state.blocked = false
    if (phase().audio !== 'stop' && !soundOver) play()
    update()
  }

  const togglePause = () =>
    state.paused || (state.listening >= 0 && !state.sounding)
      ? resume()
      : pause()

  /** Show the answer now, or go to the next song once it is shown. */
  function skip() {
    if (state.status !== 'playing') return
    const wasPaused = state.paused
    state.paused = false
    state.blocked = false
    if (!state.revealed) enterPhase(phases.findIndex((p) => p.revealed))
    else {
      if (wasPaused) live = false
      goTo(state.index + 1)
    }
  }

  function setMuted(muted) {
    state.muted = Boolean(muted)
    if (audio && locatingSince === null) audio.muted = state.muted
  }

  /** Leave: a game under way shows the songs whose answer was given; that
   * list, or a game without any, just closes. `true` once closed. */
  function leave() {
    if (state.status === 'playing' && history.value.length) {
      end('finished')
      return false
    }
    quit()
    return true
  }

  function quit() {
    history.value = []
    end('idle')
  }

  return {
    state,
    answer,
    titleHint,
    artistHint,
    history,
    start,
    replay,
    pause,
    resume,
    togglePause,
    skip,
    listen,
    setMuted,
    leave,
    quit,
  }
}

const MEDIA_ACTIONS = [
  'play',
  'pause',
  'stop',
  'previoustrack',
  'nexttrack',
  'seekbackward',
  'seekforward',
  'seekto',
]

/**
 * Give the speakers to the quiz.
 *
 * The player is paused — except in a synchronized group, where a pause
 * would reach every device (a follower's goes to the leader, the leader's
 * is what the others follow): there only this tab's element is muted, and
 * the group plays on elsewhere.
 *
 * The system's media controls (lock screen, headset) name the quiz, never
 * a song, and drive the game. `restore()` puts everything back, without
 * resuming the music.
 */
export function takeOverSound({
  player,
  game,
  title,
  inGroup = () => false,
  session = globalThis.navigator?.mediaSession,
  Metadata = globalThis.MediaMetadata,
}) {
  let muted = false

  function silence() {
    if (inGroup()) {
      player.getAudio().muted = true
      muted = true
    } else player.pause()
  }

  function setHandler(action, handler) {
    try {
      session.setActionHandler(action, handler)
    } catch {
      // Unsupported action on this browser.
    }
  }

  function claimControls() {
    if (!session) return
    if (Metadata) {
      session.metadata = new Metadata({ title, artist: 'Downtify' })
    }
    const handlers = {
      play: game.resume,
      pause: game.pause,
      nexttrack: game.skip,
    }
    for (const action of MEDIA_ACTIONS) {
      setHandler(action, handlers[action] || null)
    }
  }

  silence()
  claimControls()

  return {
    silence,
    claimControls,
    restore() {
      if (muted) player.getAudio().muted = player.isMuted.value
      muted = false
      if (!session) return
      for (const action of MEDIA_ACTIONS) setHandler(action, null)
      session.metadata = null
      player.refreshMediaSession?.()
    },
  }
}
