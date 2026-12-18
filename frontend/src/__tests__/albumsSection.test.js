import { describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw, nextTick } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

const mocks = vi.hoisted(() => ({
  api: {
    doctorAlbumsDownload: vi.fn(),
    doctorAlbumsIgnore: vi.fn(),
    doctorAlbumsIgnoreReset: vi.fn(),
    forgetAlbumVersions: vi.fn(),
  },
  ui: { confirm: vi.fn(), toast: vi.fn() },
  push: vi.fn(),
}))
// Child components: plain elements, so their props and listeners land on
// the element (attribute fallthrough) and the tests can call them.
const stubs = vi.hoisted(() => {
  const element = (tag) => ({
    default: {
      inheritAttrs: true,
      render() {
        return this.$slots?.default
          ? globalThis.__vueH(tag, null, this.$slots.default())
          : globalThis.__vueH(tag)
      },
    },
  })
  return { element }
})
globalThis.__vueH = h
vi.mock('/src/model/api', () => ({ default: mocks.api }))
vi.mock('/src/model/ui', () => ({ useUi: () => mocks.ui }))
vi.mock('/src/model/player', () => ({
  usePlayer: () => ({ currentTrack: { value: null } }),
}))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: mocks.push }) }))
vi.mock('/src/components/ui/UiBadge.vue', () => stubs.element('badge'))
vi.mock('/src/components/ui/UiButton.vue', () => stubs.element('button'))
vi.mock('/src/components/ui/UiSelect.vue', () => stubs.element('select'))
vi.mock('/src/components/ui/UiSegmented.vue', () => stubs.element('segmented'))
vi.mock('/src/components/settings/SettingRow.vue', () =>
  stubs.element('setting-row')
)
vi.mock('/src/components/maintenance/doctor/CheckLine.vue', () =>
  stubs.element('check-line')
)
vi.mock('/src/components/maintenance/doctor/DoctorSection.vue', () =>
  stubs.element('section')
)
vi.mock('/src/components/maintenance/doctor/IncompleteAlbumRow.vue', () =>
  stubs.element('album-row')
)
vi.mock('/src/components/library/CompleteAlbumDialog.vue', () =>
  stubs.element('complete-album')
)

import AlbumsSection from '../components/maintenance/doctor/AlbumsSection.vue'
import sectionSource from '../components/maintenance/doctor/AlbumsSection.vue?raw'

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

const client = forClient(AlbumsSection, sectionSource)

// `v-model` on a checkbox listens on the element itself.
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
  const state = Vue.reactive({ ...props })
  const app = createRenderer({ ...nodeOps, patchProp }).createApp({
    render: () => h(client, state),
  })
  app.provide(Vue.ssrContextKey, {})
  app.mount(root)
  return {
    root,
    state,
    rows: () => findAll(root, (n) => n.tag === 'album-row'),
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
    text: () => textOf(root),
    unmount: () => app.unmount(),
  }
}

const album = (key, missing, extra = {}) => ({
  key,
  artist: `Artist ${key}`,
  title: `Album ${key}`,
  owned: 2,
  total: 2 + missing,
  missing,
  edition: { source: 'deezer', id: `e${key}`, title: `Album ${key}` },
  ...extra,
})

const found = () => ({
  scanned_at: '2026-12-04T10:00:00Z',
  scope: { min_songs: 2, compilations: true },
  albums: [album('a', 1), album('b', 4), album('c', 2, { queued: 2 })],
  counts: {
    albums: 9,
    in_scope: 6,
    incomplete: 3,
    complete: 2,
    not_found: 1,
    failed: 0,
    ignored: 0,
    left: 0,
  },
  failed: [],
  lookups: { looked_up: 1, kept: 5, requests: 3 },
})

