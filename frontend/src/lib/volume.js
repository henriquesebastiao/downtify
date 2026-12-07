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

/** A volume (0 to 1) as a whole percent. */
export function volumePercent(level) {
  return Math.round((clampLevel(level) ?? 0) * 100)
}

/** The level a slider position (a percent) stands for. */
export function levelFromPercent(percent) {
  const level = clampLevel(Number(percent) / 100)
  return level === null ? null : Math.round(level * 100) / 100
}

/**
 * Whether the level a device reported is the one the user asked for (to
 * the percent): the reported value takes over from the optimistic one.
 */
export function settled(asked, reported) {
  const a = clampLevel(asked)
  const r = clampLevel(reported)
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
