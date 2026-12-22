import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, createSSRApp, h, markRaw } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

// Focus mode: the switch on the queue board, on the real page with the
// real model, and what the Queue page and the server-wide control say.
const api = vi.hoisted(() => ({
  maintenance: vi.fn(),
  setMaintenanceFocus: vi.fn(),
  moveMaintenanceRun: vi.fn(),
  getQueueState: vi.fn(),
  resumeQueue: vi.fn(),
  onMessage: vi.fn(),
  startMaintenance: vi.fn(),
}))
const confirm = vi.hoisted(() => vi.fn())
const ratings = vi.hoisted(() => ({ options: {} }))
const admin = vi.hoisted(() => ({ value: true }))
const toast = vi.hoisted(() => vi.fn())
const control = vi.hoisted(() => ({ status: null }))
const queue = vi.hoisted(() => ({ items: [] }))

// Vitest builds components for the server here (Node, no DOM): give one
// back its template as a browser render function. The server renderer
// takes that too.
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

function stub(tag) {
  return {
    __esModule: true,
    default: {
      inheritAttrs: false,
      setup:
        (_, { attrs, slots }) =>
        () =>
          h(tag, attrs, [
            slots.actions?.(),
            slots.default?.(),
            attrs.title && h('b', attrs.title),
          ]),
    },
  }
}

const sources = import.meta.glob(
  [
    '../views/*.vue',
    '../components/maintenance/*.vue',
    '../components/ui/UiSwitch.vue',
  ],
  { query: '?raw', import: 'default', eager: true }
)
async function real(path) {
  const { default: component } = await vi.importActual(path)
  return {
    __esModule: true,
    default: forClient(component, sources[path.replace('/src/', '../')]),
  }
}

for (const path of [
  '/src/components/ui/UiSwitch.vue',
  '/src/components/maintenance/FocusSwitch.vue',
  '/src/components/maintenance/QueueBoard.vue',
]) {
  vi.doMock(path, () => real(path))
}
for (const path of [
  '/src/components/library/PageHeader.vue',
  '/src/components/maintenance/JobRow.vue',
  '/src/components/maintenance/MaintenanceSection.vue',
  '/src/components/maintenance/MemoryPanel.vue',
  '/src/components/maintenance/RatingsPanel.vue',
  '/src/components/maintenance/RecentList.vue',
  '/src/components/maintenance/SectionChips.vue',
  '/src/components/queue/CsvImport.vue',
  '/src/components/queue/DownloadExclusions.vue',
  '/src/components/queue/FailedBySource.vue',
  '/src/components/queue/QueueItem.vue',
  '/src/components/queue/SlskdMisses.vue',
  '/src/components/queue/StillMissing.vue',
  '/src/components/queue/YoutubeUpgradeBanner.vue',
  '/src/components/ui/AppIcon.vue',
  '/src/components/ui/UiEmpty.vue',
  '/src/components/ui/UiIconButton.vue',
  '/src/components/ui/UiPanel.vue',
  '/src/components/ui/UiPanelSkeleton.vue',
  '/src/components/ui/UiTabs.vue',
]) {
  vi.doMock(path, () => stub('stub'))
}
vi.doMock('/src/components/ui/UiButton.vue', () => stub('button'))
vi.mock('/src/config', () => ({
  default: { PROTOCOL: 'http:', BACKEND: 'localhost', PORT: 1, BASEURL: '' },
}))
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/auth', async () => {
  const { computed } = await import('vue')
  return { useAuth: () => ({ isAdmin: computed(() => admin.value) }) }
})
vi.mock('/src/model/ui', () => ({ useUi: () => ({ toast, confirm }) }))
vi.mock('/src/model/settings', async () => {
  const { ref } = await import('vue')
  return {
    useSettingsManager: () => ({
      settings: ref({ navidrome_ratings: ratings.options }),
    }),
  }
})
vi.mock('/src/model/library', async () => {
  const { ref } = await import('vue')
  return {
    useLibrary: () => ({ batches: ref([]), refreshSoon: () => {} }),
  }
})
vi.mock('/src/model/download', async () => {
  const { ref } = await import('vue')
  return {
    queueSynced: ref(true),
    syncQueueFromServer: () => Promise.resolve(),
    useDownloadManager: () => ({}),
    useProgressTracker: () => ({
      queueVersion: ref(0),
      downloadQueue: ref(queue.items),
    }),
  }
})
vi.mock('/src/model/stillMissing', async () => {
  const { ref } = await import('vue')
  return {
    useStillMissing: () => ({
      loaded: ref(false),
      songs: ref([]),
      refresh: () => Promise.resolve(),
      refreshSoon: () => {},
    }),
  }
})
vi.mock('/src/model/globalQueueControls', () => ({
  createQueueControl: () => ({
    get state() {
      return { status: control.status, busy: false, error: null }
    },
    subscribe(listener) {
      listener(this.state)
      return () => {}
    },
  }),
}))
vi.mock('@tanstack/vue-virtual', async () => {
  const { ref } = await import('vue')
  return {
    useWindowVirtualizer: () =>
      ref({ getTotalSize: () => 0, getVirtualItems: () => [] }),
  }
})
vi.mock('vue-router', () => ({
  useRoute: () => ({ hash: '', params: {} }),
  useRouter: () => ({ afterEach: () => () => {}, replace: () => {} }),
  isNavigationFailure: () => false,
  NavigationFailureType: { duplicated: 16 },
}))

