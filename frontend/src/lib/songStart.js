// Where a song becomes audible: the music quiz starts there instead of
// playing a blank, or an intro too faint to guess anything from. The file
// itself is never changed.

// Enough to find a level, and light: a song is a few MB once decoded.
const SAMPLE_RATE = 8000
const WINDOW_SECONDS = 0.1
/** Below the song's own usual level by this much, it counts as silence. */
const QUIET_DB = 30
/** A click in the silence isn't the song: it has to go on this long. */
const STEADY_WINDOWS = 5
const STEADY_ENOUGH = 4
/** Never skip further than this into a song. */
export const MAX_START_SECONDS = 30
/** A shorter blank isn't worth a jump. */
const MIN_START_SECONDS = 0.3
/** Kept before the first sound, so that its attack isn't cut. */
const LEAD_SECONDS = 0.1

/** The second at which the song in `samples` (one channel) is heard. */
export function audibleStart(samples, sampleRate) {
  const size = Math.max(1, Math.round(sampleRate * WINDOW_SECONDS))
  const levels = []
  for (let at = 0; at + size <= samples.length; at += size) {
    let sum = 0
    for (let i = at; i < at + size; i++) sum += samples[i] * samples[i]
    levels.push(Math.sqrt(sum / size))
  }
  if (!levels.length) return 0
  const usual = [...levels].sort((a, b) => a - b)[
    Math.floor(levels.length * 0.75)
  ]
  if (!(usual > 0)) return 0
  const threshold = usual * 10 ** (-QUIET_DB / 20)
  const last = Math.min(
    levels.length - STEADY_WINDOWS,
    Math.round(MAX_START_SECONDS / WINDOW_SECONDS)
  )
  for (let i = 0; i <= last; i++) {
    if (levels[i] < threshold) continue
    const steady = levels
      .slice(i, i + STEADY_WINDOWS)
      .filter((level) => level >= threshold).length
    if (steady < STEADY_ENOUGH) continue
    const start = i * WINDOW_SECONDS
    return start < MIN_START_SECONDS ? 0 : start - LEAD_SECONDS
  }
  // Faint all along: play it as it is.
  return 0
}

/**
 * The same for a song's URL, read and decoded here. 0 (the beginning) when
 * the browser can't: a missing file or an unknown format is the player's to
 * report.
 */
export async function findSongStart(url) {
  try {
    const Context =
      globalThis.OfflineAudioContext || globalThis.webkitOfflineAudioContext
    if (!Context) return 0
    const response = await fetch(url)
    if (!response.ok) return 0
    const context = new Context(1, 1, SAMPLE_RATE)
    const buffer = await context.decodeAudioData(await response.arrayBuffer())
    return audibleStart(buffer.getChannelData(0), buffer.sampleRate)
  } catch {
    return 0
  }
}
