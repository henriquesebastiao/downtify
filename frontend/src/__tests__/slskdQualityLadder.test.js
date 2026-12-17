import { describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { createRenderer, h, markRaw, nextTick, reactive } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

const stub = vi.hoisted(() => ({ default: { render: () => null } }))
vi.mock('/src/components/ui/AppIcon.vue', () => stub)
vi.mock('/src/model/api', () => ({ default: {} }))
vi.mock('/src/model/auth', async () => {
  const { ref } = await import('vue')
  return { useAuth: () => ({ loaded: ref(false), isAdmin: ref(false) }) }
})

import SlskdQualityLadder from '../components/settings/SlskdQualityLadder.vue'
import ladderSource from '../components/settings/SlskdQualityLadder.vue?raw'
import SettingRow from '../components/settings/SettingRow.vue'
import rowSource from '../components/settings/SettingRow.vue?raw'
import { t } from '../i18n'
import { DEFAULT_SLSKD_LADDER } from '../model/settings'
import { moveLine } from '../lib/slskdLadder'

// Vitest builds components for the server here (Node, no DOM): give them
// back their templates as browser render functions, so they can be
// mounted with the renderer below and their listeners called.
function forClient(component, source, components = {}) {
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
  const setup = component.setup
    ? (props, ctx) => ({ ...component.setup(props, ctx), ...components })
    : undefined
  return { ...component, setup, ssrRender: undefined, render }
}

const row = forClient(SettingRow, rowSource)
const ladderView = forClient(SlskdQualityLadder, ladderSource, {
  SettingRow: row,
})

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

function clone(value) {
  return JSON.parse(JSON.stringify(value))
}

function mount({ ladder = clone(DEFAULT_SLSKD_LADDER), avoid = [] } = {}) {
  const state = reactive({ ladder, avoid })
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
    render: () =>
      h(ladderView, {
        modelValue: state.ladder,
        avoidFormats: state.avoid,
        'onUpdate:modelValue': (value) => (state.ladder = value),
      }),
  })
  app.provide(Vue.ssrContextKey, {})
  app.mount(root)
  const all = (attr, value) =>
    findAll(
      root,
      (n) =>
        n.props &&
        n.props[attr] !== undefined &&
        (value === undefined || n.props[attr] === value)
    )
  const one = (attr, value) => all(attr, value)[0]
  // The list rows, top to bottom: bands, lines and the YouTube marker.
  const listOrder = () =>
    findAll(
      root,
      (n) =>
        n.props &&
        (n.props['data-band'] !== undefined ||
          n.props['data-line'] !== undefined ||
          n.props['data-youtube-marker'] !== undefined)
    ).map(
      (n) =>
        n.props['data-band'] ||
        (n.props['data-line'] ? `line:${n.props['data-line']}` : 'youtube')
    )
  return { root, state, all, one, listOrder, unmount: () => app.unmount() }
}

const bandCheckbox = (view, band) =>
  findAll(
    view.one('data-band', band),
    (n) => n.tag === 'input' && n.props.type === 'checkbox'
  )[0]