const element = (tag) => markRaw({ tag, props: {}, children: [], parent: null })
function findAll(node, test, found = []) {
  if (test(node)) found.push(node)
  for (const child of node.children || []) findAll(child, test, found)
  return found
}
const textOf = (node) => node.text ?? (node.children || []).map(textOf).join('')

const open = []
function mount(component, props) {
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
    render: () => h(component, props),
  })
  app.provide(Vue.ssrContextKey, {})
  app.mount(root)
  open.push(app)
  const input = () => findAll(root, (n) => n.props?.role === 'switch')[0]
  return {
    root,
    input,
    text: () => textOf(root),
    // What the browser does: the box flips by itself, then says so.
    click() {
      const box = input()
      box.props.checked = !box.props.checked
      box.props.onChange({ target: { checked: box.props.checked } })
    },
  }
}
async function settle() {
  for (let i = 0; i < 3; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 0))
    await Vue.nextTick()
  }
}

const OFF = {
  on: false,
  since: null,
  done: 0,
  failed: 0,
  waiting_for_job: false,
  downloads_stay_paused: false,
}
const ON = { ...OFF, on: true, since: '2026-12-12T18:02:00+00:00' }
const doctor = { key: 't1', kind: 'doctor', title: 'Doctor', heavy: true }
const backup = { key: 't2', kind: 'backup', title: 'Backup', heavy: false }
const waiting = {
  run_id: 'r1',
  kind: 'loudness',
  title: 'Loudness',
  position: 1,
}
const view = (over = {}) => ({
  running: [],
  waiting: [],
  interrupted: [],
  startable: [],
  history: [],
  memory: {},
  recommendation: null,
  sections: {},
  paused: false,
  held: false,
  focus: OFF,
  ...over,
})

const HINT =
  'Pauses normal downloads and watch checks and gives every download slot to the running job. Switches off by itself when the queue is empty.'
const WORKING =
  'Normal downloads and watch checks are waiting. Focus switches off when the queue is empty.'
const NO_JOB = 'Downloads are waiting. Queue a job to begin, or turn Focus off.'
const STAYS = 'Downloads stay paused afterwards, as they were.'
const QUEUE_BODY =
  'Downloads and watch checks wait until the maintenance queue is empty. Nothing is lost.'

async function board(over) {
  const { default: component } =
    await import('/src/components/maintenance/QueueBoard.vue')
  return mount(component, { view: view(over) })
}
async function page(data) {
  api.maintenance.mockResolvedValue({ data })
  const { default: component } = await real('/src/views/MaintenanceView.vue')
  const r = mount(component)
  await settle()
  return r
}

beforeEach(() => {
  for (const app of open.splice(0)) app.unmount()
  for (const fn of Object.values(api)) fn.mockReset()
  api.getQueueState.mockResolvedValue({ data: {} })
  toast.mockReset()
  admin.value = true
  control.status = null
  queue.items = []
  vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => {} })
})

