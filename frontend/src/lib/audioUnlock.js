// Browsers only let a page start sound after the user touched it. A device
// that follows a group in silence may be told, by another device, to start
// sounding: with no touch of its own it would be refused. So the first touch
// of the page, whatever it is, "unlocks" the audio element (and the
// equalizer's AudioContext) while nothing is audible.

/** A silent WAV of a few milliseconds (8 kHz, 8 bit, mono). */
export const SILENT_WAV =
  'data:audio/wav;base64,UklGRjQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YRAAAACAgICAgICAgICAgICAgICA'

const EVENTS = ['pointerdown', 'keydown', 'touchend']

/**
 * Play, then pause, a silent sound on `audio` so the browser lets it play
 * later without a touch. An element that plays, or that holds a song, is
 * left exactly as it is; an empty one gets its (empty) state back.
 * The end callback reports whether the browser allowed playback.
 */
export function unlockAudio(audio, { begin, end } = {}) {
  if (!audio) return false
  if (!audio.paused || audio.getAttribute?.('src')) return false
  const volume = audio.volume
  const muted = audio.muted
  begin?.()
  const restore = (allowed = true) => {
    // A tap on Play can replace the silent clip before play() settles.
    if (audio.src === SILENT_WAV) {
      audio.pause()
      audio.removeAttribute('src')
      audio.load?.()
      audio.volume = volume
    }
    audio.muted = muted
    end?.(allowed)
  }
  try {
    audio.muted = true
    audio.src = SILENT_WAV
    const result = audio.play()
    if (result?.then) result.then(restore, () => restore(false))
    else restore()
  } catch {
    restore(false)
  }
  return true
}

/**
 * Wait for the first touch of the page, run `unlock` once, and remove the
 * listeners. Returns a function that removes them earlier.
 */
export function onFirstGesture(unlock, target = globalThis.window) {
  if (!target?.addEventListener) return () => {}
  let done = false
  const off = () => {
    if (done) return
    done = true
    for (const name of EVENTS) target.removeEventListener(name, handler, true)
  }
  function handler() {
    off()
    try {
      unlock()
    } catch {
      // A refused unlock changes nothing: the prompt stays the way out.
    }
  }
  for (const name of EVENTS) {
    target.addEventListener(name, handler, { passive: true, capture: true })
  }
  return off
}
