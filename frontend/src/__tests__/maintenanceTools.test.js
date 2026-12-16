import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw, ref } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

const mocks = vi.hoisted(() => ({
  api: {},
  ui: { toast: vi.fn() },
  admin: { value: true },
  page: { history: [], running: [], waiting: [] },
  settings: {},
}))
const stubs = vi.hoisted(() => ({
  // A plain element with its default slot inside.
  element: (tag) => ({
    __esModule: true,
    default: {
      inheritAttrs: true,
      render() {
        return globalThis.__vueH(tag, null, this.$slots?.default?.())
      },
    },
  }),
}))
globalThis.__vueH = h

vi.mock('/src/config', () => ({ default: { BASEURL: '' } }))
vi.mock('/src/model/api', () => ({ default: mocks.api }))
vi.mock('/src/model/ui', () => ({ useUi: () => mocks.ui }))
vi.mock('/src/model/player', () => ({
  usePlayer: () => ({ currentTrack: { value: null } }),
}))
vi.mock('/src/model/auth', () => ({
  useAuth: () => ({ isAdmin: mocks.admin }),
}))
vi.mock('/src/model/playerPrefs', async () => {
  const { ref } = await import('vue')
  return {
    usePlayerPrefs: () => ({
      normalizeVolume: ref(false),
      normalizationLevel: ref('normal'),
    }),
  }
})
vi.mock('/src/model/equalizer', () => ({
  useEqualizer: () => ({ supported: true }),
}))
vi.mock('/src/model/normalization', () => ({ normalizationState: 'ready' }))
vi.mock('/src/model/settings', async () => {
  const { ref } = await import('vue')
  return {
    useSettingsManager: () => ({
      settings: ref(mocks.settings),
      loaded: ref(true),
      saveRatingsOptions: async () => {},
    }),
  }
})
vi.mock('/src/model/maintenance', async () => {
  const { ref } = await import('vue')
  const waiting = await vi.importActual('/src/model/waiting')
  return {
    ...waiting,
    queueState: () => '',
    useMaintenance: () => ({
      // Kept, so a test can play the page's next poll.
      view: (mocks.view = ref(mocks.page)),
      start: (kind) => mocks.api.startMaintenance(kind),
    }),
  }
})

// Plain elements for everything but the parts under test; buttons keep
// their text and their click handler.
for (const [path, tag] of Object.entries({
  '/src/components/settings/SettingGroup.vue': 'setting-group',
  '/src/components/settings/SettingRow.vue': 'setting-row',
  '/src/components/settings/NavidromeRatings.vue': 'navidrome-ratings',
  '/src/components/ui/UiButton.vue': 'button-stub',
  '/src/components/ui/UiSwitch.vue': 'switch-stub',
  '/src/components/ui/UiSelect.vue': 'select-stub',
  '/src/components/ui/UiSegmented.vue': 'segmented',
})) {
  vi.doMock(path, () => stubs.element(tag))
}

import loudnessSource from '../components/maintenance/sections/LoudnessSection.vue?raw'
import artistSource from '../components/maintenance/sections/ArtistPicturesSection.vue?raw'
import normalizationSource from '../components/settings/NormalizationSettings.vue?raw'
import ratingsSource from '../components/maintenance/RatingsPanel.vue?raw'
import groupSource from '../components/settings/SettingGroup.vue?raw'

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

function element(tag) {
  return markRaw({ tag, props: {}, children: [], parent: null })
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
const buttonWith = (root, text) =>
  findAll(root, (n) => n.tag === 'button-stub' && textOf(n).includes(text))[0]

let app
function renderRoot(render) {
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
  app = createRenderer({ ...nodeOps, patchProp }).createApp({ render })
  app.provide(Vue.ssrContextKey, {})
  app.mount(root)
  return root
}

async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 0))
  await Vue.nextTick()
}

async function mount(path, source) {
  const { default: component } = await import(/* @vite-ignore */ path)
  const root = renderRoot(() => h(forClient(component, source)))
  await settle()
  return root
}

beforeEach(() => {
  vi.resetModules()
  for (const key of Object.keys(mocks.api)) delete mocks.api[key]
  mocks.admin.value = true
  mocks.page = { history: [], running: [], waiting: [] }
  mocks.settings = {
    navidrome: { enabled: true },
    navidrome_ratings: {
      repeat: 'off',
      skip_rated: false,
      skip_starred: false,
      grading: 'a',
    },
  }
  mocks.ui.toast.mockClear()
  Object.assign(mocks.api, {
    getLoudnessStatus: vi.fn(async () => ({
      data: { active: false, done: 3, total: 10, failed: 0, pending: false },
    })),
    controlLoudness: vi.fn(async () => ({
      status: 200,
      data: { active: true, done: 0, total: 10, failed: 0 },
    })),
    startMaintenance: vi.fn(async () => ({ status: 200, data: {} })),
    getSettings: vi.fn(async () => ({
      data: {
        download_cover_art_artist: true,
        download_cover_art_artist_banner: false,
      },
    })),
  })
})