describe('the Focus switch on the board', () => {
  it('switch is off by default and shows the hint', async () => {
    const b = await board()
    expect(b.input().props.checked).toBe(false)
    expect(b.text()).toContain('Focus mode')
    expect(b.text()).toContain(HINT)
    expect(b.text()).not.toContain(STAYS)
  })

  it('the hint belongs to the switch, and its changes are announced', async () => {
    const b = await board()
    const id = b.input().props['aria-describedby']
    expect(id).toBeTruthy()
    const hint = findAll(b.root, (n) => n.props?.id === id)[0]
    expect(hint.props.role).toBe('status')
    expect(textOf(hint)).toContain(HINT)
    // Not part of the name: the label around the box says only its title.
    const label = findAll(b.root, (n) => n.tag === 'label')[0]
    expect(textOf(label).trim()).toBe('Focus mode')
  })

  it('sits above the running job', async () => {
    const b = await board({ running: [doctor] })
    expect(b.text().indexOf('Focus mode')).toBeLessThan(
      b.text().indexOf('Running now')
    )
  })

  it('is not there when the server has no Focus', async () => {
    const b = await board({ focus: undefined })
    expect(b.input()).toBeUndefined()
  })

  it('on with a job running or waiting says what waits', async () => {
    for (const over of [{ running: [doctor] }, { waiting: [waiting] }]) {
      // A first job held by low memory has not run yet either.
      const focus = { ...ON, waiting_for_job: true }
      const b = await board({ ...over, focus })
      expect(b.input().props.checked).toBe(true)
      expect(b.text()).toContain(WORKING)
      expect(b.text()).not.toContain(NO_JOB)
      expect(b.text()).not.toContain(HINT)
    }
  })

  it('on with no job says to queue one', async () => {
    const focus = { ...ON, waiting_for_job: true }
    for (const running of [[], [backup]]) {
      const b = await board({ running, focus })
      expect(b.text()).toContain(NO_JOB)
      expect(b.text()).not.toContain(WORKING)
    }
  })

  it('on after the last job does not ask for another', async () => {
    const b = await board({ focus: { ...ON, done: 1 } })
    expect(b.text()).toContain(WORKING)
  })

  it('says when downloads stay paused afterwards', async () => {
    const stays = { downloads_stay_paused: true }
    const on = await board({ running: [doctor], focus: { ...ON, ...stays } })
    expect(on.text()).toContain(STAYS)
    // While off it only means "paused", which is not about Focus.
    const off = await board({ focus: { ...OFF, ...stays } })
    expect(off.text()).not.toContain(STAYS)
  })
})

