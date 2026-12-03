import { describe, expect, it } from 'vitest'
import {
  MENU_EDGE,
  placeMenuX,
  placeMenuY,
  scrollClosesMenu,
} from '../lib/menuPlacement.js'
import { popoverOrigin } from '../lib/motion.js'

// A track's ⋮ button in the middle of a 1920×1080 window, as measured in
// Library > Tracks.
const button = { x: 1836, y: 542, width: 32, height: 32, point: false }
const VH = 1080

// The menu from issue #688: 80 entries, 64 of them playlists.
const TALL = 3282

/** Whether a menu placed at `top`, `height` tall, is all on screen. */
function onScreen({ top, height }, viewHeight = VH) {
  return top >= MENU_EDGE && top + height <= viewHeight - MENU_EDGE
}

describe('placeMenuY', () => {
  it('opens below its trigger when it fits there, as before', () => {
    expect(placeMenuY(300, button, VH)).toEqual({
      top: 580,
      maxHeight: 492,
      height: 300,
    })
    // An album tile's ⋯ (one entry) in Library > Albums.
    const tile = { x: 493, y: 322, width: 36, height: 36 }
    expect(placeMenuY(54, tile, VH).top).toBe(364)
  })

  it('opens above when it only fits there', () => {
    const low = { ...button, y: 900 }
    expect(placeMenuY(400, low, VH)).toEqual({
      top: 494,
      maxHeight: 886,
      height: 400,
    })
  })

  it('takes the side with more room, capped to it, when it fits neither', () => {
    // 528 px above the button, 492 below.
    const above = placeMenuY(TALL, button, VH)
    expect(above).toEqual({ top: 8, maxHeight: 528, height: 528 })
    expect(above.top + above.height).toBe(button.y - 6)

    const high = { ...button, y: 400 }
    const below = placeMenuY(TALL, high, VH)
    expect(below).toEqual({ top: 438, maxHeight: 634, height: 634 })
    expect(below.top + below.height).toBe(VH - MENU_EDGE)
  })

  it('stays on screen however tall it is, wherever its trigger is', () => {
    for (const y of [0, 20, 300, 524, 525, 541, 542, 800, 1040]) {
      for (const height of [40, 600, 1063, 1064, 1065, TALL, 20000]) {
        const placed = placeMenuY(height, { ...button, y }, VH)
        expect(onScreen(placed)).toBe(true)
        expect(placed.height).toBe(Math.min(height, placed.maxHeight))
        expect(placed.maxHeight).toBeLessThanOrEqual(VH - 2 * MENU_EDGE)
      }
    }
  })

  it('grows from the trigger’s side when capped above it', () => {
    const { top, height } = placeMenuY(TALL, button, VH)
    const menu = { left: 1660, top, width: 208, height }
    const trigger = { left: 1836, top: 542, width: 32, height: 32 }
    expect(popoverOrigin(menu, trigger)).toBe('bottom right')
  })

  it('keeps a right-click menu near the bottom on screen', () => {
    const pointer = { x: 488, y: 1006, width: 0, height: 0, point: true }
    // 60 px under the pointer: a short menu goes above it, whole.
    expect(placeMenuY(300, pointer, VH)).toEqual({
      top: 700,
      maxHeight: 992,
      height: 300,
    })
    // A long one fills the room above, up to the window's edge.
    expect(placeMenuY(TALL, pointer, VH)).toEqual({
      top: 8,
      maxHeight: 992,
      height: 992,
    })
    // Pointer right at the bottom edge.
    const edge = placeMenuY(TALL, { ...pointer, y: VH - 1 }, VH)
    expect(onScreen(edge)).toBe(true)
  })

  it('uses the window’s height when neither side is worth it', () => {
    // A 200 px tall window: 70 px each side of the button.
    const tiny = { x: 100, y: 84, width: 32, height: 32 }
    expect(placeMenuY(400, tiny, 200)).toEqual({
      top: 8,
      maxHeight: 184,
      height: 184,
    })
    // A short menu that fits neither side shows whole, over its trigger.
    const short = placeMenuY(100, tiny, 200)
    expect(short.height).toBe(100)
    expect(onScreen(short, 200)).toBe(true)
  })
})

describe('placeMenuX', () => {
  it('lines the menu up with its trigger’s end, or its start', () => {
    expect(placeMenuX(208, button, 1920)).toBe(1660)
    expect(placeMenuX(208, button, 1920, 'end')).toBe(1660)
    const left = { x: 300, y: 0, width: 40, height: 40 }
    expect(placeMenuX(208, left, 1920, 'start')).toBe(300)
  })

  it('opens a right-click menu from the pointer', () => {
    const pointer = { x: 488, y: 1006, width: 0, height: 0, point: true }
    expect(placeMenuX(208, pointer, 1920)).toBe(488)
    expect(placeMenuX(208, pointer, 1920, 'end')).toBe(488)
  })

  it('moves it back inside the window', () => {
    // Near the right edge: the pointer, a start-aligned trigger.
    expect(placeMenuX(208, { x: 1900, width: 0, point: true }, 1920)).toBe(1704)
    expect(placeMenuX(208, { x: 1800, width: 40 }, 1920, 'start')).toBe(1704)
    // An end-aligned trigger near the left edge.
    expect(placeMenuX(208, { x: 10, width: 32 }, 1920)).toBe(MENU_EDGE)
    // A phone: the ⋮ of a row, 390 px wide.
    expect(placeMenuX(288, { x: 330, width: 32 }, 390)).toBe(74)
  })

  it('keeps its start on screen when the window is narrower', () => {
    expect(placeMenuX(288, { x: 0, width: 32 }, 250)).toBe(MENU_EDGE)
    expect(placeMenuX(288, { x: 200, width: 0, point: true }, 250)).toBe(
      MENU_EDGE
    )
  })
})

describe('scrollClosesMenu', () => {
  // Nodes that know their parent, like the DOM's.
  const node = (parent = null) => ({
    parent,
    contains(other) {
      for (let at = other; at; at = at.parent) if (at === this) return true
      return false
    },
  })
  const page = node()
  const menu = node(page)
  const item = node(menu)

  it('keeps the menu open while it scrolls its own items', () => {
    expect(scrollClosesMenu(menu, { target: menu })).toBe(false)
    expect(scrollClosesMenu(menu, { target: item })).toBe(false)
  })

  it('closes it when the page, or a list on it, scrolls', () => {
    const doc = { nodeName: '#document' }
    expect(scrollClosesMenu(menu, { target: doc })).toBe(true)
    expect(scrollClosesMenu(menu, { target: page })).toBe(true)
    expect(scrollClosesMenu(menu, { target: node(page) })).toBe(true)
    expect(scrollClosesMenu(menu, {})).toBe(true)
    expect(scrollClosesMenu(null, { target: item })).toBe(true)
  })
})
