// Rendering a single-file component in a test without a DOM: Vitest builds
// components for the server here (Node), so its template is compiled again
// as a browser render function and mounted with a tiny custom renderer.
// Child components are best mocked as plain elements (`elementStub`), so
// their props and listeners land on the element and a test can call them.
import * as Vue from 'vue'
import { createRenderer, h, markRaw, nextTick } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

/** A mock module for a child component: renders `tag` with its slots. */
export function elementStub(tag) {
  return {
    default: {
      inheritAttrs: true,
      render() {
        const slots = this.$slots || {}
        const children = [slots.default?.(), slots.footer?.()]
          .flat()
          .filter(Boolean)
        return h(tag, null, children)
      },
    },
  }
}

/** `component` (as Vitest built it) with a browser render function. */
export function forClient(component, source) {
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
  const node = { tag, props: {}, children: [], parent: null, listeners: {} }
  node.addEventListener = (type, fn) => (node.listeners[type] = fn)
  node.removeEventListener = (type) => delete node.listeners[type]
  return markRaw(node)
}

export function findAll(node, test, found = []) {
  if (test(node)) found.push(node)
  for (const child of node.children || []) findAll(child, test, found)
  return found
}

export function textOf(node) {
  if (node.text !== undefined) return node.text
  return (node.children || []).map(textOf).join('')
}

/** Mount `client` (from `forClient`) with `props`. */
export function mount(client, props = {}) {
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
    render: () => h(client, props),
  })
  app.provide(Vue.ssrContextKey, {})
  app.mount(root)
  return {
    root,
    find: (test) => findAll(root, test),
    button: (label) =>
      findAll(
        root,
        (n) => n.tag === 'button' && textOf(n).trim().startsWith(label)
      )[0],
    text: () => textOf(root),
    unmount: () => app.unmount(),
  }
}

/** Let promises and Vue's updates run. */
export async function settle() {
  for (let i = 0; i < 4; i += 1) await nextTick()
}
