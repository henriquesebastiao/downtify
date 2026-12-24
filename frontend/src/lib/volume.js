// Setting the volume of the account's devices from the Devices panel. Pure,
// so it is unit-testable; the player and the orders live in
// model/deviceVolume.js.

/** How often a slider drag sends an order (ms): the first at once, then this. */
export const VOLUME_SEND_MS = 150
/** How long a level the user just picked stands before the reported one returns. */
export const VOLUME_HOLD_MS = 3000

/** A volume (0 to 1) clamped; `null` for anything that is not a number. */
export function clampLevel(value) {
  if (value === null || value === '' || typeof value === 'boolean') return null
  const level = Number(value)
  return Number.isFinite(level) ? Math.min(1, Math.max(0, level)) : null
}

/**
 * The volume scale. A level (what the player applies, stores and reports,
 * 0 to 1) is a *gain*; the sliders show a *position* (0 to 1) because the
 * ear hears loudness logarithmically. The scale is even in decibels, so
 * every pixel of a slider changes the loudness by the same amount, over the
 * range that is heard: gain = 10^(-40 * (1 - position) / 20), 0 at the very
 * start of the bar.
 *
 *   position   0 %      1 %      10 %     25 %    50 %    75 %    100 %
 *   gain       0        0.0105   0.016    0.032   0.1     0.316   1
 *   dB         silent   -39.6    -36      -30     -20     -10     0
 *
 * (A power law, position^2.5, was used before: its steps grew towards the
 * bottom, where one pixel was a jump, and below 15 % nothing was heard.)
 */
export const VOLUME_RANGE_DB = 40

/** The gain (0 to 1) of a slider position (0 to 1). */
export function gainFromSlider(position) {
  const p = clampLevel(position)
  if (p === null || p === 0) return p
  return 10 ** ((-VOLUME_RANGE_DB * (1 - p)) / 20)
}

/** The slider position (0 to 1) of a gain (0 to 1); 0 below the range. */
export function sliderFromGain(gain) {
  const g = clampLevel(gain)
  if (g === null || g === 0) return g
  return Math.max(0, 1 + (20 * Math.log10(g)) / VOLUME_RANGE_DB)
}

/** A gain (0 to 1) as the whole percent its slider shows. */
export function volumePercent(level) {
  return Math.round((sliderFromGain(level) ?? 0) * 100)
}

/** The gain a slider position (a percent) stands for. */
export function levelFromPercent(percent) {
  const gain = gainFromSlider(Number(percent) / 100)
  // 7 decimals: far finer than a notch, short to send.
  return gain === null ? null : Math.round(gain * 1e7) / 1e7
}

/**
 * The gain one `step` (in percent of the slider, negative to go down)
 * away from `level`: what the keyboard shortcuts use.
 */
export function stepLevel(level, step) {
  const percent = Math.round((sliderFromGain(level) ?? 0) * 100) + step
  return levelFromPercent(Math.max(0, Math.min(100, percent)))
}

/** The speaker icon for a gain: by slider position, not by gain. */
export function volumeIcon(level, muted = false) {
  const g = clampLevel(level) ?? 0
  if (muted || g === 0) return 'volume-mute'
  return (sliderFromGain(g) ?? 0) < 0.5 ? 'volume-low' : 'volume'
}

/**
 * Whether the level a device reported is the one the user asked for (to
 * the percent of the slider): the reported value takes over from the
 * optimistic one. Compared in slider positions, not gains: at a low level
 * a 1 % gap of gain is a huge step of the slider.
 */
export function settled(asked, reported) {
  const a = sliderFromGain(asked)
  const r = sliderFromGain(reported)
  return a !== null && r !== null && Math.abs(a - r) < 0.015
}

/**
 * Limits the orders of a drag: for each device `push(id, level)` sends the
 * first level at once, then at most one more every `wait` ms (the latest),
 * and `flush(id)` sends the waiting one now (the slider was released).
 * `send(id, level)` does the sending.
 */
export function createVolumeSender(
  send,
  { wait = VOLUME_SEND_MS, schedule = setTimeout, cancel = clearTimeout } = {}
) {
  const slots = new Map()

  function arm(id, slot) {
    slot.timer = schedule(() => {
      slot.timer = null
      if (slot.pending === null) {
        slots.delete(id)
        return
      }
      const level = slot.pending
      slot.pending = null
      send(id, level)
      arm(id, slot)
    }, wait)
  }

  return {
    push(id, level) {
      const slot = slots.get(id)
      if (slot) {
        slot.pending = level
        return
      }
      const fresh = { timer: null, pending: null }
      slots.set(id, fresh)
      send(id, level)
      arm(id, fresh)
    },
    flush(id) {
      const slot = slots.get(id)
      if (!slot) return
      cancel(slot.timer)
      slots.delete(id)
      if (slot.pending !== null) send(id, slot.pending)
    },
  }
}