describe('AlbumsSection', () => {
  it('lists the albums and checks with the scope picked', () => {
    const onScan = vi.fn()
    const section = mount({ found: found(), onScan })
    expect(section.rows().map((r) => r.props.album.key)).toEqual([
      'a',
      'b',
      'c',
    ])
    expect(section.text()).toContain('Checked 6 albums')
    expect(section.text()).not.toContain('closest to complete')
    // The last check's scope is where the next one starts.
    section.button('Check albums').props.onClick()
    expect(onScan).toHaveBeenCalledWith({ min_songs: 2, compilations: true })
    section.unmount()
  })

  it('says when the check lists only the albums closest to complete', () => {
    const many = { ...found(), counts: { ...found().counts, incomplete: 800 } }
    const section = mount({ found: many })
    expect(section.text()).toContain('Listed: the 3 closest to complete.')
    section.unmount()
  })

  it('downloads what the picked albums lack after a confirmation', async () => {
    const onUpdate = vi.fn()
    mocks.ui.confirm.mockResolvedValue(true)
    mocks.api.doctorAlbumsDownload.mockResolvedValue({
      data: {
        queued: 5,
        albums: 2,
        album_songs: { a: 1, b: 4 },
        skipped_owned: 0,
        failed: [],
      },
    })
    const section = mount({ found: found(), 'onUpdate:found': onUpdate })
    expect(section.text()).not.toContain('missing songs:')

    section.selectAll().props.onChange({ target: { checked: true } })
    await nextTick()
    expect(section.text()).toContain('2 albums · missing songs: 5')

    await section.button('Download 5 missing songs').props.onClick()
    await nextTick()
    await nextTick()
    expect(mocks.ui.confirm).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.stringContaining('Songs to download: 5, from albums: 2'),
      })
    )
    expect(mocks.api.doctorAlbumsDownload).toHaveBeenCalledWith([
      {
        artist: 'Artist a',
        album: 'Album a',
        edition: { source: 'deezer', id: 'ea' },
      },
      {
        artist: 'Artist b',
        album: 'Album b',
        edition: { source: 'deezer', id: 'eb' },
      },
    ])
    const next = onUpdate.mock.calls.at(-1)[0]
    expect(next.albums.map((a) => a.queued)).toEqual([1, 4, 2])
    const [text, options] = mocks.ui.toast.mock.calls.at(-1)
    expect(text).toBe('Songs queued: 5 (albums: 2).')
    options.action.run()
    expect(mocks.push).toHaveBeenCalledWith({ name: 'Queue' })
    section.unmount()
  })

  it('sets an album aside, and reviews one in the Complete album dialog', async () => {
    const onUpdate = vi.fn()
    mocks.api.doctorAlbumsIgnore.mockResolvedValue({ data: { ignored: 1 } })
    const section = mount({ found: found(), 'onUpdate:found': onUpdate })
    const [first, second] = section.rows()

    await second.props.onIgnore()
    expect(mocks.api.doctorAlbumsIgnore).toHaveBeenCalledWith([
      { artist: 'Artist b', album: 'Album b' },
    ])
    const next = onUpdate.mock.calls.at(-1)[0]
    expect(next.albums.map((a) => a.key)).toEqual(['a', 'c'])
    expect(next.counts.ignored).toBe(1)

    first.props.onReview()
    await nextTick()
    const dialog = findAll(section.root, (n) => n.tag === 'complete-album')[0]
    expect(dialog.props.open).toBe(true)
    expect(dialog.props.album).toEqual({ artist: 'Artist a', title: 'Album a' })
    // Songs queued from the dialog show on the row.
    dialog.props.onQueued(1)
    expect(onUpdate.mock.calls.at(-1)[0].albums[0].queued).toBe(1)
    section.unmount()
  })

  const settingLabels = (section) =>
    findAll(section.root, (n) => n.tag === 'setting-row').map(
      (n) => n.props.label
    )

  // "c" lacks songs and has one in another version; "d" only has one in
  // another version: to check, not incomplete.
  const withOthers = () => {
    const base = found()
    const c = {
      ...base.albums[2],
      verdict: 'incomplete',
      other_version: 1,
      other_at: [0],
      other_files: ['C/c.mp3'],
    }
    const d = album('d', 0, {
      verdict: 'to_check',
      other_version: 1,
      other_at: [1],
      other_files: ['D/d.mp3'],
    })
    return {
      ...base,
      albums: [base.albums[0], base.albums[1], c],
      to_check: [c, d],
      counts: { ...base.counts, to_check: 1, other_versions: 2, kept: 0 },
    }
  }

  it('compares songs in another version in their own view', async () => {
    const section = mount({ found: withOthers() })
    const toggle = findAll(section.root, (n) => n.tag === 'segmented')[0]
    expect(toggle.props.options.map((o) => o.label)).toEqual([
      'Missing songs (3)',
      'Other versions (2)',
    ])
    expect(section.rows().map((r) => r.props.album.key)).toEqual([
      'a',
      'b',
      'c',
    ])

    toggle.props['onUpdate:modelValue']('other')
    await nextTick()
    const rows = section.rows()
    expect(rows.map((r) => [r.props.album.key, r.props.view])).toEqual([
      ['c', 'other'],
      ['d', 'other'],
    ])
    // Nothing to tick here.
    expect(section.selectAll()).toBeUndefined()

    rows[1].props.onReview()
    await nextTick()
    const dialog = findAll(section.root, (n) => n.tag === 'complete-album')[0]
    expect(dialog.props.album).toEqual({ artist: 'Artist d', title: 'Album d' })
    expect(dialog.props.focus).toBe('other')

    // Kept in its own version: "d" is complete and leaves the list at once.
    dialog.props.onKept('D/d.mp3')
    await nextTick()
    expect(section.rows().map((r) => r.props.album.key)).toEqual(['c'])
    expect(settingLabels(section)).toContain('Kept in your version: 1 song')
    // Compared again (undo): it is back.
    dialog.props.onForgot('D/d.mp3')
    await nextTick()
    expect(section.rows().map((r) => r.props.album.key)).toEqual(['c', 'd'])
    section.unmount()
  })

  it('offers every kept song for comparing again, then checks', async () => {
    const onScan = vi.fn()
    mocks.api.forgetAlbumVersions.mockResolvedValue({ data: { forgotten: 2 } })
    const base = withOthers()
    const section = mount({
      found: { ...base, counts: { ...base.counts, kept: 2 } },
      onScan,
    })
    expect(settingLabels(section)).toContain('Kept in your version: 2 songs')
    await section.button('Compare them again').props.onClick()
    expect(mocks.api.forgetAlbumVersions).toHaveBeenCalledWith({ all: true })
    expect(onScan).toHaveBeenCalledWith({ min_songs: 2, compilations: true })
    section.unmount()
  })
})
