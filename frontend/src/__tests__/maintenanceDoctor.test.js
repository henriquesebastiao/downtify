import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

const mocks = vi.hoisted(() => ({
  api: {},
  ui: { toast: () => {}, confirm: () => {} },
}))
const stubs = vi.hoisted(() => ({
  // A plain element; with `slots`, its default slot inside.
  element: (tag, slots = false) => ({
    // A real module to defineAsyncComponent, which takes its default.
    __esModule: true,
    default: {
      inheritAttrs: true,
      render() {
        return slots && this.$slots?.default
          ? globalThis.__vueH(tag, null, this.$slots.default())
          : globalThis.__vueH(tag)
      },
    },
  }),
}))
globalThis.__vueH = h

// The app's router, with a memory history instead of the browser's; the
// page itself only asks it for the hash and afterEach.
vi.mock('vue-router', async () => {
  const actual = await vi.importActual('vue-router')
  return {
    ...actual,
    createWebHistory: actual.createMemoryHistory,
    useRoute: () => ({ hash: '' }),
    useRouter: () => ({ afterEach: () => () => {} }),
  }
})
vi.mock('/src/config', () => ({ default: { BASEURL: '' } }))
vi.mock('/src/views/HomeView.vue', () => ({ default: {} }))
vi.mock('/src/views/LibraryView.vue', () => ({ default: {} }))
vi.mock('/src/model/api', () => ({ default: mocks.api }))
vi.mock('/src/model/ui', () => ({ useUi: () => mocks.ui }))
vi.mock('/src/model/player', () => ({
  usePlayer: () => ({ currentTrack: { value: null } }),
}))
vi.mock('/src/model/auth', async () => {
  const { ref } = await import('vue')
  return { useAuth: () => ({ isAdmin: ref(true) }) }
})
// One page view for every component, as the real model keeps; a test
// sets `page.view.value` to play the next poll.
const page = vi.hoisted(() => ({ view: null, load: null }))
vi.mock('/src/model/maintenance', async () => {
  const { ref } = await import('vue')
  return {
    useMaintenance: () => ({
      view: page.view,
      loading: ref(false),
      failed: ref(false),
      load: (...args) => page.load(...args),
    }),
    isWaiting: () => false,
    notifyWaiting: () => {},
    queueState: () => '',
    applyUnlessWaiting: () => {},
    startedBody: () => '',
  }
})

// Everything but the parts under test: plain elements.
for (const [path, tag] of Object.entries({
  '/src/components/library/PageHeader.vue': 'page-header',
  '/src/components/maintenance/MemoryPanel.vue': 'memory-panel',
  '/src/components/maintenance/QueueBoard.vue': 'queue-board',
  '/src/components/maintenance/RatingsPanel.vue': 'ratings-panel',
  '/src/components/maintenance/RecentList.vue': 'recent-list',
  '/src/components/maintenance/SlskdSettingsLine.vue': 'slskd-line',
  '/src/components/maintenance/sections/UpgradeSection.vue': 'upgrade-body',
  '/src/components/maintenance/sections/YoutubeUpgradeSection.vue':
    'youtube-body',
  '/src/components/maintenance/sections/LowBitrateSection.vue': 'low-body',
  '/src/components/maintenance/doctor/AiHelper.vue': 'ai-helper',
  '/src/components/maintenance/doctor/AiSuggestionCard.vue': 'suggestion',
  '/src/components/maintenance/doctor/CheckLine.vue': 'check-line',
  '/src/components/maintenance/doctor/DoctorSection.vue': 'doctor-section',
  '/src/components/maintenance/doctor/DoctorCover.vue': 'doctor-cover',
  '/src/components/maintenance/doctor/FormatsSection.vue': 'formats',
  '/src/components/maintenance/doctor/BrokenSection.vue': 'broken',
  '/src/components/maintenance/doctor/AlbumsSection.vue': 'albums',
  '/src/components/maintenance/doctor/SlskdFolderBreakdown.vue': 'folders',
  '/src/components/maintenance/doctor/PlaylistGroupCard.vue': 'playlist',
  '/src/components/maintenance/doctor/DuplicateGroupCard.vue': 'duplicate',
  '/src/components/settings/SettingGroup.vue': 'setting-group',
  '/src/components/settings/SettingRow.vue': 'setting-row',
  '/src/components/ui/UiBadge.vue': 'badge',
  '/src/components/ui/UiButton.vue': 'button-stub',
  '/src/components/ui/UiEmpty.vue': 'empty',
  '/src/components/ui/UiInput.vue': 'input-stub',
  '/src/components/ui/UiPanel.vue': 'panel',
  '/src/components/ui/UiPanelSkeleton.vue': 'skeleton',
  '/src/components/ui/UiProgress.vue': 'progress',
  '/src/components/ui/UiSegmented.vue': 'segmented',
  '/src/components/ui/UiSwitch.vue': 'switch-stub',
  '/src/components/ui/AppIcon.vue': 'icon',
})) {
  // The header's summary is in a badge: keep its text.
  vi.doMock(path, () => stubs.element(tag, tag === 'badge'))
}
// Built for the browser, like the components mounted below.
async function clientSection() {
  const { default: actual } = await vi.importActual(
    '/src/components/maintenance/MaintenanceSection.vue'
  )
  const { default: source } =
    await import('/src/components/maintenance/MaintenanceSection.vue?raw')
  return { default: forClient(actual, source) }
}
vi.mock('/src/components/maintenance/MaintenanceSection.vue', clientSection)

