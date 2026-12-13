import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, createSSRApp, h, markRaw } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'
import en from '/src/i18n/locales/en.js'
import {
  beforeInstant,
  errorKey,
  NO_COPY_REASONS,
  triedWith,
} from '/src/lib/youtubeUpgrade'

// Recheck songs with no slskd copy: the helpers, the panel and the
// section, on the real components with the real English text.
const api = vi.hoisted(() => ({
  youtubeUpgradeStatus: vi.fn(),
  youtubeUpgradeFiles: vi.fn(),
  youtubeUpgradeStop: vi.fn(),
  youtubeRecheckCount: vi.fn(),
  youtubeRecheckStart: vi.fn(),
}))
const toast = vi.hoisted(() => vi.fn())
// What the Maintenance queue says of the recheck job: '', waiting, running.
const queue = vi.hoisted(() => ({}))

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
            attrs.description && h('i', attrs.description),
          ]),
    },
  }
}

const sources = import.meta.glob(
  [
    '../components/maintenance/RecheckPanel.vue',
    '../components/maintenance/sections/YoutubeUpgradeSection.vue',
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
vi.doMock('/src/components/maintenance/RecheckPanel.vue', () =>
  real('/src/components/maintenance/RecheckPanel.vue')
)
vi.doMock(
  '/src/components/maintenance/sections/YoutubeUpgradeSection.vue',
  () => real('/src/components/maintenance/sections/YoutubeUpgradeSection.vue')
)
for (const path of [
  '/src/components/ui/UiBadge.vue',
  '/src/components/ui/UiEmpty.vue',
  '/src/components/ui/UiPanel.vue',
  '/src/components/ui/UiProgress.vue',
  '/src/components/ui/UiSwitch.vue',
]) {
  vi.doMock(path, () => stub('stub'))
}
vi.doMock('/src/components/ui/UiButton.vue', () => stub('button'))
vi.doMock('/src/components/ui/UiInput.vue', () => stub('input'))
vi.mock('/src/config', () => ({
  default: { PROTOCOL: 'http:', BACKEND: 'localhost', PORT: 1, BASEURL: '' },
}))
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/auth', async () => {
  const { computed } = await import('vue')
  return { useAuth: () => ({ isAdmin: computed(() => true) }) }
})
vi.mock('/src/model/ui', () => ({ useUi: () => ({ toast, confirm: vi.fn() }) }))
vi.mock('/src/model/library', () => ({ useLibrary: () => ({ load: vi.fn() }) }))
vi.mock('/src/model/maintenance', async () => {
  const { ref } = await import('vue')
  const waiting = await vi.importActual('/src/model/waiting')
  queue.state = ref('')
  return {
    startedBody: waiting.startedBody,
    queueState: () => queue.state.value,
    useMaintenance: () => ({ view: ref(null) }),
  }
})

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
  return {
    text: () => textOf(root),
    radio: (value) =>
      findAll(
        root,
        (n) => n.props?.type === 'radio' && n.props.value === value
      )[0],
    date: () => findAll(root, (n) => n.props?.type === 'date')[0],
    button: (label) =>
      findAll(root, (n) => n.tag === 'button' && textOf(n).includes(label))[0],
  }
}
async function settle() {
  for (let i = 0; i < 4; i += 1) {
    await new Promise((resolve) => setTimeout(resolve, 0))
    await Vue.nextTick()
  }
}
async function pick(view, value) {
  view.radio(value).props.onChange()
  await settle()
}

