// The mouse wheel over the volume (issue #938). Pure, so it is
// unit-testable; VolumeControl.vue listens.
import { stepLevel } from './volume'

// One notch moves the slider by this many percent, like an arrow key.
const NOTCH_STEP = 5
// A touchpad has no notches: this many pixels count as one.
const NOTCH_PIXELS = 100
// What `wheelDeltaY` says for one notch of a wheel, on every system.
const NOTCH_DELTA = 120

/** The notches a `wheel` event stands for, up is positive: at most one. */
function notchesOf(event) {
  // Read before deltaY: Firefox answers in pixels to code that doesn't ask.
  const inPixels = event.deltaMode === 0
  const { deltaY, wheelDeltaY } = event
  // The pixels of a notch depend on the system and the page's zoom (a Mac
  // starts at 4), so wheelDeltaY tells. A touchpad has it too, as three per
  // pixel: 40 pixels are no notch.
  if (
    inPixels &&
    wheelDeltaY &&
    wheelDeltaY % NOTCH_DELTA === 0 &&
    wheelDeltaY !== -3 * deltaY
  ) {
    return Math.sign(wheelDeltaY)
  }
  // Lines or pages (Firefox) come from a wheel; one is enough for a notch.
  const notches = -deltaY / (inPixels ? NOTCH_PIXELS : 1)
  return Math.max(-1, Math.min(1, notches))
}

/**
 * Builds the `wheel` handler that turns `player`'s volume up and down. It
 * keeps the page from scrolling, and leaves zooming (Ctrl or a pinch) and
 * sideways scrolling to the browser. Small touchpad steps add up.
 */
export function createVolumeWheel(player) {
  let turned = 0

  return function onWheel(event) {
    if (event.ctrlKey || event.metaKey || !event.deltaY) return
    event.preventDefault()
    const notches = notchesOf(event)
    if (notches * turned < 0) turned = 0
    turned += notches
    const whole = Math.trunc(turned)
    if (!whole) return
    turned -= whole
    // Muted, the slider stands at 0: up starts there, down does nothing.
    const level = player.isMuted.value ? 0 : player.volume.value
    const next = stepLevel(level, whole * NOTCH_STEP)
    if (next !== level) player.setVolume(next)
  }
}
