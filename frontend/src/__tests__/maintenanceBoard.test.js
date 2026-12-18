import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

// Buttons, panels and badges render as plain elements carrying their
// props and text, so the test can find them and press them.
vi.mock('/src/components/ui/UiButton.vue', async () => {
  const { h } = await import('vue')
  return {
    default: {
      inheritAttrs: false,
      setup:
        (_, { attrs, slots }) =>
        () =>
          h('button', attrs, slots.default?.()),
    },
  }
})
vi.mock('/src/components/ui/UiIconButton.vue', async () => {
  const { h } = await import('vue')
  return {
    default: {
      inheritAttrs: false,
      setup:
        (_, { attrs }) =>
        () =>
          h('button', attrs),
    },
  }
})
vi.mock('/src/components/ui/UiBadge.vue', async () => {
  const { h } = await import('vue')
  return {
    default: {
      inheritAttrs: false,
      setup:
        (_, { attrs, slots }) =>
        () =>
          h('badge', attrs, slots.default?.()),
    },
  }
})
vi.mock('/src/components/ui/UiPanel.vue', async () => {
  const { h } = await import('vue')
  return {
    default: {
      inheritAttrs: false,
      setup:
        (_, { attrs, slots }) =>
        () =>
          h('section', attrs, [slots.actions?.(), slots.default?.()]),
    },
  }
})
vi.mock('/src/components/maintenance/JobRow.vue', async () => {
  const { h } = await import('vue')
  return {
    default: {
      inheritAttrs: false,
      setup:
        (_, { attrs }) =>
        () =>
          h('job-row', attrs),
    },
  }
})

const api = vi.hoisted(() => ({
  maintenance: vi.fn(),
  moveMaintenanceRun: vi.fn(),
  pauseMaintenance: vi.fn(),
  removeMaintenanceRun: vi.fn(),
  stopMaintenanceRun: vi.fn(),
}))
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/auth', async () => {
  const { ref } = await import('vue')
  return { useAuth: () => ({ isAdmin: ref(true) }) }
})

import QueueBoard from '../components/maintenance/QueueBoard.vue'
import boardSource from '../components/maintenance/QueueBoard.vue?raw'
import RecentList from '../components/maintenance/RecentList.vue'
import recentSource from '../components/maintenance/RecentList.vue?raw'
import JobRowReal from '../components/maintenance/JobRow.vue?raw'
import {
  errorText,
  notifyWaiting,
  queueState,
  startErrorText,
  stepText,
  useMaintenance,
} from '/src/model/maintenance'
import { t } from '/src/i18n'
import { useUi } from '/src/model/ui'
import { jobLink } from '/src/lib/jobLink'
import viewSource from '../views/MaintenanceView.vue?raw'
import { createMemoryHistory, createRouter } from 'vue-router'

// Vitest builds the component for the server here (Node, no DOM): give it
// back its template as a browser render function, so it can be mounted
// with the renderer below and its listeners called.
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

const textOf = (node) => node.text ?? (node.children || []).map(textOf).join('')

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
  return {
    root,
    text: () => textOf(root),
    rows: () => findAll(root, (n) => n.props?.['data-run']),
    buttons: (node = root) => findAll(node, (n) => n.tag === 'button'),
    unmount: () => app.unmount(),
  }
}

const board = forClient(QueueBoard, boardSource)
const recent = forClient(RecentList, recentSource)

const job = (n) => ({
  run_id: `r${n}`,
  kind: `k${n}`,
  title: `Job ${n}`,
  position: n,
  screen: 'Settings',
})
const view = (over = {}) => ({
  running: [],
  waiting: [job(1), job(2), job(3)],
  paused: false,
  held: false,
  ...over,
})
const moves = (row, b) =>
  b
    .buttons(row)
    .map((btn) => btn.props['data-move'])
    .filter(Boolean)

