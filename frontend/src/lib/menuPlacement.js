// Where a menu (UiMenu) opens: next to its trigger, or the pointer for a
// right-click menu, and never past the window's edges. A menu taller
// than the room it has is capped and scrolls inside (issue #688: with
// dozens of playlists under "Add to playlist" it ran off the screen).

/** Room kept between a menu and the window's edges. */
export const MENU_EDGE = 8
/** Room between a menu and its trigger (or the pointer). */
export const MENU_GAP = 6
/**
 * Below this, the room on either side of the trigger is too thin for a
 * menu (a very short window): it takes the window's height instead,
 * over its trigger.
 */
export const MENU_MIN_ROOM = 120

/**
 * The top of a menu and the most it may be tall. `height` is the menu's
 * own height (every item showing); `anchor` is its trigger's rect
 * ({ y, height }) — the pointer for a right-click menu, height 0 —, and
 * `viewHeight` the window's height.
 *
 * Below the trigger when the menu fits there, else above when it fits
 * there, else on the side with more room, capped to that room (the menu
 * scrolls). Returns { top, maxHeight, height }: `height` is how tall it
 * shows.
 */
export function placeMenuY(height, anchor, viewHeight) {
  const under = anchor.y + anchor.height + MENU_GAP
  const below = viewHeight - MENU_EDGE - under
  const above = anchor.y - MENU_GAP - MENU_EDGE
  let side = below >= above ? 'below' : 'above'
  if (height <= below) side = 'below'
  else if (height <= above) side = 'above'
  let room = side === 'below' ? below : above
  if (room < Math.min(height, MENU_MIN_ROOM)) room = Infinity
  const maxHeight = Math.max(0, Math.min(room, viewHeight - 2 * MENU_EDGE))
  const shown = Math.min(height, maxHeight)
  const top = side === 'below' ? under : anchor.y - MENU_GAP - shown
  // Never past the window's edges, even when the trigger is (scrolled
  // out of sight, or in a window too short for either side).
  return {
    top: Math.max(MENU_EDGE, Math.min(top, viewHeight - MENU_EDGE - shown)),
    maxHeight,
    height: shown,
  }
}

/**
 * The left of a menu `width` wide: under its trigger's end (`align`
 * 'end'), its start ('start'), or from the pointer (`anchor.point`),
 * moved back inside the window. When the window is narrower than the
 * menu, its start stays on screen.
 */
export function placeMenuX(width, anchor, viewWidth, align = 'end') {
  const left =
    anchor.point || align === 'start'
      ? anchor.x
      : anchor.x + anchor.width - width
  return Math.max(MENU_EDGE, Math.min(left, viewWidth - MENU_EDGE - width))
}

/**
 * Whether a `scroll` event closes an open menu: the page (or any list
 * under it) scrolling away from the menu's trigger does; the menu
 * scrolling its own items doesn't.
 */
export function scrollClosesMenu(menu, event) {
  const target = event?.target
  return !(menu && target && menu.contains(target))
}
