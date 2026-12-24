// The music quiz (blind test): settings, the draw of the rounds and what
// each mode plays when. Pure functions — the game itself (audio, timers)
// is model/quiz.js.
import { sameSongKeys } from './sameSong'

export const QUIZ_MODES = ['classic', 'expert']
export const QUIZ_COUNTS = [10, 20, 30, 'all']
export const QUIZ_SETTINGS_KEY = 'downtify-quiz-settings'

/** `[min, max]` of every duration, in seconds. */
export const QUIZ_LIMITS = {
  listenSeconds: [3, 60],
  introSeconds: [1, 30],
  thinkSeconds: [3, 60],
  revealSeconds: [3, 60],
}

export const QUIZ_DEFAULTS = {
  mode: 'classic',
  count: 10,
  listenSeconds: 10,
  introSeconds: 5,
  thinkSeconds: 10,
  revealSeconds: 10,
  hints: false,
}

/** Classic's hints: the share of the listening time each one begins at. */
export const HINT_TITLE_AT = 0.25
export const HINT_ARTIST_AT = 0.5

/** Whole settings out of anything stored or typed: unknown values fall
 * back to the default, durations are rounded and kept within bounds. */
export function cleanSettings(raw) {
  const given = raw && typeof raw === 'object' ? raw : {}
  const settings = {
    mode: QUIZ_MODES.includes(given.mode) ? given.mode : QUIZ_DEFAULTS.mode,
    count: QUIZ_COUNTS.includes(given.count)
      ? given.count
      : QUIZ_DEFAULTS.count,
    hints: given.hints === true,
  }
  for (const [key, [min, max]] of Object.entries(QUIZ_LIMITS)) {
    const value = given[key]
    const number =
      value === '' || value === null || value === undefined
        ? NaN
        : Number(value)
    settings[key] = Number.isFinite(number)
      ? Math.min(max, Math.max(min, Math.round(number)))
      : QUIZ_DEFAULTS[key]
  }
  return settings
}

export function loadSettings(store) {
  try {
    return cleanSettings(JSON.parse(store?.getItem(QUIZ_SETTINGS_KEY)))
  } catch {
    return cleanSettings(null)
  }
}

export function saveSettings(store, settings) {
  try {
    store?.setItem(QUIZ_SETTINGS_KEY, JSON.stringify(cleanSettings(settings)))
  } catch {
    // Not kept: the settings still apply until the page closes.
  }
}

/** The songs of a playlist the quiz can play: those with a file. */
export function playableTracks(tracks) {
  return (tracks || []).filter((track) => track?.file && !track.stream)
}

/** Every song once, whatever its versions (see `sameSongKeys`). */
export function uniqueSongs(tracks) {
  const seen = new Set()
  return (tracks || []).filter((track) => {
    const keys = sameSongKeys(track)
    const known = keys.some((key) => seen.has(key))
    for (const key of keys) seen.add(key)
    return !known
  })
}

/**
 * The songs of a game, in random order: `rounds` (`count` of them, or all)
 * and `reserve`, the others, which replace a song that can't be played.
 */
export function drawRounds(tracks, count, rng = Math.random) {
  const pool = uniqueSongs(playableTracks(tracks))
  for (let i = pool.length - 1; i > 0; i--) {
    const j = Math.min(i, Math.floor(rng() * (i + 1)))
    ;[pool[i], pool[j]] = [pool[j], pool[i]]
  }
  const size = count === 'all' ? pool.length : Math.min(count, pool.length)
  return { rounds: pool.slice(0, size), reserve: pool.slice(size) }
}

/**
 * The phases of one round. `audio` is what happens to the sound when the
 * phase begins: `start` plays the song from the beginning, `continue`
 * leaves it playing, `stop` silences it (the song waits at its middle) and
 * `middle` plays it from there. `revealed` says the answer is shown.
 */
export function roundPhases(mode, settings) {
  const s = cleanSettings(settings)
  const reveal = {
    id: 'reveal',
    seconds: s.revealSeconds,
    audio: mode === 'expert' ? 'middle' : 'continue',
    revealed: true,
  }
  const hidden = (id, seconds, audio) => ({
    id,
    seconds,
    audio,
    revealed: false,
  })
  if (mode === 'expert') {
    return [
      hidden('intro', s.introSeconds, 'start'),
      hidden('think', s.thinkSeconds, 'stop'),
      reveal,
    ]
  }
  return [hidden('listen', s.listenSeconds, 'start'), reveal]
}

/**
 * How far a hint that begins at `from` has come (0 to 1, sharp when the
 * countdown ends), with `remaining` out of `length` left. `null` before it
 * begins.
 */
export function hintProgress(remaining, length, from) {
  if (!(length > 0)) return null
  const elapsed = 1 - remaining / length
  if (elapsed < from) return null
  return Math.min(1, (elapsed - from) / (1 - from))
}

/** Half of the song, in seconds: from the audio's own duration when it
 * knows it, else from the library's. 0 when neither does. */
export function middlePosition(audioDuration, trackDuration) {
  for (const value of [audioDuration, trackDuration]) {
    const seconds = Number(value)
    if (Number.isFinite(seconds) && seconds > 0) return seconds / 2
  }
  return 0
}

/**
 * The quiz's keyboard: Space pauses, the right arrow skips, Escape quits.
 * Every other key stops here too, so the player's shortcuts stay quiet
 * behind the game. Tab and Enter keep their usual work.
 */
export function createQuizKeyHandler({ togglePause, skip, quit }) {
  return function onKeydown(event) {
    if (event.key === 'Tab' || event.key === 'Enter') {
      event.stopPropagation()
      return
    }
    const modified = event.ctrlKey || event.metaKey || event.altKey
    event.stopPropagation()
    if (modified) {
      // The app's search shortcut would open behind the game.
      if (String(event.key).toLowerCase() === 'k') event.preventDefault()
      return
    }
    if (event.key === ' ') {
      // A focused button does its own thing with Space.
      if (event.target?.tagName === 'BUTTON') return
      event.preventDefault()
      if (!event.repeat) togglePause()
    } else if (event.key === 'ArrowRight') {
      event.preventDefault()
      if (!event.repeat) skip()
    } else if (event.key === 'Escape') {
      event.preventDefault()
      quit()
    }
  }
}