import viewSource from '../views/MaintenanceView.vue?raw'
import checksSource from '../components/maintenance/sections/DoctorChecks.vue?raw'
import helperSource from '../components/maintenance/sections/AiHelperSection.vue?raw'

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

// The real component at `path`, built for the browser, for this test.
function useReal(path) {
  vi.doMock(path, async () => {
    const { default: actual } = await vi.importActual(path)
    const { default: source } = await import(`${path}?raw`)
    // A real module to defineAsyncComponent, which takes its default.
    return { __esModule: true, default: forClient(actual, source) }
  })
}
// The real AI helper instead of its stub.
const useRealHelper = () =>
  useReal('/src/components/maintenance/doctor/AiHelper.vue')

// Let pending promises (and the async section bodies) settle.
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

function pageView(sections = {}) {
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
      doctor: { count: null },
      'ai-helper': { running: false },
      ...sections,
    },
  }
}

async function mountPage(view) {
  page.view.value = view
  const { default: component } = await import('../views/MaintenanceView.vue')
  const root = renderRoot(() => h(forClient(component, viewSource)))
  await settle()
  const section = (id) =>
    findAll(root, (n) => n.tag === 'section' && n.props.id === id)[0]
  return { root, section }
}

function stubApi() {
  for (const key of Object.keys(mocks.api)) delete mocks.api[key]
  Object.assign(mocks.api, {
    doctorStatus: vi.fn(async () => ({
      data: { job: null, stale: ['playlists'], last: {}, holding_queue: false },
    })),
    doctorAiStatus: vi.fn(async () => ({
      data: { running: false, suggestions: [] },
    })),
  })
}

beforeEach(() => {
  vi.stubGlobal('localStorage', fakeStorage())
  page.view = Vue.ref(null)
  page.load = vi.fn()
  vi.resetModules()
  vi.doMock('/src/components/maintenance/MaintenanceSection.vue', clientSection)
  vi.doMock('/src/components/maintenance/doctor/AiHelper.vue', () =>
    stubs.element('ai-helper')
  )
  vi.doUnmock('/src/components/maintenance/sections/AiHelperSection.vue')
  stubApi()
})

afterEach(() => {
  app?.unmount()
  app = null
  vi.useRealTimers()
})