describe('triedWith', () => {
  const t = (key, values) => {
    const text = key.split('.').reduce((cur, k) => cur?.[k], en)
    return text.replace(/\{(\w+)\}/g, (_, name) => values[name])
  }
  const tried_at = '2026-12-10T12:00:00+00:00'

  it('says when and by which rules a song was judged', () => {
    const settings = {
      formats: ['mp3', 'm4a', 'ogg', 'opus'],
      min_kbps: 256,
      min_match: 8,
      length_seconds: 5,
      length_percent: 3,
      mix_percent: 10,
    }
    const text = triedWith({ tried_at, settings }, t, 'en')
    expect(text).toContain('Dec 10, 2026')
    expect(text).toContain(
      'with: MP3, M4A, OGG, Opus from 256 kbps, length within 5 s or 3% (mixes 10%)'
    )
  })

  it('says the settings were not saved when there are none', () => {
    for (const settings of [null, undefined, {}.nothing]) {
      expect(triedWith({ tried_at, settings }, t, 'en')).toBe(
        'No slskd copy, tried Dec 10, 2026. Settings weren’t saved back then.'
      )
    }
  })

  it('shows a dash for what the saved settings do not have', () => {
    const text = triedWith(
      { tried_at: '', settings: { formats: [], min_kbps: 256 } },
      t,
      'en'
    )
    expect(text).toBe(
      'No slskd copy, tried — with: — from 256 kbps, length within — s or —% (mixes —%)'
    )
  })
})

describe('beforeInstant', () => {
  const zone = process.env.TZ
  afterEach(() => {
    if (zone === undefined) delete process.env.TZ
    else process.env.TZ = zone
  })

  it('is local midnight as a UTC instant, in two time zones', () => {
    process.env.TZ = 'Asia/Tokyo'
    expect(beforeInstant('2026-12-10')).toBe('2026-12-09T15:00:00.000Z')
    process.env.TZ = 'America/New_York'
    expect(beforeInstant('2026-12-10')).toBe('2026-12-10T05:00:00.000Z')
  })

  it('is empty for text that is not a date', () => {
    for (const text of ['', null, '10/12/2026', '2026-02-31', '2026-13-01']) {
      expect(beforeInstant(text)).toBe('')
    }
  })
})

describe('errors and reasons', () => {
  it('has texts for the new refusals', () => {
    for (const code of ['bad_date', 'nothing_to_recheck', 'recheck_running']) {
      const key = errorKey(code)
      expect(key).toBe(`youtubeUpgrade.errors.${code}`)
      expect(key.split('.').reduce((cur, k) => cur?.[k], en)).toBeTruthy()
    }
  })

  it('lists the reasons that mean no slskd copy', () => {
    expect([...NO_COPY_REASONS].sort()).toEqual([
      'copy_is_transcode',
      'length_mismatch',
      'low_confidence',
      'no_match',
      'no_results',
      'not_better',
      'quality_filtered',
      'tag_mismatch',
      'unreadable',
      'weak_match',
    ])
  })
})

