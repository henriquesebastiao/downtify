// How wide the open sidebar may be. The user drags its right edge between
// SIDEBAR_MIN and SIDEBAR_MAX (never more than 40% of the window, so the
// page keeps its room on a small screen); dragging it past
// SIDEBAR_COLLAPSE_AT folds it down to icons instead.

export const SIDEBAR_DEFAULT = 248
export const SIDEBAR_MIN = 200
export const SIDEBAR_MAX = 400
export const SIDEBAR_COLLAPSE_AT = 140
/** How far one arrow key press moves the edge. */
export const SIDEBAR_STEP = 16

/**
 * The widest the sidebar may be in a window `viewport` pixels wide.
 * @param {number} [viewport]
 * @returns {number}
 */
export function sidebarMax(viewport) {
  if (!Number.isFinite(viewport) || viewport <= 0) return SIDEBAR_MAX
  return Math.max(
    SIDEBAR_MIN,
    Math.min(SIDEBAR_MAX, Math.round(viewport * 0.4))
  )
}

/**
 * A width kept within the limits; anything that isn't a number (a
 * damaged saved value) is the default width.
 * @param {unknown} width
 * @param {number} [viewport]
 * @returns {number}
 */
export function clampSidebarWidth(width, viewport) {
  const value = typeof width === 'number' ? width : Number.NaN
  if (!Number.isFinite(value))
    return clampSidebarWidth(SIDEBAR_DEFAULT, viewport)
  return Math.min(
    sidebarMax(viewport),
    Math.max(SIDEBAR_MIN, Math.round(value))
  )
}
