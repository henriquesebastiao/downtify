import { describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw, nextTick } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

const mocks = vi.hoisted(() => ({
  api: {
    getFlaggedMusicVideos: vi.fn(),
    removeFlaggedMusicVideos: vi.fn(),
    keepFlaggedMusicVideos: vi.fn(),
  },
}))
// Child components: plain elements, so their props and listeners land on
// the element (attribute fallthrough) and the tests can call them.
const stubs = vi.hoisted(() => {
  const element = (tag) => ({
    default: {
      inheritAttrs: true,
      render() {
        const slots = this.$slots || {}
        const children = [slots.default?.(), slots.footer?.()]
          .flat()
          .filter(Boolean)
        return globalThis.__vueH(tag, null, children)
      },
    },
  })
  return { element }
})
globalThis.__vueH = h
vi.mock('/src/model/api', () => ({ default: mocks.api }))
vi.mock('/src/components/ui/AppIcon.vue', () => stubs.element('icon'))
vi.mock('/src/components/ui/UiBadge.vue', () => stubs.element('badge'))
vi.mock('/src/components/ui/UiButton.vue', () => stubs.element('button'))
vi.mock('/src/components/ui/UiModal.vue', () => stubs.element('modal'))
vi.mock('/src/components/ui/UiSkeletonRows.vue', () =>
  stubs.element('skeleton')
)

import Dialog from '../components/maintenance/MusicVideoChecksDialog.vue'
import dialogSource from '../components/maintenance/MusicVideoChecksDialog.vue?raw'

// Vitest builds the component for the server here (Node, no DOM): give it
// back its template as a browser render function.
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
  const render = new Function('Vue', code)({
    ...Vue,
    Transition: (_, { slots }) => slots.default?.(),
  })
  return { ...component, ssrRender: undefined, render }
}

const client = forClient(Dialog, dialogSource)

function element(tag) {
  const node = { tag, props: {}, children: [], parent: null, listeners: {} }
  node.addEventListener = (type, fn) => (node.listeners[type] = fn)
  node.removeEventListener = (type) => delete node.listeners[type]
  return markRaw(node)
}

function findAll(node, test, found = []) {
  if (test(node)) found.push(node)
  for (const child of node.children || []) findAll(child, test, found)
  return found
}

function textOf(node) {
  if (node.text !== undefined) return node.text
  return (node.children || []).map(textOf).join('')
}

function mount(props) {
  const nodeOps = {
    createElement: element,
    createText: (text) => ({ text, parent: null }),
    createComment: (text) => ({ comment: text, parent: null }),
    setText: (node, text) => (node.text = text),
    setElementText: (node, text) => (node.children = [{ text, parent: node }]),
    parentNode: (node) => node.parent,
    nextSibling: (node) =>
      node.parent?.children[node.parent.children.indexOf(node) + 1] || null,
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
  const app = createRenderer({ ...nodeOps, patchProp }).createApp({
    render: () => h(client, props),
  })
  app.provide(Vue.ssrContextKey, {})
  app.mount(root)
  return {
    root,
    button: (label) =>
      findAll(
        root,
        (n) => n.tag === 'button' && textOf(n).trim().startsWith(label)
      )[0],
    selectAll: () =>
      findAll(
        root,
        (n) =>
          n.tag === 'input' &&
          n.props.type === 'checkbox' &&
          textOf(n.parent).includes('Select all')
      )[0],
    badges: () => findAll(root, (n) => n.tag === 'badge').map(textOf),
    text: () => textOf(root),
    unmount: () => app.unmount(),
  }
}

const settle = async () => {
  for (let i = 0; i < 4; i += 1) await nextTick()
}

const FLAGGED = [
  {
    file: 'a.mp3',
    video: 'a-video.mp4',
    video_id: 'aaaaaaaaaaa',
    video_title: 'Meine Lieben (Drum Playthrough)',
    kind: 'other',
    song_title: 'Meine Lieben',
    song_artist: 'Kanonenfieber',
    album: 'Soldatenschicksale',
  },
  {
    file: 'b.mp3',
    video: 'b-video.mp4',
    video_id: 'bbbbbbbbbbb',
    video_title: 'Heile, Heile Segen (Official Audio)',
    kind: 'audio',
    song_title: 'Heile, Heile Segen',
    song_artist: 'Mono Inc.',
    album: '',
  },
]

function opened(onLookup = vi.fn(), onChanged = vi.fn()) {
  mocks.api.getFlaggedMusicVideos.mockResolvedValue({
    data: { total: 2, flagged: FLAGGED },
  })
  return mount({ open: true, onLookup, onChanged })
}

describe('MusicVideoChecksDialog', () => {
  it('lists the saved videos a check flagged, saying why', async () => {
    const dialog = opened()
    await settle()

    expect(dialog.text()).toContain('Meine Lieben')
    expect(dialog.text()).toContain('Meine Lieben (Drum Playthrough)')
    expect(dialog.text()).toContain('Heile, Heile Segen (Official Audio)')
    expect(dialog.badges().map((b) => b.trim())).toEqual([
      'Playthrough or the like',
      'Audio only',
    ])
    // Nothing is picked yet: every action waits for a tick.
    expect(dialog.button('Remove video').props.disabled).toBe(true)
    dialog.unmount()
  })

  it('removes the picked videos and looks for others', async () => {
    const onLookup = vi.fn()
    const onChanged = vi.fn()
    mocks.api.removeFlaggedMusicVideos.mockResolvedValue({
      data: { removed: 2, flagged: 0 },
    })
    const dialog = opened(onLookup, onChanged)
    await settle()

    dialog.selectAll().props.onChange({ target: { checked: true } })
    await settle()
    dialog.button('Look for another').props.onClick()
    await settle()

    expect(mocks.api.removeFlaggedMusicVideos).toHaveBeenCalledWith({
      files: ['a.mp3', 'b.mp3'],
    })
    expect(onLookup).toHaveBeenCalledWith(['a.mp3', 'b.mp3'])
    expect(onChanged).toHaveBeenCalled()
    expect(dialog.text()).toContain('Nothing to look at.')
    dialog.unmount()
  })

  it('keeps the picked videos without looking again', async () => {
    const onLookup = vi.fn()
    mocks.api.keepFlaggedMusicVideos.mockResolvedValue({
      data: { kept: 2, flagged: 0 },
    })
    const dialog = opened(onLookup)
    await settle()

    dialog.selectAll().props.onChange({ target: { checked: true } })
    await settle()
    dialog.button('Keep').props.onClick()
    await settle()

    expect(mocks.api.keepFlaggedMusicVideos).toHaveBeenCalledWith({
      files: ['a.mp3', 'b.mp3'],
    })
    expect(onLookup).not.toHaveBeenCalled()
    dialog.unmount()
  })

  it('says what went wrong and keeps the list', async () => {
    mocks.api.removeFlaggedMusicVideos.mockRejectedValue({
      response: { data: { detail: 'Music videos are not available' } },
    })
    const dialog = opened()
    await settle()

    dialog.selectAll().props.onChange({ target: { checked: true } })
    await settle()
    dialog.button('Remove video').props.onClick()
    await settle()

    expect(dialog.text()).toContain('Music videos are not available')
    expect(dialog.text()).toContain('Meine Lieben (Drum Playthrough)')
    dialog.unmount()
  })
})