describe('the Recheck panel', () => {
  let RecheckPanel
  const noCopy = { total: 7, different: 2, unknown: 3 }
  beforeEach(async () => {
    vi.resetAllMocks()
    api.youtubeRecheckCount.mockImplementation(async (which) => ({
      data: { count: { all: 7, different: 2, before: 4 }[which] },
    }))
    RecheckPanel = (
      await import('/src/components/maintenance/RecheckPanel.vue')
    ).default
  })
  afterEach(() => open.splice(0).forEach((app) => app.unmount()))

  it('is hidden when no song has lacked a slskd copy', async () => {
    const view = mount(RecheckPanel, { noCopy: { total: 0 } })
    await settle()
    expect(view.text()).not.toContain('Recheck')
  })

  it('shows its texts and counts the songs the filter picks', async () => {
    const view = mount(RecheckPanel, { noCopy })
    await settle()
    expect(view.text()).toContain(en.youtubeUpgrade.recheck.title)
    expect(view.text()).toContain(en.youtubeUpgrade.recheck.hint)
    expect(view.text()).toContain('What counts here: Formats to avoid')
    expect(view.button('Recheck').props.disabled).toBe(false)
    expect(view.text()).toContain('Recheck 7 songs')
    expect(view.text()).toContain(
      '3 songs were tried before Downtify saved settings'
    )
    await pick(view, 'different')
    expect(api.youtubeRecheckCount).toHaveBeenLastCalledWith('different', null)
    expect(view.text()).toContain('Recheck 2 songs')
  })

  it('does not ask for counts while hidden', async () => {
    const view = mount(RecheckPanel, { noCopy: { total: 0 } })
    await settle()
    expect(view.text()).not.toContain('Recheck')
    expect(api.youtubeRecheckCount).not.toHaveBeenCalled()
  })

  it('is off at 0 songs, and while the date is missing', async () => {
    api.youtubeRecheckCount.mockResolvedValue({ data: { count: 0 } })
    const none = mount(RecheckPanel, { noCopy })
    await settle()
    expect(none.button('Recheck').props.disabled).toBe(true)

    api.youtubeRecheckCount.mockImplementation(async () => ({
      data: { count: 4 },
    }))
    const view = mount(RecheckPanel, { noCopy })
    await settle()
    await pick(view, 'before')
    expect(view.button('Recheck').props.disabled).toBe(true)
    expect(api.youtubeRecheckCount).not.toHaveBeenCalledWith(
      'before',
      expect.anything()
    )
    view.date().props['onUpdate:modelValue']('2026-12-10')
    await settle()
    expect(api.youtubeRecheckCount).toHaveBeenLastCalledWith(
      'before',
      beforeInstant('2026-12-10')
    )
    expect(view.button('Recheck').props.disabled).toBe(false)
  })

  it('is off while a recheck runs or waits, and says so', async () => {
    const running = mount(RecheckPanel, { noCopy, rechecking: true })
    await settle()
    expect(running.button('Recheck').props.disabled).toBe(true)
    expect(running.text()).toContain('A recheck is running.')
    const queued = mount(RecheckPanel, { noCopy, queued: true })
    await settle()
    expect(queued.button('Recheck').props.disabled).toBe(true)
    expect(queued.text()).toContain('A recheck is waiting its turn.')
  })

  it('hands up the status of a recheck that started', async () => {
    const started = vi.fn()
    api.youtubeRecheckStart.mockResolvedValue({
      status: 200,
      data: { started: true, running: true, recheck: true },
    })
    const view = mount(RecheckPanel, { noCopy, onStarted: started })
    await settle()
    view.button('Recheck').props.onClick()
    await settle()
    expect(api.youtubeRecheckStart).toHaveBeenCalledWith('all', null)
    expect(started).toHaveBeenCalledWith({
      started: true,
      running: true,
      recheck: true,
    })
  })

  it('says it waits its turn on a 202 answer', async () => {
    const started = vi.fn()
    api.youtubeRecheckStart.mockResolvedValue({
      status: 202,
      data: { waiting: true, position: 2, ahead_title: 'the Doctor' },
    })
    const view = mount(RecheckPanel, { noCopy, onStarted: started })
    await settle()
    view.button('Recheck').props.onClick()
    await settle()
    expect(toast).toHaveBeenCalledTimes(1)
    expect(toast.mock.calls[0][0]).toContain('the Doctor')
    expect(started).not.toHaveBeenCalled()
  })

  it('shows the text of a refusal', async () => {
    api.youtubeRecheckStart.mockRejectedValue({
      response: { data: { detail: { code: 'nothing_to_recheck' } } },
    })
    const view = mount(RecheckPanel, { noCopy })
    await settle()
    view.button('Recheck').props.onClick()
    await settle()
    expect(view.text()).toContain(en.youtubeUpgrade.errors.nothing_to_recheck)
  })
})

