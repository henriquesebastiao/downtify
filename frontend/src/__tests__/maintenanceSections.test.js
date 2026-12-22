import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw, onMounted } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

const stubs = vi.hoisted(() => ({
  element: (tag) => ({
    // A real module to defineAsyncComponent, which takes its default.
    __esModule: true,
    default: {
      inheritAttrs: true,
      render() {
        return this.$slots?.default
          ? globalThis.__vueH(tag, null, this.$slots.default())
          : globalThis.__vueH(tag)
      },
    },
  }),
}))
globalThis.__vueH = h
vi.mock('/src/components/ui/UiBadge.vue', () => stubs.element('badge'))
vi.mock('/src/components/ui/AppIcon.vue', () => stubs.element('icon'))

// The Maintenance page, with everything but its sections stubbed.
for (const [path, tag] of Object.entries({
  '/src/components/library/PageHeader.vue': 'page-header',
  '/src/components/maintenance/MemoryPanel.vue': 'memory-panel',
  '/src/components/maintenance/QueueBoard.vue': 'queue-board',
  '/src/components/maintenance/RatingsPanel.vue': 'ratings-panel',
  '/src/components/maintenance/RecentList.vue': 'recent-list',
  '/src/components/maintenance/SectionChips.vue': 'section-chips',
  '/src/components/maintenance/SlskdSettingsLine.vue': 'slskd-line',
  '/src/components/maintenance/sections/UpgradeSection.vue': 'upgrade-body',
  '/src/components/maintenance/sections/YoutubeUpgradeSection.vue':
    'youtube-body',
  '/src/components/maintenance/sections/LowBitrateSection.vue': 'low-body',
  '/src/components/maintenance/sections/DoctorChecks.vue': 'doctor-body',
  '/src/components/maintenance/sections/AiHelperSection.vue': 'ai-helper-body',
  '/src/components/ui/UiButton.vue': 'button-stub',
  '/src/components/ui/UiEmpty.vue': 'empty',
  '/src/components/ui/UiPanel.vue': 'panel',
  '/src/components/ui/UiPanelSkeleton.vue': 'skeleton',
})) {
  vi.doMock(path, () => stubs.element(tag))
}
// Built for the browser, like the section mounted on its own below.
async function clientSection() {
  const { default: actual } = await vi.importActual(
    '/src/components/maintenance/MaintenanceSection.vue'
  )
  const { default: source } =
    await import('/src/components/maintenance/MaintenanceSection.vue?raw')
  return { default: forClient(actual, source) }
}
vi.mock('/src/components/maintenance/MaintenanceSection.vue', clientSection)
const page = vi.hoisted(() => ({ view: null }))
vi.mock('/src/model/maintenance', async () => {
  const { ref } = await import('vue')
  return {
    useMaintenance: () => ({
      view: ref(page.view),
      loading: ref(false),
      failed: ref(false),
      load: () => {},
    }),
    isWaiting: () => false,
    notifyWaiting: () => {},
    queueState: () => '',
  }
})
vi.mock('/src/model/auth', async () => {
  const { ref } = await import('vue')
  return { useAuth: () => ({ isAdmin: ref(true) }) }
})
vi.mock('/src/model/ui', () => ({ useUi: () => ({ toast: () => {} }) }))
vi.mock('/src/model/api', () => ({ default: {} }))
vi.mock('/src/model/settings', () => ({
  useSettingsManager: () => ({ settings: { value: {} } }),
}))
vi.mock('vue-router', () => ({
  useRoute: () => ({ hash: '' }),
  useRouter: () => ({ afterEach: () => () => {} }),
  isNavigationFailure: () => false,
  NavigationFailureType: { duplicated: 16 },
}))

import MaintenanceSection from '../components/maintenance/MaintenanceSection.vue'
import sectionSource from '../components/maintenance/MaintenanceSection.vue?raw'
import viewSource from '../views/MaintenanceView.vue?raw'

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
  const render = new Function('Vue', code)({ ...Vue })
  return { ...component, ssrRender: undefined, render }
}
const client = forClient(MaintenanceSection, sectionSource)

function element(tag) {
  const node = { tag, props: {}, children: [], parent: null }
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

function mount(props, body) {
  return renderRoot(() => h(client, props, { default: () => h(body) }))
}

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
  const app = createRenderer({ ...nodeOps, patchProp }).createApp({
    render,
  })
  app.provide(Vue.ssrContextKey, {})
  app.mount(root)
  const header = () => findAll(root, (n) => n.tag === 'button')[0]
  return { root, header, text: () => textOf(root) }
}

let mounted
const Body = {
  setup() {
    onMounted(() => mounted())
    return () => h('p', 'body text')
  },
}

// The section bodies load on first open (async components): let their
// imports resolve and the page render them.
async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 0))
  await Vue.nextTick()
}