describe('SlskdQualityLadder', () => {
  it('renders bands in fixed order with ticks', () => {
    const view = mount()
    const bands = view.listOrder().filter((id) => !id.includes(':'))
    expect(bands.filter((id) => id !== 'youtube')).toEqual([
      'lossless',
      'high',
      'mid',
      'low',
      'poor',
      'trash',
      'unknown',
    ])
    expect(bandCheckbox(view, 'lossless').props.checked).toBe(false)
    expect(bandCheckbox(view, 'high').props.checked).toBe(true)
    expect(bandCheckbox(view, 'mid').props.checked).toBe(true)
    expect(bandCheckbox(view, 'low').props.checked).toBe(true)
    expect(bandCheckbox(view, 'poor').props.checked).toBe(true)
    expect(bandCheckbox(view, 'trash').props.checked).toBe(false)
    expect(bandCheckbox(view, 'unknown').props.checked).toBe(false)
    // The lines sit where the default ladder puts them.
    expect(view.listOrder()).toEqual([
      'lossless',
      'high',
      'mid',
      'line:harder',
      'youtube',
      'low',
      'line:youtube',
      'poor',
      'trash',
      'unknown',
    ])
    bandCheckbox(view, 'trash').props.onChange({ target: { checked: true } })
    expect(view.state.ladder.bands.trash).toBe(true)
    view.unmount()
  })

  it('moving the YouTube line above the harder line also moves the harder line', async () => {
    const view = mount()
    const up = (line) =>
      findAll(
        view.one('data-line', line),
        (n) => n.props?.['data-move'] === 'up'
      )[0]
    up('youtube').props.onClick()
    await nextTick()
    expect(view.state.ladder.youtube_after).toBe('mid')
    expect(view.state.ladder.harder_after).toBe('mid')
    up('youtube').props.onClick()
    await nextTick()
    expect(view.state.ladder.youtube_after).toBe('high')
    expect(view.state.ladder.harder_after).toBe('high')
    // And the other way: the harder line pushes the YouTube line down.
    const ladder = moveLine(
      { ...clone(DEFAULT_SLSKD_LADDER), harder_after: 'low' },
      'harder',
      1
    )
    expect(ladder.harder_after).toBe('poor')
    expect(ladder.youtube_after).toBe('poor')
    // Neither line goes above the first band or below the last.
    expect(
      moveLine({ ...ladder, youtube_after: 'lossless' }, 'youtube', -1)
        .youtube_after
    ).toBe('lossless')
    view.unmount()
  })

  it('format reorder with up/down buttons updates ladder.formats', async () => {
    const view = mount()
    const move = (format, dir) =>
      findAll(
        view.one('data-format', format),
        (n) => n.props?.['data-move'] === dir
      )[0]
    move('ogg', 'up').props.onClick()
    await nextTick()
    expect(view.state.ladder.formats).toEqual(['mp3', 'ogg', 'm4a', 'opus'])
    move('mp3', 'down').props.onClick()
    await nextTick()
    expect(view.state.ladder.formats).toEqual(['ogg', 'mp3', 'm4a', 'opus'])
    expect(move('ogg', 'up').props.disabled).toBe(true)
    view.unmount()
  })

  it('shows avoided warning on a ticked format listed in avoid_formats', () => {
    const view = mount({ avoid: ['opus', 'flac'] })
    const warning = t('settings.slskdLadderAvoidedWarning')
    expect(textOf(view.one('data-format', 'opus'))).toContain(warning)
    // FLAC is avoided but not ticked: nothing to warn about.
    expect(textOf(view.one('data-format', 'flac'))).not.toContain(warning)
    expect(textOf(view.one('data-format', 'mp3'))).not.toContain(warning)
    // The note under the list is always there.
    expect(textOf(view.root)).toContain(t('settings.slskdLadderAvoidNote'))
    view.unmount()
  })

  it('YouTube marker sits between Mid and Low', () => {
    const view = mount()
    const order = view.listOrder().filter((id) => !id.startsWith('line:'))
    expect(order.indexOf('youtube')).toBe(order.indexOf('mid') + 1)
    expect(order.indexOf('low')).toBe(order.indexOf('youtube') + 1)
    const marker = textOf(view.one('data-youtube-marker'))
    expect(marker).toContain(t('settings.slskdYoutubeMarker'))
    expect(marker).toContain(t('settings.slskdYoutubeWhat'))
    expect(marker).toContain(t('settings.slskdYoutubeAfter'))
    expect(marker).toContain(t('settings.slskdYoutubeSo'))
    view.unmount()
  })

  it('per-format table hidden until "Edit per format" clicked; editing a cell writes format_overrides', async () => {
    const view = mount()
    expect(view.one('data-format-table')).toBeUndefined()
    view.one('data-action', 'per-format').props.onClick()
    await nextTick()
    expect(view.one('data-format-table')).toBeDefined()
    const cell = view.one('data-cell', 'opus:mid')
    // Blank cells show what the band list gives: MP3 240 / 1.6 = Opus 150.
    expect(cell.props.placeholder).toBe('150')
    cell.props.onChange({ target: { value: '128' } })
    await nextTick()
    expect(view.state.ladder.format_overrides).toEqual({ opus: { mid: 128 } })
    view.one('data-cell', 'opus:mid').props.onChange({ target: { value: '' } })
    await nextTick()
    expect(view.state.ladder.format_overrides).toEqual({})
    view.unmount()
  })

  it('presets set the upstream default ladder', async () => {
    const view = mount({
      ladder: {
        ...clone(DEFAULT_SLSKD_LADDER),
        formats: ['mp3'],
        search_harder: false,
      },
    })
    const preset = (id) => view.one('data-preset', id)
    expect(preset('custom').props['aria-pressed']).toBe(true)
    preset('lossy').props.onClick()
    await nextTick()
    // Everything the ladder list shows is the default again; the search
    // harder switch and the timers are separate settings and stay.
    expect(view.state.ladder).toEqual({
      ...clone(DEFAULT_SLSKD_LADDER),
      search_harder: false,
    })
    expect(preset('lossy').props['aria-pressed']).toBe(true)
    expect(preset('custom').props['aria-pressed']).toBe(false)
    preset('lossless').props.onClick()
    await nextTick()
    expect(view.state.ladder.bands.lossless).toBe(true)
    expect(view.state.ladder.formats[0]).toBe('flac')
    expect(preset('lossless').props['aria-pressed']).toBe(true)
    view.unmount()
  })
})