describe('switching Focus on the page', () => {
  it('turning it on posts and reads the view again', async () => {
    const r = await page(view({ running: [doctor] }))
    const before = api.maintenance.mock.calls.length
    api.setMaintenanceFocus.mockResolvedValue({ data: ON })
    api.maintenance.mockResolvedValue({
      data: view({ running: [doctor], focus: ON }),
    })
    r.click()
    await settle()
    expect(api.setMaintenanceFocus).toHaveBeenCalledWith(true)
    expect(api.maintenance).toHaveBeenCalledTimes(before + 1)
    expect(r.input().props.checked).toBe(true)
    expect(r.text()).toContain(WORKING)
    expect(toast).not.toHaveBeenCalled()
  })

  it('turning it off posts too', async () => {
    const r = await page(view({ running: [doctor], focus: ON }))
    api.setMaintenanceFocus.mockResolvedValue({ data: OFF })
    api.maintenance.mockResolvedValue({ data: view({ running: [doctor] }) })
    r.click()
    await settle()
    expect(api.setMaintenanceFocus).toHaveBeenCalledWith(false)
    expect(r.input().props.checked).toBe(false)
  })

  it('a refused change puts the switch back and says so', async () => {
    const r = await page(view())
    const before = api.maintenance.mock.calls.length
    api.setMaintenanceFocus.mockRejectedValue({ response: { status: 503 } })
    r.click()
    await settle()
    expect(r.input().props.checked).toBe(false)
    expect(r.input().props.disabled).toBe(false)
    expect(api.maintenance).toHaveBeenCalledTimes(before + 1)
    expect(toast).toHaveBeenCalledWith("Couldn't change Focus mode", {
      kind: 'error',
    })
  })

  it('keeps the answer when the view cannot be read again', async () => {
    const r = await page(view())
    api.setMaintenanceFocus.mockResolvedValue({ data: ON })
    api.maintenance.mockRejectedValue(new Error('offline'))
    r.click()
    await settle()
    expect(r.input().props.checked).toBe(true)
  })

  it('an older reading that comes late does not flip it back', async () => {
    const r = await page(view())
    const { useMaintenance } = await import('/src/model/maintenance')
    let late
    api.maintenance.mockReturnValueOnce(
      new Promise((resolve) => (late = resolve))
    )
    const poll = useMaintenance().load()
    api.setMaintenanceFocus.mockResolvedValue({ data: ON })
    api.maintenance.mockResolvedValue({ data: view({ focus: ON }) })
    r.click()
    await settle()
    late({ data: view() })
    await poll
    await settle()
    expect(r.input().props.checked).toBe(true)
  })

  it('nor does one that comes before the view is read again', async () => {
    const r = await page(view())
    const { useMaintenance } = await import('/src/model/maintenance')
    let late, next
    api.maintenance.mockReturnValueOnce(
      new Promise((resolve) => (late = resolve))
    )
    const poll = useMaintenance().load()
    api.setMaintenanceFocus.mockResolvedValue({ data: ON })
    api.maintenance.mockReturnValueOnce(
      new Promise((resolve) => (next = resolve))
    )
    r.click()
    await settle()
    expect(r.text()).toContain(WORKING)
    late({ data: view() })
    await poll
    await settle()
    expect(r.text()).toContain(WORKING)
    next({ data: view({ focus: ON, running: [doctor] }) })
    await settle()
    expect(r.text()).toContain(WORKING)
    expect(r.input().props.checked).toBe(true)
  })

  it('stays locked when a moved job is done first', async () => {
    const second = { ...waiting, run_id: 'r2', position: 2 }
    const r = await page(view({ waiting: [waiting, second] }))
    let answer
    api.setMaintenanceFocus.mockReturnValue(
      new Promise((resolve) => (answer = resolve))
    )
    api.moveMaintenanceRun.mockResolvedValue({})
    r.click()
    await settle()
    expect(r.input().props.disabled).toBe(true)
    findAll(r.root, (n) => n.props?.['data-move'] === 'up')[0].props.onClick()
    await settle()
    expect(api.moveMaintenanceRun).toHaveBeenCalledWith('r2', 1)
    expect(r.input().props.disabled).toBe(true)
    answer({ data: ON })
    await settle()
    expect(r.input().props.disabled).toBe(false)
  })
})

async function queuePage(state) {
  api.getQueueState.mockResolvedValue({ data: state })
  const { refreshQueueState } = await import('/src/model/queuePause')
  await refreshQueueState()
  const { default: component } = await import('../views/QueueView.vue')
  const app = createSSRApp(component)
  app.component('RouterLink', { render: () => null })
  return renderToString(app)
}
const FOCUS = { paused: true, focus: true, state: 'paused', active: 0 }