function fakeStorage() {
  const data = new Map()
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
    removeItem: (k) => data.delete(k),
    clear: () => data.clear(),
  }
}

beforeEach(() => {
  vi.stubGlobal('localStorage', fakeStorage())
  vi.resetModules()
  // Again after the reset, so the page's section reads the same fresh
  // open state as the page.
  vi.doMock('/src/components/maintenance/MaintenanceSection.vue', clientSection)
  mounted = vi.fn()
})

describe('MaintenanceSection', () => {
  it('closed section does not mount its body', async () => {
    const section = mount({ id: 'low-bitrate', title: 'Low bitrate' }, Body)
    expect(mounted).toHaveBeenCalledTimes(0)
    section.header().props.onClick()
    await Vue.nextTick()
    expect(mounted).toHaveBeenCalledTimes(1)
  })

  it('header shows the summary while closed', () => {
    const section = mount(
      { id: 'memory', title: 'Memory', summary: '3 to merge' },
      Body
    )
    expect(section.text()).toContain('3 to merge')
    expect(section.header().props['aria-expanded']).toBe(false)
  })
})

describe('maintenanceSections model', () => {
  it('open state is remembered', async () => {
    let model = await import('../model/maintenanceSections')
    model.setOpen('low-bitrate', true)
    vi.resetModules()
    model = await import('../model/maintenanceSections')
    expect(model.isOpen('low-bitrate')).toBe(true)
    expect(localStorage.getItem('downtify.maintenance.open')).toBe(
      '{"low-bitrate":true}'
    )
  })

  it('SECTIONS lists every section in page order', async () => {
    const model = await import('../model/maintenanceSections')
    const ids = [
      'queue',
      'memory',
      'library-upgrade',
      'youtube-upgrade',
      'low-bitrate',
      'doctor',
      'loudness',
      'ratings',
      'artist-pictures',
      'ai-helper',
    ]
    expect(model.SECTION_IDS).toEqual(ids)
    expect(model.SECTIONS.map((s) => s.id)).toEqual(ids)
    expect(model.SECTIONS.filter((s) => !s.subEntry).map((s) => s.id)).toEqual([
      'memory',
    ])
    expect(model.SECTIONS.find((s) => s.id === 'queue').labelKey).toBe(
      'maintenance.boardTitle'
    )
    expect(model.SECTIONS.find((s) => s.id === 'doctor').labelKey).toBe(
      'doctor.title'
    )
  })

  it('#doctor opens the doctor section', async () => {
    const model = await import('../model/maintenanceSections')
    expect(model.openFromHash('#doctor')).toBe('doctor')
    expect(model.isOpen('doctor')).toBe(true)
  })

  it('unknown id is ignored', async () => {
    const model = await import('../model/maintenanceSections')
    expect(model.openFromHash('#nothing')).toBeNull()
    expect(model.isOpen('nothing')).toBe(false)
    expect(model.openFromHash('#low-bitrate')).toBe('low-bitrate')
    expect(model.isOpen('low-bitrate')).toBe(true)
    expect(model.openFromHash('#queue')).toBe('queue')
    model.setOpen('queue', false)
    expect(model.isOpen('queue')).toBe(true)
    expect(localStorage.getItem('downtify.maintenance.open')).toBe(
      '{"low-bitrate":true}'
    )
  })

  it('auto-open happens once per run key', async () => {
    const model = await import('../model/maintenanceSections')
    const run = { section: 'youtube-upgrade', key: 'youtube_upgrade:1' }
    model.autoOpen([run])
    expect(model.isOpen('youtube-upgrade')).toBe(true)
    model.setOpen('youtube-upgrade', false)
    model.autoOpen([run])
    expect(model.isOpen('youtube-upgrade')).toBe(false)
    model.autoOpen([{ ...run, key: 'youtube_upgrade:2' }])
    expect(model.isOpen('youtube-upgrade')).toBe(true)
  })

  it('hand fixes do not open their section', async () => {
    const model = await import('../model/maintenanceSections')
    model.autoOpen([
      { section: 'doctor', key: 'run:m1', run_id: 'm1', hand_fix: true },
      { section: 'doctor', key: 'run:m2', run_id: 'm2', hand_fix: true },
    ])
    expect(model.isOpen('doctor')).toBe(false)
    model.autoOpen([{ section: 'doctor', key: 'run:h1', run_id: 'h1' }])
    expect(model.isOpen('doctor')).toBe(true)
  })

  it('one run opens its section once, under either of its keys', async () => {
    const model = await import('../model/maintenanceSections')
    // Started, its task not seen yet; then under the task's own key.
    model.autoOpen([{ section: 'low-bitrate', key: 'run:r1', run_id: 'r1' }])
    expect(model.isOpen('low-bitrate')).toBe(true)
    model.setOpen('low-bitrate', false)
    model.autoOpen([
      { section: 'low-bitrate', key: 'low_bitrate:9', run_id: 'r1' },
    ])
    expect(model.isOpen('low-bitrate')).toBe(false)
  })

  it('a paused run says paused, not running', async () => {
    const model = await import('../model/maintenanceSections')
    const view = {
      running: [
        { section: 'library-upgrade', done: 3, total: 20, paused: true },
      ],
    }
    expect(model.sectionStatus(view, 'library-upgrade')).toEqual({
      state: 'paused',
      percent: 15,
    })
  })
})