describe('DEFAULT_SLSKD_LADDER', () => {
  it('matches DEFAULT_LADDER in downtify/sources/quality_ladder.py', () => {
    expect(DEFAULT_SLSKD_LADDER).toEqual({
      bands: {
        lossless: false,
        high: true,
        mid: true,
        low: true,
        poor: true,
        trash: false,
        unknown: false,
      },
      harder_after: 'mid',
      youtube_after: 'low',
      formats: ['mp3', 'm4a', 'ogg', 'opus'],
      band_floors: { high: 300, mid: 240, low: 180, poor: 96, trash: 0 },
      format_overrides: {},
      order: 'quality',
      prefer_bitrate: false,
      search_harder: true,
      harder_timeout_seconds: 300,
      backup_timeout_seconds: 180,
    })
  })
})

describe('settings search', () => {
  it('finds the ladder in Downloads & files, not in the slskd source card', async () => {
    const { parseSettingsSources } = await import('../lib/settingsSearch')
    const raw = import.meta.glob(
      ['../views/SettingsView.vue', '../components/settings/**/*.vue'],
      { query: '?raw', import: 'default', eager: true }
    )
    const sources = Object.fromEntries(
      Object.entries(raw).map(([path, text]) => [
        path
          .split('/')
          .pop()
          .replace(/\.vue$/, ''),
        text,
      ])
    )
    const entries = parseSettingsSources(sources)
    const where = (key) =>
      entries.filter((e) => e.label.key === key).map((e) => e.section)
    expect(where('settings.slskdLadderGroup')).toEqual(['files'])
    expect(where('settings.slskdLadderBands')).toEqual(['files'])
    expect(where('settings.slskdLadderFormats')).toEqual(['files'])
    expect(where('settings.slskdLadderSearchHarder')).toEqual(['files'])
    expect(where('settings.slskdLadderTimers')).toEqual(['files'])
    expect(where('settings.slskdPreferBitrate')).toEqual(['files'])
    expect(where('settings.slskdProfile')).toEqual([])
    expect(where('settings.slskdStrictPriority')).toEqual([])
  })
})

describe('SlskdQualityLadder polish', () => {
  it('the bitrate switch is not part of a preset', async () => {
    const view = mount({
      ladder: { ...clone(DEFAULT_SLSKD_LADDER), prefer_bitrate: true },
    })
    expect(view.one('data-preset', 'lossy').props['aria-pressed']).toBe(true)
    view.one('data-preset', 'lossless').props.onClick()
    await nextTick()
    expect(view.state.ladder.prefer_bitrate).toBe(true)
    view.unmount()
  })

  it('format move buttons name the format', () => {
    const view = mount()
    const button = findAll(
      view.one('data-format', 'ogg'),
      (n) => n.props?.['data-move'] === 'up'
    )[0]
    expect(button.props['aria-label']).toBe(
      t('settings.slskdFormatUp', { format: 'OGG (Vorbis)' })
    )
    view.unmount()
  })

  it('a cleared or clamped floor shows the kept value again', async () => {
    const view = mount()
    const input = () =>
      findAll(
        view.one('data-band', 'mid'),
        (n) => n.tag === 'input' && n.props.type === 'number'
      )[0]
    const cleared = { target: { value: '' } }
    input().props.onChange(cleared)
    expect(cleared.target.value).toBe(240)
    const tooHigh = { target: { value: '99999' } }
    input().props.onChange(tooHigh)
    // Mid never asks for more than High (300).
    expect(tooHigh.target.value).toBe(300)
    await nextTick()
    expect(view.state.ladder.band_floors.mid).toBe(300)
    view.unmount()
  })

  it('warns when every ticked format is avoided', () => {
    const some = mount({ avoid: ['opus'] })
    expect(some.one('data-all-avoided')).toBeUndefined()
    some.unmount()
    const all = mount({ avoid: ['mp3', 'm4a', 'ogg', 'opus'] })
    expect(textOf(all.one('data-all-avoided'))).toContain(
      t('settings.slskdLadderAllAvoided')
    )
    all.unmount()
  })
})

describe('Maintenance slskd line', () => {
  it('links to the slskd quality group, without the old settings', async () => {
    const line = (
      await import('../components/maintenance/SlskdSettingsLine.vue?raw')
    ).default
    const view = (await import('../views/SettingsView.vue?raw')).default
    expect(line).not.toContain('slskdFormats')
    expect(line).not.toContain('slskdMinBitrate')
    expect(line).toContain("section: 'files'")
    expect(line).toContain("hash: '#slskd-quality'")
    expect(view).toContain('id="slskd-quality"')
  })
})