describe('the Doctor on the Maintenance page', () => {
  it('settings doctor redirects to its section', async () => {
    const { routes } = await import('../router/index.js')
    const { createMemoryHistory, createRouter } = await import('vue-router')
    const router = createRouter({ history: createMemoryHistory(), routes })
    await router.push('/settings/doctor')
    await router.isReady()
    expect(router.currentRoute.value.name).toBe('Maintenance')
    expect(router.currentRoute.value.hash).toBe('#doctor')
    // ...which the page opens.
    const model = await import('../model/maintenanceSections')
    expect(model.openFromHash('#doctor')).toBe('doctor')
    // The other Settings sections still open Settings.
    expect(router.resolve('/settings/sources').name).toBe('Settings')
  })

  it('applied suggestion refreshes the Doctor', async () => {
    const { default: component } =
      await import('../components/maintenance/sections/DoctorChecks.vue')
    const { doctorChanged } = await import('../model/doctorEvents')
    renderRoot(() => h(forClient(component, checksSource)))
    await settle()
    expect(mocks.api.doctorStatus).toHaveBeenCalledTimes(1)
    doctorChanged()
    await settle()
    expect(mocks.api.doctorStatus).toHaveBeenCalledTimes(2)
    // The helper's suggestions come with the page's view, not from here.
    expect(mocks.api.doctorAiStatus).not.toHaveBeenCalled()
    // Unmounted, it stops listening.
    app.unmount()
    app = null
    doctorChanged()
    await settle()
    expect(mocks.api.doctorStatus).toHaveBeenCalledTimes(2)
  })

  it('the Doctor says when the AI helper has suggestions waiting', async () => {
    page.view.value = pageView({
      'ai-helper': { running: true, waiting: 2 },
    })
    const { default: component } =
      await import('../components/maintenance/sections/DoctorChecks.vue')
    const root = renderRoot(() => h(forClient(component, checksSource)))
    await settle()
    const line = () =>
      findAll(root, (n) => n.props?.['data-ai-waiting'] !== undefined)[0]
    expect(textOf(line())).toContain('The AI helper has 2 suggestions')
    // The next poll of the page: all handled, so the line goes.
    page.view.value = pageView({
      'ai-helper': { running: true, waiting: 0 },
    })
    await settle()
    expect(line()).toBeUndefined()
    expect(mocks.api.doctorAiStatus).not.toHaveBeenCalled()
  })

  it('a Doctor closed during a read starts no new poll', async () => {
    let answer
    mocks.api.doctorStatus = vi.fn(
      () => new Promise((resolve) => (answer = resolve))
    )
    vi.useFakeTimers()
    const { default: component } =
      await import('../components/maintenance/sections/DoctorChecks.vue')
    renderRoot(() => h(forClient(component, checksSource)))
    await vi.advanceTimersByTimeAsync(0)
    expect(mocks.api.doctorStatus).toHaveBeenCalledTimes(1)
    // Closed while the read is on its way; it comes back afterwards.
    app.unmount()
    app = null
    answer({
      data: { job: null, stale: [], last: {}, holding_queue: false },
    })
    await vi.advanceTimersByTimeAsync(60_000)
    expect(mocks.api.doctorStatus).toHaveBeenCalledTimes(1)
  })

  it('an AI helper closed during a read starts no new poll', async () => {
    useRealHelper()
    let answer
    mocks.api.doctorAiStatus = vi.fn(
      () => new Promise((resolve) => (answer = resolve))
    )
    vi.useFakeTimers()
    const { default: component } =
      await import('../components/maintenance/doctor/AiHelper.vue')
    renderRoot(() => h(component))
    await vi.advanceTimersByTimeAsync(0)
    expect(mocks.api.doctorAiStatus).toHaveBeenCalledTimes(1)
    app.unmount()
    app = null
    answer({ data: { running: true, suggestions: [] } })
    await vi.advanceTimersByTimeAsync(60_000)
    expect(mocks.api.doctorAiStatus).toHaveBeenCalledTimes(1)
  })

  it('the Doctor body has no second "Doctor" title', async () => {
    // The real group, which shows an h3 when given a title.
    vi.doMock('/src/components/settings/SettingGroup.vue', async () => {
      const { default: actual } = await vi.importActual(
        '/src/components/settings/SettingGroup.vue'
      )
      const { default: source } =
        await import('/src/components/settings/SettingGroup.vue?raw')
      return { default: forClient(actual, source) }
    })
    const { default: component } =
      await import('../components/maintenance/sections/DoctorChecks.vue')
    const root = renderRoot(() => h(forClient(component, checksSource)))
    await settle()
    expect(findAll(root, (n) => n.tag === 'h3')).toEqual([])
    expect(textOf(root)).not.toMatch(/^Doctor/)
    // The intro stays, as a plain line.
    expect(textOf(root)).toContain('Newer versions of Downtify')
    vi.doMock('/src/components/settings/SettingGroup.vue', () =>
      stubs.element('setting-group')
    )
  })

  it('the AI helper section has no inner fold', async () => {
    useRealHelper()
    const { default: component } =
      await import('../components/maintenance/sections/AiHelperSection.vue')
    const root = renderRoot(() => h(forClient(component, helperSource)))
    await settle()
    expect(findAll(root, (n) => n.tag === 'doctor-section')).toEqual([])
    expect(
      findAll(root, (n) => n.props?.['aria-expanded'] !== undefined)
    ).toEqual([])
    expect(textOf(root)).toContain('Let an AI assistant')
    // No row repeats the section's title ("AI helper") under it.
    const labels = findAll(root, (n) => n.tag === 'setting-row').map(
      (n) => n.props.label
    )
    expect(labels).not.toContain('AI helper')
  })

  it('closed AI helper section does not poll', async () => {
    useRealHelper()
    useReal('/src/components/maintenance/sections/AiHelperSection.vue')
    const { section } = await mountPage(pageView())
    const { setOpen } = await import('../model/maintenanceSections')
    // Only the timers are faked: the body's code still loads when opened.
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    expect(section('ai-helper')).toBeTruthy()
    await vi.advanceTimersByTimeAsync(60_000)
    expect(mocks.api.doctorAiStatus).not.toHaveBeenCalled()

    // Open: it reads, then polls (every 30 s while the helper is off).
    setOpen('ai-helper', true)
    await vi.waitFor(() =>
      expect(mocks.api.doctorAiStatus).toHaveBeenCalledTimes(1)
    )
    await vi.advanceTimersByTimeAsync(30_000)
    expect(mocks.api.doctorAiStatus).toHaveBeenCalledTimes(2)

    // Closed while a poll is on its way: it comes back, and that's all.
    let answer
    mocks.api.doctorAiStatus.mockImplementation(
      () => new Promise((resolve) => (answer = resolve))
    )
    await vi.advanceTimersByTimeAsync(30_000)
    expect(mocks.api.doctorAiStatus).toHaveBeenCalledTimes(3)
    setOpen('ai-helper', false)
    await Vue.nextTick()
    answer({ data: { running: false, suggestions: [] } })
    await vi.advanceTimersByTimeAsync(120_000)
    expect(mocks.api.doctorAiStatus).toHaveBeenCalledTimes(3)
    expect(mocks.api.doctorStatus).not.toHaveBeenCalled()
  })

  it('AI helper section signals the Doctor on apply', async () => {
    page.view.value = pageView({
      'ai-helper': { running: false, doctor_busy: false, stale: ['playlists'] },
    })
    const { default: component } =
      await import('../components/maintenance/sections/AiHelperSection.vue')
    const { onDoctorChanged } = await import('../model/doctorEvents')
    const changed = vi.fn()
    const stop = onDoctorChanged(changed)
    const root = renderRoot(() => h(forClient(component, helperSource)))
    await settle()
    const [helper] = findAll(root, (n) => n.tag === 'ai-helper')
    // The Doctor's state, from the page's view, passed down to the helper.
    expect(helper.props.stale).toEqual(['playlists'])
    expect(helper.props.busy).toBe(false)
    helper.props.onApplied()
    await settle()
    expect(changed).toHaveBeenCalledTimes(1)
    // The page's view is read again at once (the job it started).
    expect(page.load).toHaveBeenCalledTimes(1)
    expect(mocks.api.doctorStatus).not.toHaveBeenCalled()
    stop()
  })

  it('AI helper follows the Doctor as the page polls', async () => {
    const helperState = (state) =>
      pageView({ 'ai-helper': { running: true, waiting: 1, ...state } })
    // Just applied: the Doctor's job runs.
    page.view.value = helperState({ doctor_busy: true, stale: [] })
    const { default: component } =
      await import('../components/maintenance/sections/AiHelperSection.vue')
    const root = renderRoot(() => h(forClient(component, helperSource)))
    await settle()
    const helper = () => findAll(root, (n) => n.tag === 'ai-helper')[0]
    expect(helper().props.busy).toBe(true)
    // The job left the line (done or failed): Apply works again.
    page.view.value = helperState({ doctor_busy: false, stale: [] })
    await settle()
    expect(helper().props.busy).toBe(false)
    // A repair put duplicates out of date; a re-check cleared it.
    page.view.value = helperState({ doctor_busy: false, stale: ['duplicates'] })
    await settle()
    expect(helper().props.stale).toEqual(['duplicates'])
    page.view.value = helperState({ doctor_busy: false, stale: [] })
    await settle()
    expect(helper().props.stale).toEqual([])
    expect(mocks.api.doctorStatus).not.toHaveBeenCalled()
  })

  it('doctor header shows its count', async () => {
    vi.doMock('/src/components/maintenance/sections/DoctorChecks.vue', () =>
      stubs.element('doctor-body')
    )
    const r = await mountPage(pageView({ doctor: { count: 3 } }))
    expect(textOf(r.section('doctor'))).toContain('3 problems found')
  })

  it('AI helper header says Running while it is on', async () => {
    let r = await mountPage(pageView({ 'ai-helper': { running: true } }))
    expect(textOf(r.section('ai-helper'))).toContain('Running')
    app.unmount()
    vi.resetModules()
    vi.doMock(
      '/src/components/maintenance/MaintenanceSection.vue',
      clientSection
    )
    r = await mountPage(pageView())
    expect(textOf(r.section('ai-helper'))).not.toContain('Running')
  })
})

describe('convert progress', () => {
  it('the Doctor shows converted, failed and the file it is on', () => {
    expect(checksSource).toContain('data-convert-counts')
    expect(checksSource).toContain("t('doctor.convertCounts'")
    expect(checksSource).toContain("t('doctor.convertNow'")
  })

  it('every language says the counts with both numbers', async () => {
    const locales = import.meta.glob('../i18n/locales/*.js', { eager: true })
    for (const [path, mod] of Object.entries(locales)) {
      const doctor = mod.default.doctor
      expect(doctor.convertCounts, path).toContain('{converted}')
      expect(doctor.convertCounts, path).toContain('{failed}')
      expect(doctor.convertNow, path).toContain('{file}')
      expect(doctor.step.convert_handover, path).toBeTruthy()
    }
  })
})