function pageView(over = {}) {
  return {
    running: [],
    waiting: [],
    interrupted: [],
    startable: [],
    history: [],
    memory: {},
    recommendation: null,
    sections: {
      'library-upgrade': { count: null },
      'youtube-upgrade': { count: null },
      'low-bitrate': { count: null },
    },
    ...over,
  }
}

async function mountPage(view) {
  page.view = view
  const { default: component } = await import('../views/MaintenanceView.vue')
  const r = renderRoot(() => h(forClient(component, viewSource)))
  await settle()
  const section = (id) =>
    findAll(r.root, (n) => n.tag === 'section' && n.props.id === id)[0]
  return { ...r, section }
}

describe('Maintenance page sections', () => {
  it('page has the moved sections in order', async () => {
    const r = await mountPage(pageView())
    const ids = findAll(r.root, (n) => n.tag === 'section').map(
      (n) => n.props.id
    )
    expect(ids).toEqual([
      'memory',
      'library-upgrade',
      'youtube-upgrade',
      'low-bitrate',
      'doctor',
      'loudness',
      'ratings',
      'artist-pictures',
      'ai-helper',
    ])
    // The queue board comes first, and stays unfolded.
    const tags = findAll(r.root, (n) =>
      ['queue-board', 'section'].includes(n.tag)
    ).map((n) => n.tag)
    expect(tags[0]).toBe('queue-board')
  })

  it("running job's section shows Running and opens", async () => {
    const r = await mountPage(
      pageView({
        running: [
          {
            section: 'youtube-upgrade',
            key: 'youtube_upgrade:1',
            done: 5,
            total: 10,
            heavy: true,
          },
        ],
      })
    )
    await settle()
    const section = r.section('youtube-upgrade')
    expect(textOf(section)).toContain('Running 50%')
    const header = findAll(section, (n) => n.tag === 'button')[0]
    expect(header.props['aria-expanded']).toBe(true)
    expect(findAll(section, (n) => n.tag === 'youtube-body')).toHaveLength(1)
    // The others stay closed: their pages don't load or poll.
    expect(findAll(r.root, (n) => n.tag === 'low-body')).toHaveLength(0)
  })

  it("a closed section's code loads the first time it opens", async () => {
    const loaded = vi.fn()
    vi.doMock('/src/components/maintenance/sections/UpgradeSection.vue', () => {
      loaded()
      return stubs.element('upgrade-body')
    })
    const r = await mountPage(pageView())
    expect(loaded).not.toHaveBeenCalled()
    const model = await import('../model/maintenanceSections')
    model.setOpen('library-upgrade', true)
    await Vue.nextTick()
    await settle()
    expect(loaded).toHaveBeenCalledTimes(1)
    expect(findAll(r.root, (n) => n.tag === 'upgrade-body')).toHaveLength(1)
  })

  it('closed section shows its count', async () => {
    const view = pageView()
    view.sections['low-bitrate'].count = 12
    const r = await mountPage(view)
    expect(textOf(r.section('low-bitrate'))).toContain('12 low-bitrate songs')
    // An unknown count says nothing, never "0".
    expect(textOf(r.section('library-upgrade'))).not.toMatch(/\d/)
  })

  it('a zero count is said, not hidden', async () => {
    const view = pageView()
    view.sections['youtube-upgrade'].count = 0
    const r = await mountPage(view)
    expect(textOf(r.section('youtube-upgrade'))).toContain(
      '0 without a slskd copy'
    )
  })

  it("a paused job's section says Paused and doesn't spin", async () => {
    const r = await mountPage(
      pageView({
        running: [
          {
            section: 'library-upgrade',
            key: 'upgrade:7:run',
            run_id: 'u1',
            done: 3,
            total: 20,
            paused: true,
            heavy: true,
          },
        ],
      })
    )
    await Vue.nextTick()
    const section = r.section('library-upgrade')
    expect(textOf(section)).toContain('Paused 15%')
    expect(textOf(section)).not.toContain('Running')
    const spinners = findAll(
      section,
      (n) => n.tag === 'icon' && n.props.name === 'refresh'
    )
    expect(spinners).toHaveLength(0)
  })

  it('a waiting job says its place in line', async () => {
    const r = await mountPage(
      pageView({
        waiting: [
          { section: 'library-upgrade', key: 'upgrade:2', position: 3 },
        ],
      })
    )
    expect(textOf(r.section('library-upgrade'))).toContain('Queued, #3')
  })
})
