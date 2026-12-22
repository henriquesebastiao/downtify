import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

// The app's router, with a memory history instead of the browser's.
vi.mock('vue-router', async () => {
  const actual = await vi.importActual('vue-router')
  return { ...actual, createWebHistory: actual.createMemoryHistory }
})
vi.mock('/src/config', () => ({ default: { BASEURL: '' } }))
vi.mock('/src/views/HomeView.vue', () => ({ default: {} }))
vi.mock('/src/views/LibraryView.vue', () => ({ default: {} }))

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
async function clientSection() {
  const { default: actual } = await vi.importActual(
    '/src/components/maintenance/MaintenanceSection.vue'
  )
  const { default: source } =
    await import('/src/components/maintenance/MaintenanceSection.vue?raw')
  return { default: forClient(actual, source) }
}
vi.mock('/src/components/maintenance/MaintenanceSection.vue', clientSection)
const page = vi.hoisted(() => ({ view: null, admin: true }))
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
  return { useAuth: () => ({ isAdmin: ref(page.admin) }) }
})
vi.mock('/src/model/ui', () => ({ useUi: () => ({ toast: () => {} }) }))
vi.mock('/src/model/api', () => ({ default: {} }))
vi.mock('/src/model/settings', () => ({
  useSettingsManager: () => ({ settings: { value: {} } }),
}))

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

function element(tag) {
  return markRaw({ tag, props: {}, children: [], parent: null })
}
function findAll(node, test, found = []) {
  if (test(node)) found.push(node)
  for (const child of node.children || []) findAll(child, test, found)
  return found
}

function renderRoot(render, router) {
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
  const app = createRenderer({ ...nodeOps, patchProp }).createApp({ render })
  app.provide(Vue.ssrContextKey, {})
  app.use(router)
  app.mount(root)
  return root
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

function pageView() {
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
  }
}

async function appRouter(path) {
  const { routes } = await import('../router/index.js')
  const { createMemoryHistory, createRouter } = await import('vue-router')
  const router = createRouter({ history: createMemoryHistory(), routes })
  await router.push(path)
  await router.isReady()
  return router
}

// The page at `path`, with document.getElementById finding what's rendered
// and its scrollIntoView stubbed.
async function mountPage(path) {
  page.view = pageView()
  const router = await appRouter(path)
  const { default: component } = await import('../views/MaintenanceView.vue')
  const scrollIntoView = vi.fn()
  let root
  vi.stubGlobal('document', {
    getElementById: (id) =>
      findAll(root, (n) => n.props?.id === id).length
        ? { scrollIntoView }
        : null,
  })
  root = renderRoot(() => h(forClient(component, viewSource)), router)
  await Vue.nextTick()
  await Vue.nextTick()
  await settle()
  const model = await import('../model/maintenanceSections')
  return { root, router, scrollIntoView, model }
}

beforeEach(() => {
  vi.unstubAllGlobals()
  vi.stubGlobal('localStorage', fakeStorage())
  vi.resetModules()
  vi.doMock('/src/components/maintenance/MaintenanceSection.vue', clientSection)
  page.admin = true
})