describe('the YouTube upgrade section', () => {
  let Section
  const counts = { failed: 1500, upgraded: 0 }
  const status = (over = {}) => ({
    counts,
    reasons: [{ reason: 'no_match', count: 1500 }],
    no_copy: { total: 1500, different: 1, unknown: 0 },
    settings: null,
    nightly: false,
    slskd: true,
    trash: true,
    running: false,
    recheck: false,
    analysing: { done: 0, total: 0 },
    ...over,
  })
  beforeEach(async () => {
    vi.resetAllMocks()
    queue.state.value = ''
    api.youtubeRecheckCount.mockResolvedValue({ data: { count: 5 } })
    api.youtubeUpgradeFiles.mockImplementation(async (state) => ({
      data: {
        files:
          state === 'failed'
            ? Array.from({ length: 1000 }, (_, i) => ({
                file: `Artist/Song ${i}.mp3`,
                reason: 'no_match',
                tried_at: '2026-12-10T12:00:00+00:00',
                settings: i ? null : { formats: ['mp3'], min_kbps: 256 },
                differs: i ? null : true,
              }))
            : [],
      },
    }))
    Section = (
      await import('/src/components/maintenance/sections/YoutubeUpgradeSection.vue')
    ).default
  })
  afterEach(() => open.splice(0).forEach((app) => app.unmount()))

  it('lists the songs of one reason, and says when it is cut', async () => {
    api.youtubeUpgradeStatus.mockResolvedValue({ data: status() })
    const view = mount(Section, {})
    await settle()
    view.button(en.youtubeUpgrade.showSongs).props.onClick()
    await settle()
    expect(api.youtubeUpgradeFiles).toHaveBeenCalledWith(
      'failed',
      1000,
      'no_match'
    )
    expect(view.text()).toContain('Artist/Song 0.mp3')
    expect(view.text()).toContain('No slskd copy, tried Dec 10, 2026 with: MP3')
    expect(view.text()).toContain(en.youtubeUpgrade.otherSettings)
    expect(view.text()).toContain('Settings weren’t saved back then.')
    expect(view.text()).toContain('Only the first 1,000 songs are listed.')
  })

  it('says a recheck is running, and Stop works', async () => {
    api.youtubeUpgradeStatus.mockResolvedValue({
      data: status({ running: true, recheck: true }),
    })
    api.youtubeUpgradeStop.mockResolvedValue({
      data: status({ running: true, recheck: true }),
    })
    const view = mount(Section, {})
    await settle()
    expect(view.text()).toContain(en.youtubeUpgrade.rechecking)
    view.button(en.youtubeUpgrade.stop).props.onClick()
    await settle()
    expect(api.youtubeUpgradeStop).toHaveBeenCalledTimes(1)
  })

  it('forgets the songs of a closed group after a load', async () => {
    api.youtubeUpgradeStatus.mockResolvedValue({ data: status() })
    const view = mount(Section, {})
    await settle()
    const filesOf = () =>
      api.youtubeUpgradeFiles.mock.calls.filter((c) => c[0] === 'failed')
    view.button(en.youtubeUpgrade.showSongs).props.onClick()
    await settle()
    expect(filesOf()).toHaveLength(1)
    view.button(en.youtubeUpgrade.hideSongs).props.onClick()
    await settle()
    // A run ends: the status is read again while the group is closed.
    api.youtubeUpgradeStatus.mockResolvedValue({
      data: status({ running: true }),
    })
    queue.state.value = 'running'
    await settle()
    api.youtubeUpgradeStatus.mockResolvedValue({ data: status() })
    queue.state.value = ''
    await settle()
    view.button(en.youtubeUpgrade.showSongs).props.onClick()
    await settle()
    expect(filesOf()).toHaveLength(2)
  })

  it('keeps Recheck off when a queued recheck starts', async () => {
    api.youtubeUpgradeStatus.mockResolvedValue({ data: status() })
    queue.state.value = 'waiting'
    const view = mount(Section, {})
    await settle()
    expect(view.button('Recheck').props.disabled).toBe(true)
    const reads = api.youtubeUpgradeStatus.mock.calls.length
    // It starts: the page's old status still says idle.
    queue.state.value = 'running'
    await settle()
    expect(api.youtubeUpgradeStatus.mock.calls.length).toBe(reads + 1)
    expect(view.button('Recheck').props.disabled).toBe(true)
    expect(view.text()).toContain('A recheck is running.')
  })
})
