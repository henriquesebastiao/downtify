import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw, onMounted } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

const stubs = vi.hoisted(() => ({
  element: (tag) => ({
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

import MaintenanceSection from '../components/maintenance/MaintenanceSection.vue'
import sectionSource from '../components/maintenance/MaintenanceSection.vue?raw'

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
    render: () => h(client, props, { default: () => h(body) }),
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

  it('unknown id is ignored', async () => {
    const model = await import('../model/maintenanceSections')
    expect(model.openFromHash('#doctor')).toBeNull()
    expect(model.isOpen('doctor')).toBe(false)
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
})