describe('queue board', () => {
  it('board hides up on first and down on last', () => {
    const b = mount(board, { view: view() })
    const [first, middle, last] = b.rows()

    expect(moves(first, b)).toEqual(['down', 'remove'])
    expect(moves(middle, b)).toEqual(['up', 'down', 'remove'])
    expect(moves(last, b)).toEqual(['up', 'remove'])
    b.unmount()
  })

  it('one waiting job has neither up nor down', () => {
    const b = mount(board, { view: view({ waiting: [job(1)] }) })
    expect(moves(b.rows()[0], b)).toEqual(['remove'])
    b.unmount()
  })

  it('arrows ask for the new place, ✕ for removal', () => {
    const onMove = vi.fn()
    const onRemove = vi.fn()
    const b = mount(board, { view: view(), onMove, onRemove })
    const middle = b.rows()[1]
    const press = (what) =>
      b
        .buttons(middle)
        .find((btn) => btn.props['data-move'] === what)
        .props.onClick()

    press('up')
    expect(onMove).toHaveBeenLastCalledWith(job(2), 1)
    press('down')
    expect(onMove).toHaveBeenLastCalledWith(job(2), 3)
    press('remove')
    expect(onRemove).toHaveBeenCalledWith(job(2))
    b.unmount()
  })

  it('the arrows and ✕ name the job they act on', () => {
    const b = mount(board, { view: view() })
    const labels = b.buttons(b.rows()[1]).map((btn) => btn.props.label)
    expect(labels).toEqual([
      'Move up: Job 2',
      'Move down: Job 2',
      'Remove: Job 2',
    ])
    b.unmount()
  })

  it('names the first waiting job Next and numbers the rest', () => {
    const b = mount(board, { view: view() })
    const [first, second] = b.rows()
    expect(textOf(first)).toContain('Next')
    expect(textOf(second)).toContain('2')
    b.unmount()
  })

  it('paused shows Resume', () => {
    const onPause = vi.fn()
    const b = mount(board, { view: view({ paused: true }), onPause })
    const toggle = b.buttons().find((btn) => btn.props['data-pause'])

    expect(textOf(toggle)).toBe('Resume queue')
    expect(b.text()).toContain('Queue paused')
    toggle.props.onClick()
    expect(onPause).toHaveBeenCalledWith(false)
    b.unmount()
  })

  it('running shows Pause queue', () => {
    const onPause = vi.fn()
    const b = mount(board, { view: view(), onPause })
    const toggle = b.buttons().find((btn) => btn.props['data-pause'])

    expect(textOf(toggle)).toBe('Pause queue')
    toggle.props.onClick()
    expect(onPause).toHaveBeenCalledWith(true)
    b.unmount()
  })

  it('says when low memory holds the queue', () => {
    const b = mount(board, { view: view({ held: true }) })
    expect(b.text()).toContain('Held: low memory')
    b.unmount()
  })

  it('shows the running job, and says when nothing runs or waits', () => {
    const running = { key: 't1', title: 'Doctor', heavy: true }
    const b = mount(board, { view: view({ running: [running] }) })
    expect(findAll(b.root, (n) => n.tag === 'job-row')).toHaveLength(1)
    b.unmount()

    const empty = mount(board, { view: view({ waiting: [] }) })
    expect(empty.text()).toContain('Nothing is running or waiting.')
    empty.unmount()
  })

  it('jobs outside the queue are not shown as running now', () => {
    const heavy = { key: 't1', title: 'Doctor', heavy: true }
    const other = { key: 't2', title: 'Backup', heavy: false }
    const b = mount(board, {
      view: view({ running: [heavy, other], waiting: [] }),
    })
    const section = (name) =>
      findAll(b.root, (n) => n.props?.['data-running'] === name)
    expect(
      findAll(section('queue')[0], (n) => n.tag === 'job-row').map(
        (n) => n.props.job.title
      )
    ).toEqual(['Doctor'])
    const others = section('other')[0]
    expect(textOf(others)).toContain('Also running, outside the queue')
    expect(
      findAll(others, (n) => n.tag === 'job-row').map((n) => n.props.job.title)
    ).toEqual(['Backup'])
    b.unmount()
  })

  it('only a job outside the queue: the queue itself is empty', () => {
    const other = { key: 't2', title: 'Backup', heavy: false }
    const b = mount(board, { view: view({ running: [other], waiting: [] }) })
    expect(b.text()).toContain('Nothing is running or waiting.')
    expect(b.text()).toContain('Also running, outside the queue')
    b.unmount()
  })
})

