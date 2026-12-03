import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw, ref } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

const stub = vi.hoisted(() => ({ default: { render: () => null } }))
vi.mock('../components/ui/AppIcon.vue', () => stub)
vi.mock('../components/ui/UiIconButton.vue', () => stub)

import UiMenu from '../components/ui/UiMenu.vue'
import uiMenuSource from '../components/ui/UiMenu.vue?raw'

// Vitest builds the component for the server here (Node, no DOM): give it
// back its template as a browser render function, so it can be mounted
// with the renderer below and its listeners called. <Transition> only
// animates, so it passes its child through.
function forClient(component, source) {
  const filename = component.__file
  const { descriptor } = parse(source, { filename })
  const { bindings } = compileScript(descriptor, { id: filename })
  const { code } = compileTemplate({
    source: descriptor.template.content,
    filename,
    id: filename,
    compilerOptions: {
      mode: 'function',
      prefixIdentifiers: true,
      bindingMetadata: bindings,
    },
  })
  const Transition = (_, { slots }) => slots.default?.()
  const render = new Function('Vue', code)({ ...Vue, Transition })
  return { ...component, ssrRender: undefined, render }
}

// The browser as far as UiMenu sees it: a window of a given size, its
// listeners, and the element that has focus.
let win
let doc

// How a real menu lays out: items 40 px tall inside 12 px of padding,
// 208 px wide, plus a 15 px scrollbar once it is capped shorter than that.
const ITEM = 40
const WIDTH = 208
const SCROLLBAR = 15

// An element of the renderer below. markRaw: a ref holding one keeps the
// element itself, as it would a DOM node, not a reactive copy.
function element(tag) {
  return markRaw({
    tag,
    props: {},
    children: [],
    parent: null,
    rect: { left: 0, top: 0, width: 0, height: 0 },
    focused: null,
    scrolledIntoView: null,
    getBoundingClientRect() {
      return this.rect
    },
    get naturalHeight() {
      return findAll(this, (n) => n.tag === 'button').length * ITEM + 12
    },
    get capped() {
      const max = parseFloat(this.props.style?.maxHeight)
      return Number.isFinite(max) && max < this.naturalHeight ? max : null
    },
    get offsetHeight() {
      return this.capped ?? this.naturalHeight
    },
    get offsetWidth() {
      return WIDTH + (this.capped === null ? 0 : SCROLLBAR)
    },
    contains(node) {
      for (let at = node; at; at = at.parent) if (at === this) return true
      return false
    },
    querySelectorAll(selector) {
      if (selector !== 'button:not(:disabled)') throw new Error(selector)
      return findAll(this, (n) => n.tag === 'button' && !n.props.disabled)
    },
    querySelector(selector) {
      return this.querySelectorAll(selector)[0] || null
    },
    focus(options) {
      this.focused = options
      doc.activeElement = this
    },
    scrollIntoView(options) {
      this.scrolledIntoView = options
    },
  })
}

function findAll(node, test, found = []) {
  if (test(node)) found.push(node)
  for (const child of node.children || []) findAll(child, test, found)
  return found
}

/** Mounts UiMenu with `props`; its exposed API lands in `api.value`. */
function mount(props) {
  const body = element('body')
  const nodeOps = {
    createElement: element,
    createText: (text) => ({ text, parent: null }),
    createComment: (text) => ({ comment: text, parent: null }),
    setText: (node, text) => (node.text = text),
    setElementText: (node, text) => (node.children = [{ text, parent: node }]),
    parentNode: (node) => node.parent,
    nextSibling: (node) =>
      node.parent?.children[node.parent.children.indexOf(node) + 1] || null,
    querySelector: (selector) => (selector === 'body' ? body : null),
    insert(child, parent, anchor) {
      nodeOps.remove(child)
      const at = anchor ? parent.children.indexOf(anchor) : -1
      if (at >= 0) parent.children.splice(at, 0, child)
      else parent.children.push(child)
      child.parent = parent
    },
    remove(child) {
      const siblings = child.parent?.children
      if (siblings) siblings.splice(siblings.indexOf(child), 1)
      child.parent = null
    },
  }
  const patchProp = (el, key, _prev, next) => {
    if (next === null || next === undefined) delete el.props[key]
    else el.props[key] = next
  }
  const root = element('root')
  const api = ref(null)
  const app = createRenderer({ ...nodeOps, patchProp }).createApp({
    render: () => h(forClient(UiMenu, uiMenuSource), { ...props, ref: api }),
  })
  // The server build of a component asks for this.
  app.provide(Vue.ssrContextKey, {})
  app.mount(root)
  const trigger = findAll(root, (n) => n.tag === 'span' && n.props.onClick)[0]
  return {
    api,
    trigger,
    menu: () => findAll(body, (n) => n.props?.role === 'menu')[0] || null,
    unmount: () => app.unmount(),
  }
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 0))

function listeners(target, type) {
  return target.listeners.filter((l) => l.type === type)
}

function fakeTarget(extra) {
  const target = {
    listeners: [],
    addEventListener(type, fn, capture) {
      target.listeners.push({ type, fn, capture })
    },
    removeEventListener(type, fn, capture) {
      target.listeners = target.listeners.filter(
        (l) => !(l.type === type && l.fn === fn && l.capture === capture)
      )
    },
    ...extra,
  }
  return target
}

/** Fires a `scroll` the way the browser would at the capture listener. */
function scroll(target) {
  for (const { fn } of listeners(win, 'scroll')) fn({ target })
}