describe('old Maintenance addresses', () => {
  it('old upgrade paths redirect to their section', async () => {
    const cases = {
      '/library/youtube-upgrade': '#youtube-upgrade',
      '/library/upgrade': '#library-upgrade',
      '/library/low-bitrate': '#low-bitrate',
    }
    for (const [path, hash] of Object.entries(cases)) {
      const router = await appRouter(path)
      expect(router.currentRoute.value.name).toBe('Maintenance')
      expect(router.currentRoute.value.hash).toBe(hash)
    }
    // Links by the old names still resolve.
    const router = await appRouter('/')
    await router.push({ name: 'LowBitrate' })
    expect(router.currentRoute.value.fullPath).toBe('/maintenance#low-bitrate')
  })

  it('library tabs still open the Library', async () => {
    const router = await appRouter('/library/albums')
    expect(router.currentRoute.value.name).toBe('Library')
  })

  it('hash opens and scrolls to the section', async () => {
    const r = await mountPage('/maintenance#low-bitrate')
    expect(r.model.isOpen('low-bitrate')).toBe(true)
    expect(r.scrollIntoView).toHaveBeenCalledTimes(1)
    expect(r.scrollIntoView).toHaveBeenCalledWith({
      block: 'start',
      behavior: 'smooth',
    })
    expect(findAll(r.root, (n) => n.tag === 'low-body')).toHaveLength(1)
  })

  it('hash change on the same page opens the section', async () => {
    const r = await mountPage('/maintenance')
    expect(r.model.isOpen('library-upgrade')).toBe(false)
    expect(r.scrollIntoView).not.toHaveBeenCalled()
    await r.router.push('/maintenance#library-upgrade')
    await Vue.nextTick()
    await Vue.nextTick()
    expect(r.model.isOpen('library-upgrade')).toBe(true)
    expect(r.scrollIntoView).toHaveBeenCalledTimes(1)
  })

  it('a link to the hash the page is already on opens and scrolls again', async () => {
    const r = await mountPage('/maintenance#low-bitrate')
    expect(r.scrollIntoView).toHaveBeenCalledTimes(1)
    r.model.setOpen('low-bitrate', false)
    await r.router.push('/maintenance#low-bitrate')
    await Vue.nextTick()
    await Vue.nextTick()
    expect(r.model.isOpen('low-bitrate')).toBe(true)
    expect(r.scrollIntoView).toHaveBeenCalledTimes(2)
  })

  it('the queue hash scrolls but is not stored', async () => {
    const r = await mountPage('/maintenance#queue')
    expect(r.scrollIntoView).toHaveBeenCalledTimes(1)
    expect(localStorage.getItem('downtify.maintenance.open')).toBeNull()
  })

  it('a non-admin with a hash just sees the lock', async () => {
    page.admin = false
    const r = await mountPage('/maintenance#low-bitrate')
    expect(findAll(r.root, (n) => n.tag === 'empty')).toHaveLength(1)
    expect(r.model.isOpen('low-bitrate')).toBe(false)
    expect(r.scrollIntoView).not.toHaveBeenCalled()
  })
})

describe('scroll while the page settles', () => {
  // A ResizeObserver and window listeners the test can drive.
  function fakeLayout() {
    const observers = []
    class FakeObserver {
      constructor(report) {
        // Like the browser's: nothing is reported once disconnected.
        this.report = () => this.disconnected || report()
        this.disconnected = false
        observers.push(this)
      }
      observe() {}
      disconnect() {
        this.disconnected = true
      }
    }
    const listeners = new Map()
    vi.stubGlobal('ResizeObserver', FakeObserver)
    vi.stubGlobal('window', {
      addEventListener: (type, fn) => listeners.set(type, fn),
      removeEventListener: (type, fn) => {
        if (listeners.get(type) === fn) listeners.delete(type)
      },
    })
    return { observers, listeners }
  }

  afterEach(() => vi.useRealTimers())

  it('keeps the section in place while the sections above grow', async () => {
    const layout = fakeLayout()
    const r = await mountPage('/maintenance#youtube-upgrade')
    expect(r.scrollIntoView).toHaveBeenCalledTimes(1)
    const [observer] = layout.observers
    observer.report() // the first report, on observe: nothing moved yet
    expect(r.scrollIntoView).toHaveBeenCalledTimes(1)
    observer.report() // a section above grew
    expect(r.scrollIntoView).toHaveBeenCalledTimes(2)
    expect(r.scrollIntoView).toHaveBeenLastCalledWith({ block: 'start' })
    // The reader scrolls: the page is theirs again.
    layout.listeners.get('wheel')()
    expect(observer.disconnected).toBe(true)
    expect(layout.listeners.size).toBe(0)
    observer.report()
    expect(r.scrollIntoView).toHaveBeenCalledTimes(2)
  })

  it('stops after about 3 s', async () => {
    const layout = fakeLayout()
    const r = await mountPage('/maintenance')
    vi.useFakeTimers()
    await r.router.push('/maintenance#low-bitrate')
    await Vue.nextTick()
    await Vue.nextTick()
    const [observer] = layout.observers
    expect(observer.disconnected).toBe(false)
    await vi.advanceTimersByTimeAsync(3000)
    expect(observer.disconnected).toBe(true)
    expect(layout.listeners.size).toBe(0)
  })
})