afterEach(() => {
  app?.unmount()
  app = null
})

describe('Loudness, Ratings and Artist pictures sections', () => {
  it('settings keep playback normalization for everyone', async () => {
    mocks.admin.value = false
    const root = await mount(
      '../components/settings/NormalizationSettings.vue',
      normalizationSource
    )
    expect(findAll(root, (n) => n.tag === 'switch-stub')).toHaveLength(1)
    expect(buttonWith(root, 'Analyze library')).toBeUndefined()
    expect(mocks.api.getLoudnessStatus).not.toHaveBeenCalled()
    // An admin does not get the analysis here either: it moved.
    app.unmount()
    mocks.admin.value = true
    const admin = await mount(
      '../components/settings/NormalizationSettings.vue',
      normalizationSource
    )
    expect(buttonWith(admin, 'Analyze library')).toBeUndefined()
  })

  it('loudness section starts the analysis', async () => {
    const root = await mount(
      '../components/maintenance/sections/LoudnessSection.vue',
      loudnessSource
    )
    expect(textOf(root)).toContain('3 / 10 analyzed')
    buttonWith(root, 'Analyze library').props.onClick()
    await settle()
    expect(mocks.api.controlLoudness).toHaveBeenCalledWith('start')
  })

  it('loudness body reads again when a run starts elsewhere', async () => {
    await mount(
      '../components/maintenance/sections/LoudnessSection.vue',
      loudnessSource
    )
    expect(mocks.api.getLoudnessStatus).toHaveBeenCalledTimes(1)
    // Started from the queue board: the page's view shows it first.
    mocks.view.value = {
      history: [],
      waiting: [],
      running: [{ section: 'loudness', done: 1, total: 10 }],
    }
    await settle()
    expect(mocks.api.getLoudnessStatus).toHaveBeenCalledTimes(2)
  })

  it('artist pictures section shows the last sharpen and starts one', async () => {
    mocks.page.history = [
      {
        kind: 'doctor_health',
        state: 'done',
        finished_at: '2026-01-01T00:00:00Z',
      },
      {
        kind: 'artist_art_sharpen',
        state: 'done',
        finished_at: '2026-12-10T08:30:00Z',
      },
    ]
    const root = await mount(
      '../components/maintenance/sections/ArtistPicturesSection.vue',
      artistSource
    )
    const last = findAll(
      root,
      (n) => n.props?.['data-last-sharpen'] !== undefined
    )[0]
    expect(textOf(last)).toContain('Finished')
    expect(textOf(last)).toContain(
      new Date('2026-12-10T08:30:00Z').toLocaleString()
    )
    expect(textOf(root)).toContain('Runs by itself once a day.')
    // The two download settings, read only.
    expect(textOf(root)).toContain('Automatically get artist photos')
    expect(
      textOf(findAll(root, (n) => n.props?.['data-photos'] !== undefined)[0])
    ).toBe('On')
    expect(
      textOf(findAll(root, (n) => n.props?.['data-banners'] !== undefined)[0])
    ).toBe('Off')
    buttonWith(root, 'Sharpen now').props.onClick()
    await settle()
    expect(mocks.api.startMaintenance).toHaveBeenCalledWith(
      'artist_art_sharpen'
    )
  })

  it('artist pictures section says when a start waits in line', async () => {
    mocks.api.startMaintenance = vi.fn(async () => ({
      status: 202,
      data: { waiting: true, position: 2 },
    }))
    const root = await mount(
      '../components/maintenance/sections/ArtistPicturesSection.vue',
      artistSource
    )
    expect(textOf(root)).toContain('No run in the recent list.')
    buttonWith(root, 'Sharpen now').props.onClick()
    await settle()
    expect(mocks.ui.toast).toHaveBeenCalledTimes(1)
    expect(mocks.ui.toast.mock.calls[0][0]).toContain('2')
  })

  it('ratings section has no doubled title', async () => {
    // The real group, which shows an h3 when given a title.
    vi.doMock('/src/components/settings/SettingGroup.vue', async () => {
      const { default: actual } = await vi.importActual(
        '/src/components/settings/SettingGroup.vue'
      )
      return { default: forClient(actual, groupSource) }
    })
    const root = await mount(
      '../components/maintenance/RatingsPanel.vue',
      ratingsSource
    )
    expect(findAll(root, (n) => /^h[1-6]$/.test(n.tag))).toEqual([])
    expect(textOf(root)).not.toContain('Ratings from Deezer')
    // The intro stays, as a plain line.
    expect(textOf(root)).toContain('Gives your songs in Navidrome')
  })
})
