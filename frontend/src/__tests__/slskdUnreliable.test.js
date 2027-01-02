import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

// The Soulseek users asked last, in the slskd settings: the real
// component with the real English text.
const api = vi.hoisted(() => ({
  getSlskdUnreliable: vi.fn(),
  clearSlskdUnreliable: vi.fn(),
  clearAllSlskdUnreliable: vi.fn(),
}))
const ui = vi.hoisted(() => ({ toast: vi.fn(), confirm: vi.fn() }))
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/ui', () => ({ useUi: () => ui }))

function stub(tag) {
  return {
    __esModule: true,
    default: {
      inheritAttrs: false,
      setup:
        (_, { attrs, slots }) =>
        () =>
          h(tag, attrs, [
            attrs.label && h('b', attrs.label),
            attrs.description && h('i', attrs.description),
            slots.default?.(),
          ]),
    },
  }
}
vi.mock('/src/components/ui/UiButton.vue', () => stub('button'))
vi.mock('/src/components/ui/UiSkeletonRows.vue', () => stub('skeleton'))
vi.mock('/src/components/settings/SettingRow.vue', () => stub('row'))

import component from '/src/components/settings/SlskdUnreliable.vue'
import source from '/src/components/settings/SlskdUnreliable.vue?raw'

// Vitest compiles components for the server; this one is mounted.
function forClient() {
  const filename = 'SlskdUnreliable.vue'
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
  const Transition = (_, { slots }) => slots.default?.()
  const render = new Function('Vue', code)({ ...Vue, Transition })
  return { ...component, ssrRender: undefined, render }
}

const element = (tag) => markRaw({ tag, props: {}, children: [], parent: null })
function findAll(node, test, found = []) {
  if (test(node)) found.push(node)
  for (const child of node.children || []) findAll(child, test, found)
  return found
}
const textOf = (node) => node.text ?? (node.children || []).map(textOf).join('')

const open = []
async function mount() {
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
  const patchProp = (el, key, _prev, next) => (el.props[key] = next)
  const root = element('root')
  const app = createRenderer({ ...nodeOps, patchProp }).createApp(forClient())
  app.provide(Vue.ssrContextKey, {})
  app.mount(root)
  open.push(app)
  await settle()
  return {
    text: () => textOf(root),
    rows: () => findAll(root, (n) => n.tag === 'li').map(textOf),
    loading: () => findAll(root, (n) => n.tag === 'skeleton').length > 0,
    button: (label) =>
      findAll(
        root,
        (n) =>
          n.tag === 'button' &&
          (n.props['aria-label'] || textOf(n).trim()) === label
      )[0],
  }
}
async function settle() {
  for (let i = 0; i < 4; i += 1) {
    await Promise.resolve()
    await Vue.nextTick()
  }
}
async function press(button) {
  button.props.onClick()
  await settle()
}

const NOW = new Date('2027-01-01T12:00:00Z')
const flaky = {
  username: 'DJ "Zoë" a/b',
  stalls: 3,
  last_stall: '2027-01-01T11:50:00+00:00',
  goes_last_until: '2027-01-02T11:50:00+00:00',
}
const once = {
  username: 'once',
  stalls: 1,
  last_stall: '2027-01-01T11:40:00+00:00',
  goes_last_until: '2027-01-01T12:10:00+00:00',
}
const answer = (...users) => ({ data: { users } })

beforeEach(() => {
  vi.useFakeTimers({ now: NOW })
  vi.resetAllMocks()
  api.getSlskdUnreliable.mockResolvedValue(answer(flaky, once))
})
afterEach(() => {
  open.splice(0).forEach((app) => app.unmount())
  vi.useRealTimers()
})

describe('SlskdUnreliable', () => {
  it('lists who goes last, how often they stalled and until when', async () => {
    const view = await mount()

    const until = new Intl.DateTimeFormat('en', {
      dateStyle: 'medium',
      timeStyle: 'short',
    }).format(new Date(flaky.goes_last_until))
    const [first, second] = view.rows()
    expect(first).toContain('DJ "Zoë" a/b')
    expect(first).toContain('Stalled 3 times')
    expect(first).toContain('10 minutes ago')
    expect(first).toContain(`Asked last until ${until}`)
    expect(second).toContain('Stalled once')
  })

  it('says they are asked last, never blocked', async () => {
    expect((await mount()).text()).toContain('never blocked')
  })

  it('clears one user and shows who is left', async () => {
    const view = await mount()
    api.clearSlskdUnreliable.mockResolvedValue({ data: { removed: 1 } })
    api.getSlskdUnreliable.mockResolvedValue(answer(once))

    await press(view.button('Clear DJ "Zoë" a/b'))

    expect(api.clearSlskdUnreliable).toHaveBeenCalledExactlyOnceWith(
      'DJ "Zoë" a/b'
    )
    expect(view.rows()).toHaveLength(1)
    expect(view.rows()[0]).toContain('once')
  })

  it('clears everyone only after a yes', async () => {
    const view = await mount()
    ui.confirm.mockResolvedValue(false)
    await press(view.button('Clear all'))
    expect(api.clearAllSlskdUnreliable).not.toHaveBeenCalled()

    ui.confirm.mockResolvedValue(true)
    api.clearAllSlskdUnreliable.mockResolvedValue({ data: { removed: 2 } })
    api.getSlskdUnreliable.mockResolvedValue(answer())
    await press(view.button('Clear all'))

    expect(api.clearAllSlskdUnreliable).toHaveBeenCalledOnce()
    expect(view.rows()).toEqual([])
    expect(view.text()).toContain('Nobody is asked last right now.')
    expect(view.button('Clear all')).toBeUndefined()
  })

  it('keeps a user it could not clear, and says so', async () => {
    const view = await mount()
    api.clearSlskdUnreliable.mockRejectedValue(new Error('offline'))

    await press(view.button('Clear once'))

    expect(view.rows()).toHaveLength(2)
    expect(ui.toast).toHaveBeenCalledWith(expect.any(String), { kind: 'error' })
  })

  it('shows a skeleton, not the empty text, until the answer is here', async () => {
    let resolve
    api.getSlskdUnreliable.mockReturnValue(new Promise((r) => (resolve = r)))
    const view = await mount()
    expect(view.loading()).toBe(true)
    expect(view.text()).not.toContain('Nobody is asked last')

    resolve(answer())
    await settle()
    expect(view.loading()).toBe(false)
    expect(view.text()).toContain('Nobody is asked last')
  })

  it('offers another try when the list cannot be read', async () => {
    api.getSlskdUnreliable.mockRejectedValue(new Error('offline'))
    const view = await mount()
    expect(view.text()).toContain('Could not load the list.')
    expect(view.text()).not.toContain('Nobody is asked last')

    api.getSlskdUnreliable.mockResolvedValue(answer(once))
    await press(view.button('Try again'))
    expect(view.rows()).toHaveLength(1)
  })

  it('drops a user whose time is over while the page stays open', async () => {
    const view = await mount()
    api.getSlskdUnreliable.mockResolvedValue(answer(flaky))
    await vi.advanceTimersByTimeAsync(60000)
    await settle()
    expect(view.rows()).toHaveLength(1)
  })
})