describe('recent list', () => {
  it('skipped run shows its reason', () => {
    const r = mount(recent, {
      history: [
        {
          run_id: 'r1',
          title: 'Convert to MP3',
          state: 'skipped',
          error: 'Find low-bitrate songs failed',
        },
      ],
    })
    expect(r.text()).toContain('Skipped')
    expect(r.text()).toContain('Find low-bitrate songs failed')
    r.unmount()
  })

  it('a skipped run says its reason from the job it needed', () => {
    const r = mount(recent, {
      history: [
        {
          run_id: 'r1',
          title: 'Convert to MP3',
          state: 'skipped',
          error: 'Find formats to convert stopped',
          cause_kind: 'doctor_formats',
          cause_title: 'Find formats to convert',
          cause_state: 'stopped',
        },
      ],
    })
    expect(r.text()).toContain(
      "Didn't run because Find formats to convert was stopped"
    )
    r.unmount()
  })

  it('every state has its own label', () => {
    const states = ['done', 'stopped', 'failed', 'skipped', 'interrupted']
    const r = mount(recent, {
      history: states.map((state, i) => ({
        run_id: `r${i}`,
        title: 'Job',
        state,
      })),
    })
    const labels = findAll(r.root, (n) => n.tag === 'badge').map(textOf)
    expect(labels).toEqual([
      'Finished',
      'Stopped',
      'Failed',
      'Skipped',
      'Stopped by a restart',
    ])
    r.unmount()
  })
})

describe('board actions', () => {
  beforeEach(() => {
    api.maintenance.mockReset()
    api.maintenance.mockResolvedValue({ data: null })
    useUi().toasts.value = []
  })

  it('moveRun posts the position', async () => {
    api.moveMaintenanceRun.mockResolvedValue({ data: { moved: 'r2' } })
    const { moveRun } = useMaintenance()
    await moveRun('r2', 1)
    expect(api.moveMaintenanceRun).toHaveBeenCalledWith('r2', 1)
    // The board is read again, so the new order shows at once.
    expect(api.maintenance).toHaveBeenCalledTimes(1)
  })

  it('a move refused (404) still reads the queue again', async () => {
    api.moveMaintenanceRun.mockRejectedValue({ response: { status: 404 } })
    const { moveRun } = useMaintenance()
    await expect(moveRun('r2', 1)).rejects.toBeTruthy()
    expect(api.maintenance).toHaveBeenCalledTimes(1)
  })

  it('a removal refused still reads the queue again', async () => {
    api.removeMaintenanceRun.mockRejectedValue({ response: { status: 404 } })
    const { remove } = useMaintenance()
    await expect(remove('r2')).rejects.toBeTruthy()
    expect(api.maintenance).toHaveBeenCalledTimes(1)
  })

  it('stopRun posts the stop and reads the queue again', async () => {
    api.stopMaintenanceRun.mockResolvedValue({ data: { stopping: 'r1' } })
    const { stopRun } = useMaintenance()
    await stopRun('r1')
    expect(api.stopMaintenanceRun).toHaveBeenCalledWith('r1')
    expect(api.maintenance).toHaveBeenCalledTimes(1)
  })

  it('setPaused posts the choice', async () => {
    api.pauseMaintenance.mockResolvedValue({ data: { paused: true } })
    const { setPaused } = useMaintenance()
    await setPaused(true)
    expect(api.pauseMaintenance).toHaveBeenCalledWith(true)
    expect(api.maintenance).toHaveBeenCalledTimes(1)
  })

  it('a queued answer names the job it runs after', () => {
    notifyWaiting({
      status: 202,
      data: { waiting: true, position: 2, ahead_title: 'Doctor scan' },
    })
    expect(useUi().toasts.value[0].text).toBe('Queued: runs after Doctor scan')
  })
})

