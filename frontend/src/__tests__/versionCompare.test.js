import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw, nextTick, ref } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

const mocks = vi.hoisted(() => ({
  resolve: vi.fn(),
  player: null,
}))
globalThis.__vueH = h
vi.mock('/src/model/streamResolve', () => ({
  resolveTrackUrl: mocks.resolve,
}))
vi.mock('/src/model/player', () => ({ usePlayer: () => mocks.player }))
vi.mock('/src/model/musicPolicy', async () => {
  const { ref: flag } = await import('vue')
  return { libraryOnly: flag(false) }
})
vi.mock('/src/components/ui/UiButton.vue', () => ({
  default: {
    inheritAttrs: true,
    render() {
      return globalThis.__vueH('button', null, this.$slots.default?.())
    },
  },
}))

import VersionCompare from '../components/library/VersionCompare.vue'
import compareSource from '../components/library/VersionCompare.vue?raw'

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
  const render = new Function('Vue', code)(Vue)
  return { ...component, ssrRender: undefined, render }
}

const client = forClient(VersionCompare, compareSource)

// An <audio> is an element with play() and pause() the test can watch.
function element(tag) {
  const node = { tag, props: {}, children: [], parent: null }
  if (tag === 'audio') {
    node.currentTime = 0
    node.duration = NaN
    node.play = vi.fn(() => Promise.resolve())
    node.pause = vi.fn()
  }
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
  const audios = () => findAll(root, (n) => n.tag === 'audio')
  return {
    root,
    mine: () => audios()[0],
    album: () => audios()[1],
    button: (label) =>
      findAll(root, (n) => n.tag === 'button' && textOf(n).trim() === label)[0],
    slider: () => findAll(root, (n) => n.props?.type === 'range')[0],
    text: () => textOf(root),
    unmount: () => app.unmount(),
  }
}

const TRACK = {
  name: 'Risingson',
  artists: ['Massive Attack'],
  song_id: '3135556',
  duration: 300,
  other_version: {
    library_file: 'Massive Attack/Mezzanine/02 - Risingson.opus',
    duration: 313.4,
    title: 'Risingson (Official Video)',
    codec: 'opus',
    bitrate: 160_000,
    sample_rate: 48000,
    source: {
      kind: 'youtube',
      id: 'abcdefghijk',
      url: 'https://www.youtube.com/watch?v=abcdefghijk',
      replaced: '',
    },
  },
}

beforeEach(() => mocks.resolve.mockReset())

function setup(extra = {}) {
  mocks.player = { isPlaying: ref(true), pause: vi.fn() }
  const onKeep = vi.fn()
  const view = mount({
    track: TRACK,
    source: 'deezer',
    canKeep: true,
    canReplace: true,
    onKeep,
    ...extra,
  })
  return { view, onKeep }
}

describe('VersionCompare', () => {
  it('shows both versions side by side', () => {
    const { view } = setup()
    const text = view.text()
    expect(text).toContain('In your library')
    expect(text).toContain('On the album (Deezer)')
    expect(text).toContain('Risingson (Official Video)')
    expect(text).toContain('5:13')
    expect(text).toContain('5:00')
    expect(text).toContain('OPUS · 160 kbps · 48 kHz')
    expect(text).toContain('YouTube video')
    expect(text).toContain(
      'Yours is 13 s longer: often the intro or outro of a music video.'
    )
    view.unmount()
  })

  it('plays both on one timeline, looking the album version up once', async () => {
    mocks.resolve.mockResolvedValue({
      url: '/api/stream/file?video_id=ATVATVATV00&duration=300',
      videoId: 'ATVATVATV00',
    })
    const { view } = setup()

    await view.button('Yours').props.onClick()
    expect(mocks.player.pause).toHaveBeenCalled()
    const mine = view.mine()
    expect(mine.play).toHaveBeenCalledTimes(1)
    mine.props.onPlay()
    mine.currentTime = 42
    mine.props.onTimeupdate()
    await nextTick()
    expect(view.slider().props.value).toBe(42)

    // The album version carries on at the same second.
    await view.button('Album version').props.onClick()
    expect(mocks.resolve).toHaveBeenCalledWith({
      artists: ['Massive Attack'],
      name: 'Risingson',
      duration: 300,
      youtube_id: '',
    })
    const album = view.album()
    expect(album.props.src).toBe(
      '/api/stream/file?video_id=ATVATVATV00&duration=300'
    )
    expect(mine.pause).toHaveBeenCalled()
    expect(album.currentTime).toBe(42)
    expect(album.play).toHaveBeenCalledTimes(1)
    album.props.onPlay()
    await nextTick()
    expect(view.text()).toContain('YouTube Music')

    // Seeking moves the one playing; back to mine at that second.
    view.slider().props.onInput({ target: { value: '120' } })
    expect(album.currentTime).toBe(120)
    await view.button('Yours').props.onClick()
    expect(mine.currentTime).toBe(120)
    expect(mocks.resolve).toHaveBeenCalledTimes(1)
    view.unmount()
  })

  it('says when YouTube Music has no album version', async () => {
    mocks.resolve.mockRejectedValueOnce(new Error('nomatch'))
    const { view } = setup()
    await view.button('Album version').props.onClick()
    await nextTick()
    expect(view.text()).toContain(
      'YouTube Music has no album version of this song at this length.'
    )
    expect(view.album()).toBeUndefined()
    view.unmount()
  })

  it('stops playing before keeping mine', async () => {
    const { view, onKeep } = setup()
    await view.button('Yours').props.onClick()
    view.button('Keep mine').props.onClick()
    expect(view.mine().pause).toHaveBeenCalled()
    expect(onKeep).toHaveBeenCalledTimes(1)
    view.unmount()
  })
})