// Add to playlist with 64 playlists, between the track's actions — the
// menu from issue #688.
const PLAYLISTS = Array.from({ length: 64 }, (_, i) => ({
  label: `Playlist ${i + 1}`,
  icon: 'playlist',
  action: vi.fn(),
}))
const TALL_ITEMS = [
  { label: 'Play' },
  { label: 'Play next' },
  { divider: true },
  { heading: 'Add to playlist' },
  ...PLAYLISTS,
  { label: 'New playlist' },
  { divider: true },
  { label: 'Go to artist' },
  { label: 'Move to trash', danger: true },
]

// The ⋮ of a row in the middle of a 1920×1080 window.
const MIDDLE = { left: 1836, top: 542, width: 32, height: 32 }

async function openFrom(trigger, rect = MIDDLE) {
  trigger.rect = rect
  trigger.props.onClick({ stopPropagation: () => {} })
  await settle()
}

const px = (value) => parseFloat(value)

beforeEach(() => {
  win = fakeTarget({ innerWidth: 1920, innerHeight: 1080 })
  doc = fakeTarget({ activeElement: null })
  vi.stubGlobal('window', win)
  vi.stubGlobal('document', doc)
})
afterEach(() => vi.unstubAllGlobals())

describe('UiMenu', () => {
  it('caps a menu taller than the window to the room it has', async () => {
    const { trigger, menu } = mount({ items: TALL_ITEMS })
    await openFrom(trigger)
    const el = menu()
    expect(el.naturalHeight).toBeGreaterThan(1080)
    const style = el.props.style
    // 528 px above the button beat 492 below it: up there, scrolling.
    expect(style.maxHeight).toBe('528px')
    expect(px(style.top)).toBe(8)
    expect(px(style.top) + el.offsetHeight).toBe(MIDDLE.top - 6)
    // Lined up with the button's end once the scrollbar took its width.
    expect(px(style.left) + el.offsetWidth).toBe(MIDDLE.left + MIDDLE.width)
    expect(style.transformOrigin).toBe('bottom right')
    expect(el.props.class).toContain('overflow-y-auto')
    expect(el.props.class).toContain('overscroll-contain')
    // The first entry has focus, without scrolling anything.
    expect(doc.activeElement.tag).toBe('button')
    expect(doc.activeElement.focused).toEqual({ preventScroll: true })
  })

  it('opens a short menu below its button, as before', async () => {
    const { trigger, menu } = mount({
      items: [{ label: 'Hide album' }, { label: 'Play' }],
    })
    await openFrom(trigger, { left: 493, top: 322, width: 36, height: 36 })
    const style = menu().props.style
    expect(px(style.top)).toBe(364)
    expect(px(style.left)).toBe(493 + 36 - WIDTH)
    expect(style.transformOrigin).toBe('top right')
    expect(menu().offsetHeight).toBe(92)
  })

  it('keeps a right-click menu near the bottom on screen', async () => {
    const { api, menu } = mount({ items: TALL_ITEMS })
    const event = { clientX: 488, clientY: 1006, preventDefault: vi.fn() }
    api.value.openAt(event)
    await settle()
    expect(event.preventDefault).toHaveBeenCalled()
    const el = menu()
    const top = px(el.props.style.top)
    expect(top).toBe(8)
    expect(top + el.offsetHeight).toBe(1006 - 6)
    expect(px(el.props.style.left)).toBe(488)
  })

  it('stays open while its own items scroll, not when the page does', async () => {
    const { trigger, menu } = mount({ items: TALL_ITEMS })
    await openFrom(trigger)
    expect(listeners(win, 'scroll')).toHaveLength(1)
    expect(listeners(win, 'scroll')[0].capture).toBe(true)

    scroll(menu())
    scroll(findAll(menu(), (n) => n.tag === 'button').at(-1))
    await settle()
    expect(menu()).not.toBe(null)

    scroll({ nodeName: '#document' })
    await settle()
    expect(menu()).toBe(null)
    expect(listeners(win, 'scroll')).toHaveLength(0)
    expect(listeners(win, 'resize')).toHaveLength(0)
    expect(listeners(doc, 'pointerdown')).toHaveLength(0)
  })

  it('still closes on a scroll of a list beside it, and on resize', async () => {
    const { trigger, menu } = mount({ items: TALL_ITEMS })
    await openFrom(trigger)
    scroll(element('div'))
    await settle()
    expect(menu()).toBe(null)

    await openFrom(trigger)
    expect(menu()).not.toBe(null)
    for (const { fn } of listeners(win, 'resize')) fn()
    await settle()
    expect(menu()).toBe(null)
  })

  it('scrolls the entry the arrow keys reach into view', async () => {
    const { trigger, menu } = mount({ items: TALL_ITEMS })
    await openFrom(trigger)
    const buttons = findAll(menu(), (n) => n.tag === 'button')
    const key = (name) =>
      menu().props.onKeydown({ key: name, preventDefault: vi.fn() })

    key('ArrowDown')
    expect(doc.activeElement).toBe(buttons[1])
    expect(buttons[1].focused).toEqual({ preventScroll: true })
    expect(buttons[1].scrolledIntoView).toEqual({ block: 'nearest' })

    key('End')
    expect(doc.activeElement.props.class).toContain('text-danger')
    expect(doc.activeElement.scrolledIntoView).toEqual({ block: 'nearest' })
    key('ArrowDown')
    expect(doc.activeElement).toBe(buttons[0])
    key('ArrowUp')
    expect(doc.activeElement).toBe(buttons.at(-1))
    key('Home')
    expect(doc.activeElement).toBe(buttons[0])
  })
})