describe('final fixes', () => {
  it('a failed start says its refusal in words, not its code', () => {
    const r = mount(recent, {
      history: [
        {
          run_id: 'r1',
          title: 'Find formats to convert',
          state: 'failed',
          error: 'formats_none',
          error_code: 'formats_none',
        },
      ],
    })
    expect(r.text()).toContain('Pick at least one format.')
    expect(r.text()).not.toContain('formats_none')
    r.unmount()
  })

  it('an unknown refusal code falls back to the server text', () => {
    expect(
      errorText({ error: 'Something broke', error_code: 'no_such_code' })
    ).toBe('Something broke')
    expect(errorText({ error: 'Plain' })).toBe('Plain')
  })

  it('a refused start says why, in words', () => {
    expect(startErrorText({ code: 'formats_none' })).toBe(
      'Pick at least one format.'
    )
    expect(startErrorText({ code: 'doctor_busy' })).toBe(
      t('maintenance.doctorBusy')
    )
    expect(startErrorText('Loudness is already running')).toBe(
      'Loudness is already running'
    )
    expect(startErrorText({ code: 'no_such_code' })).toBe(
      t('maintenance.startFailed')
    )
    expect(startErrorText(undefined)).toBe(t('maintenance.startFailed'))
  })

  it('a Doctor step key is said in words; an unknown one is not shown', () => {
    expect(stepText({ step_key: 'broken_decode', step: '' })).toBe(
      'Decoding each song…'
    )
    expect(stepText({ step_key: 'brand_new', step: '' })).toBe('')
    expect(stepText({ step: 'Measuring loudness' })).toBe('Measuring loudness')
  })

  it('knows when a kind already runs or waits', () => {
    const data = {
      running: [
        { kind: 'loudness', heavy: true },
        { kind: 'wanted', heavy: false },
      ],
      waiting: [{ kind: 'doctor_health' }],
    }
    expect(queueState(data, 'loudness')).toBe('running')
    expect(queueState(data, 'doctor_health')).toBe('waiting')
    expect(queueState(data, 'wanted')).toBe('')
    expect(queueState(data, 'ratings')).toBe('')
    expect(queueState(null, 'ratings')).toBe('')
  })

  it('waiting titles wrap to two lines on narrow screens', () => {
    const b = mount(board, { view: view() })
    const title = findAll(
      b.rows()[0],
      (n) => n.tag === 'p' && textOf(n) === 'Job 1'
    )[0]
    expect(title.props.class).toContain('max-sm:line-clamp-2')
    expect(title.props.class).not.toMatch(/(^| )truncate( |$)/)
    b.unmount()
  })

  it('the running row wraps its title and says its step in words', () => {
    expect(JobRowReal).toContain('max-sm:line-clamp-2')
    expect(JobRowReal).toContain('stepText(props.job')
  })
})

describe('job links', () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/maintenance', name: 'Maintenance', component: {} },
      { path: '/settings', name: 'Settings', component: {} },
    ],
  })

  it("Open goes to the job's section", async () => {
    const { default: actual } = await vi.importActual(
      '/src/components/maintenance/JobRow.vue'
    )
    const row = forClient(actual, JobRowReal)
    const r = mount(row, {
      job: {
        key: 'k',
        kind: 'low_bitrate_find',
        title: 'Find low-bitrate songs',
        done: 1,
        total: 2,
        screen: 'Maintenance',
        section: 'low-bitrate',
      },
    })
    const links = r
      .buttons()
      .map((b) => b.props.to)
      .filter(Boolean)
    expect(links.length).toBeGreaterThan(0)
    for (const to of links) {
      expect(router.resolve(to).fullPath).toBe('/maintenance#low-bitrate')
    }
    r.unmount()
  })

  it('a job without a section goes to its screen', () => {
    expect(jobLink({ screen: 'Settings', section: '' })).toEqual({
      name: 'Settings',
    })
    expect(router.resolve(jobLink({ screen: 'Settings' })).fullPath).toBe(
      '/settings'
    )
    expect(
      jobLink({ screen: 'Maintenance', section: 'youtube-upgrade' })
    ).toEqual({ name: 'Maintenance', hash: '#youtube-upgrade' })
  })

  it('the Maintenance page opens jobs by their section', () => {
    expect(viewSource).not.toContain(':to="{ name: job.screen }"')
    expect(viewSource.match(/:to="jobLink\(job\)"/g)).toHaveLength(2)
  })
})

describe("the running row's Stop", () => {
  async function row(job) {
    const { default: actual } = await vi.importActual(
      '/src/components/maintenance/JobRow.vue'
    )
    return mount(forClient(actual, JobRowReal), { job })
  }
  const base = {
    key: 'k',
    run_id: 'r1',
    title: 'Sharpen artist pictures',
    done: 3,
    total: 10,
    screen: 'Maintenance',
    section: 'artist-pictures',
  }

  it('a stoppable job gets a Stop button, not a link', async () => {
    const r = await row({ ...base, stoppable: true })
    const stop = r.buttons().find((b) => 'data-stop' in b.props)
    expect(stop).toBeTruthy()
    expect(stop.props.to).toBeUndefined()
    expect(typeof stop.props.onClick).toBe('function')
    r.unmount()
  })

  it('a job the board cannot stop links to its section', async () => {
    const r = await row({ ...base, stoppable: false })
    expect(r.buttons().some((b) => 'data-stop' in b.props)).toBe(false)
    expect(r.buttons().filter((b) => b.props.to).length).toBe(2)
    r.unmount()
  })

  it("the board passes a row's Stop on with its job", () => {
    expect(boardSource).toContain('@stop="emit(\'stop\', job)"')
    expect(viewSource).toContain('@stop="stop"')
  })
})