describe('the Queue page during Focus', () => {
  it('queue page says Focus, not Paused', async () => {
    const html = await queuePage(FOCUS)
    expect(html).toContain('Focus mode is on')
    expect(html).toContain(QUEUE_BODY)
    expect(html).not.toContain('Downloads paused')
    expect(html).not.toContain('until resumed')
  })

  it('an ordinary pause still says Paused', async () => {
    const html = await queuePage({ ...FOCUS, focus: false })
    expect(html).toContain('Downloads paused')
    expect(html).toContain('Resume downloads')
    expect(html).not.toContain('Focus mode is on')
    expect(html).not.toContain('Turn off Focus')
  })

  it('says first that running downloads finish', async () => {
    const html = await queuePage({ ...FOCUS, state: 'pausing', active: 2 })
    expect(html).toContain('Focus mode is on')
    expect(html).toContain('Waiting for 2 downloads to finish.')
    expect(html.indexOf('Waiting for 2')).toBeLessThan(html.indexOf(QUEUE_BODY))
  })

  it('resume during Focus says it turns Focus off', async () => {
    const html = await queuePage(FOCUS)
    expect(html.match(/Turn off Focus and resume/g)).toHaveLength(1)
    // No second button that would say something else.
    expect(html).not.toContain('Resume downloads')
    expect(html).not.toContain('Pause downloads')
  })

  it('the empty In progress tab says why nothing runs', async () => {
    queue.items = [{ key: 'a', state: 'queued', song: {} }]
    expect(await queuePage(FOCUS)).toContain(`body="${QUEUE_BODY}"`)
    const paused = await queuePage({ ...FOCUS, focus: false })
    expect(paused).not.toContain(QUEUE_BODY)
  })

  it('a held song reads Waiting, not Paused', async () => {
    const { refreshQueueState } = await import('/src/model/queuePause')
    const { default: component } = await vi.importActual(
      '/src/components/queue/QueueItem.vue'
    )
    const row = async (state) => {
      api.getQueueState.mockResolvedValue({ data: state })
      await refreshQueueState()
      const item = { key: 'a', state: 'queued', song: { name: 'Song' } }
      return renderToString(createSSRApp(component, { item }))
    }
    const held = await row(FOCUS)
    expect(held).toContain('Waiting')
    expect(held).not.toContain('Paused')
    expect(await row({ ...FOCUS, focus: false })).toContain('Paused')
  })

  it('only admins see the button', async () => {
    admin.value = false
    const html = await queuePage(FOCUS)
    expect(html).toContain('Focus mode is on')
    expect(html).not.toContain('Turn off Focus and resume')
  })
})

async function globalControl(status, props) {
  control.status = {
    can_control: true,
    global_pause_supported: true,
    ...status,
  }
  const { default: component } =
    await import('/src/components/queue/GlobalQueueControl.vue')
  return renderToString(createSSRApp(component, props))
}

describe('the server-wide control during Focus', () => {
  it('names Focus on the button and in the message', async () => {
    const html = await globalControl(FOCUS)
    expect(html).toContain('Turn off Focus and resume')
    expect(html).toContain('Focus mode is on')
    expect(html).toContain(QUEUE_BODY)
    expect(html).not.toContain('Resume downloads and watches')
    expect(html).not.toContain('are paused')
  })

  it('still says that active work finishes', async () => {
    for (const compact of [false, true]) {
      const html = await globalControl(
        { ...FOCUS, state: 'pausing', active: 1 },
        { compact }
      )
      expect(html).toContain('Focus mode is on')
      expect(html).toContain('Finishing active work')
    }
  })

  it('an ordinary pause reads as before', async () => {
    const html = await globalControl({ ...FOCUS, focus: false })
    expect(html).toContain('Resume downloads and watches')
    expect(html).not.toContain('Focus')
  })
})

describe('starting the star ratings from the list', () => {
  const startable = [
    { kind: 'ratings', title: 'Star ratings', can_start: true },
  ]
  async function start(skipRated, answer) {
    ratings.options = {
      source: 'youtube_music',
      grading: 'artist',
      skip_rated: skipRated,
    }
    confirm.mockReset().mockResolvedValue(answer)
    api.startMaintenance.mockResolvedValue({ data: {} })
    const r = await page(view({ startable }))
    const button = findAll(
      r.root,
      (n) => n.tag === 'button' && textOf(n).includes('Start')
    )[0]
    button.props.onClick()
    await settle()
  }

  it('asks before it replaces stars set by hand', async () => {
    await start(false, false)
    expect(confirm).toHaveBeenCalledTimes(1)
    expect(api.startMaintenance).not.toHaveBeenCalled()

    await start(false, true)
    expect(api.startMaintenance).toHaveBeenCalledWith('ratings')
  })

  it('does not ask when songs with stars are skipped', async () => {
    await start(true, false)
    expect(confirm).not.toHaveBeenCalled()
    expect(api.startMaintenance).toHaveBeenCalledWith('ratings')
  })
})
