import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw, nextTick, ssrContextKey } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

// Each part of the kit as a plain element carrying what it was given.
const kit = vi.hoisted(() => (name) => ({
  default: {
    inheritAttrs: false,
    render() {
      const slots = Object.values(this.$slots).flatMap((slot) => slot())
      return globalThis.__h(name, this.$attrs, slots)
    },
  },
}))
vi.mock('../components/ui/AppIcon.vue', () => kit('icon'))
vi.mock('../components/ui/UiBadge.vue', () => kit('badge'))
vi.mock('../components/ui/UiButton.vue', () => kit('button'))
vi.mock('../components/ui/UiModal.vue', () => kit('modal'))
vi.mock('../components/ui/UiSkeletonRows.vue', () => kit('skeleton'))
vi.mock('../components/ui/UiSwitch.vue', () => kit('switch'))
vi.mock('../components/settings/SettingGroup.vue', () => kit('group'))
vi.mock('../components/settings/SettingRow.vue', () => kit('row'))
vi.mock('/src/model/api', () => ({
  default: {
    listBrowsers: vi.fn(),
    keepBrowser: vi.fn(),
    signOutBrowser: vi.fn(),
    signOutEverywhere: vi.fn(),
  },
}))
const auth = vi.hoisted(() => ({
  user: { value: { id: 7 } },
  load: vi.fn(),
  signOut: vi.fn(),
}))
vi.mock('/src/model/auth', () => ({ useAuth: () => auth }))
const ui = vi.hoisted(() => ({ toast: vi.fn(), confirm: vi.fn() }))
vi.mock('/src/model/ui', () => ({ useUi: () => ui }))

import API from '/src/model/api'
import BrowsersSettings from '../components/settings/BrowsersSettings.vue'
import source from '../components/settings/BrowsersSettings.vue?raw'

globalThis.__h = h

// Vitest builds the component for the server (no DOM here): give it back
// its template as a browser render function.
function forClient(component) {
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
const client = forClient(BrowsersSettings)

const element = (tag, text = '') =>
  markRaw({ tag, text, props: {}, children: [], parent: null })
const { createApp } = createRenderer({
  createElement: (tag) => element(tag),
  createText: (text) => element('#text', text),
  createComment: () => element('#comment'),
  setText: (node, text) => (node.text = text),
  setElementText: (node, text) => {
    node.children = [element('#text', text)]
  },
  parentNode: (node) => node.parent,
  nextSibling: (node) =>
    node.parent?.children[node.parent.children.indexOf(node) + 1] || null,
  patchProp: (node, key, _old, value) => (node.props[key] = value),
  insert(node, parent, anchor) {
    node.parent?.children.splice(node.parent.children.indexOf(node), 1)
    node.parent = parent
    const at = anchor ? parent.children.indexOf(anchor) : -1
    parent.children.splice(at < 0 ? parent.children.length : at, 0, node)
  },
  remove(node) {
    node.parent?.children.splice(node.parent.children.indexOf(node), 1)
    node.parent = null
  },
})

const all = (node, tag) => [
  ...(node.tag === tag ? [node] : []),
  ...node.children.flatMap((child) => all(child, tag)),
]
const text = (node) => node.text + node.children.map(text).join('')

const browser = (id, extra = {}) => ({
  id,
  name: 'Firefox on Linux',
  current: false,
  created_at: '2026-12-01T09:12:44+00:00',
  last_seen_at: '2026-12-30T18:03:10+00:00',
  last_ip: '10.0.0.9',
  keep_signed_in: false,
  ...extra,
})

let root
const settle = async () => {
  for (let i = 0; i < 8; i++) await nextTick()
}
const rows = () => all(root, 'li')
const press = async (node, label) => {
  const buttons = all(node, 'button').filter((b) => text(b).includes(label))
  await buttons.at(-1).props.onClick()
  await settle()
}
const flip = async (node, on) => {
  await node.props['onUpdate:modelValue'](on)
  await settle()
}

async function mount(devices = []) {
  API.listBrowsers.mockResolvedValue({
    data: [browser('here', { current: true }), browser('there', { name: '' })],
  })
  const signedOut = vi.fn()
  root = element('root')
  const app = createApp({
    render: () => h(client, { devices, onSignedOut: signedOut }),
  })
  // What the server build of the component notes its files in.
  app.provide(ssrContextKey, {})
  app.mount(root)
  await settle()
  return signedOut
}

beforeEach(() => {
  vi.resetAllMocks()
})

describe('signed-in browsers', () => {
  it('lists them, marking this one', async () => {
    await mount()
    expect(rows()).toHaveLength(2)
    expect(text(rows()[0])).toContain('This browser')
    expect(text(rows()[0])).toContain('10.0.0.9')
    expect(text(rows()[1])).not.toContain('This browser')
    expect(text(rows()[1])).toContain('Unknown browser')
  })

  it('renews this browser’s cookie when it is kept signed in', async () => {
    await mount()
    API.keepBrowser.mockResolvedValue({})
    await flip(all(rows()[1], 'switch')[0], true)
    expect(API.keepBrowser).toHaveBeenCalledWith('there', true)
    expect(auth.load).not.toHaveBeenCalled()

    await flip(all(rows()[0], 'switch')[0], true)
    expect(API.keepBrowser).toHaveBeenCalledWith('here', true)
    expect(auth.load).toHaveBeenCalledOnce()
  })

  it('signs out one browser, once confirmed', async () => {
    await mount()
    ui.confirm.mockResolvedValueOnce(false).mockResolvedValue(true)
    API.signOutBrowser.mockResolvedValue({})
    await press(rows()[1], 'Sign out')
    expect(API.signOutBrowser).not.toHaveBeenCalled()

    await press(rows()[1], 'Sign out')
    expect(API.signOutBrowser).toHaveBeenCalledWith('there')
    expect(rows()).toHaveLength(1)

    await press(rows()[0], 'Sign out')
    expect(auth.signOut).toHaveBeenCalledOnce()
  })

  it('signs out everywhere but here and the apps kept', async () => {
    const signedOut = await mount([
      { id: 'phone', name: 'Pixel', user_id: 7 },
      { id: 'theirs', name: 'Galaxy', user_id: 8 },
    ])
    API.signOutEverywhere.mockResolvedValue({})
    const [modal] = all(root, 'modal')
    const labels = all(modal, 'switch').map((s) => s.props.label)
    expect(labels).toEqual(['Keep this browser signed in', 'Pixel'])

    await flip(all(modal, 'switch')[1], true)
    await press(modal, 'Sign out everywhere')
    expect(API.signOutEverywhere).toHaveBeenCalledWith({
      keepThisBrowser: true,
      keepDevices: ['phone'],
    })
    expect(signedOut).toHaveBeenCalled()
  })
})
