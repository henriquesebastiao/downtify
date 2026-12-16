import { describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw, nextTick } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

const stub = vi.hoisted(() => ({ default: { render: () => null } }))
vi.mock('/src/components/ui/UiBadge.vue', () => stub)
vi.mock('/src/components/ui/UiButton.vue', () => stub)
vi.mock('../components/maintenance/doctor/DoctorCover.vue', () => stub)
vi.mock('/src/model/player', () => ({
  usePlayer: () => ({ isPlaying: { value: false }, pause: vi.fn() }),
}))

import DuplicateGroupCard from '../components/maintenance/doctor/DuplicateGroupCard.vue'
import cardSource from '../components/maintenance/doctor/DuplicateGroupCard.vue?raw'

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

const client = forClient(DuplicateGroupCard, cardSource)

function element(tag) {
  return markRaw({ tag, props: {}, children: [], parent: null })
}

function findAll(node, test, found = []) {
  if (test(node)) found.push(node)
  for (const child of node.children || []) findAll(child, test, found)
  return found
}

function mount(props) {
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
  // The server build of a component asks for this.
  app.provide(Vue.ssrContextKey, {})
  app.mount(root)
  const inputs = (type) =>
    findAll(root, (n) => n.tag === 'input' && n.props.type === type)
  return { inputs, unmount: () => app.unmount() }
}

const group = {
  artist: 'Drake',
  title: 'One Dance',
  kind: 'exact',
  files: [
    { file: 'a/One Dance.flac', bytes: 3, playlists: [] },
    { file: 'b/One Dance.mp3', bytes: 2, playlists: ['Chill Mix'] },
  ],
}

describe('DuplicateGroupCard', () => {
  it('has a checkbox for "Merge N groups" that reports its state', () => {
    const onSelect = vi.fn()
    const card = mount({ group, selectable: true, selected: true, onSelect })
    const [box] = card.inputs('checkbox')

    expect(box.props.checked).toBe(true)
    box.props.onChange({ target: { checked: false } })
    expect(onSelect).toHaveBeenCalledWith(false)
    card.unmount()
  })

  it('starts on the suggested copy and reports another pick', async () => {
    const onPick = vi.fn()
    const card = mount({ group, selectable: true, onPick })
    const checked = () =>
      card.inputs('radio').map((r) => [r.props.value, r.props.checked])

    expect(checked()).toEqual([
      ['a/One Dance.flac', false],
      ['b/One Dance.mp3', true], // in a playlist
    ])
    card.inputs('radio')[0].props.onChange()
    await nextTick()
    expect(onPick).toHaveBeenCalledWith('a/One Dance.flac')
    expect(checked()[0]).toEqual(['a/One Dance.flac', true])
    card.unmount()
  })

  it('starts on the copy picked earlier on the page', () => {
    const card = mount({
      group,
      selectable: true,
      keepFile: 'a/One Dance.flac',
    })

    expect(card.inputs('radio')[0].props.checked).toBe(true)
    card.unmount()
  })

  it('has no checkbox where nothing is decided (the AI helper)', () => {
    const onPick = vi.fn()
    const card = mount({
      group,
      selectable: true,
      readonly: true,
      keepFile: 'b/One Dance.mp3',
      onPick,
    })

    expect(card.inputs('checkbox')).toEqual([])
    card.inputs('radio')[0].props.onChange()
    expect(onPick).not.toHaveBeenCalled()
    card.unmount()
  })

  it('has no checkbox outside the Doctor list', () => {
    const card = mount({ group })

    expect(card.inputs('checkbox')).toEqual([])
    card.unmount()
  })
})
