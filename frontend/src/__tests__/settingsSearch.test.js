import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  followSettingTarget,
  jumpState,
  normalize,
  parseSettingsSources,
  scrollToAnchor,
  searchSettings,
} from '../lib/settingsSearch'

// The real Settings page, so a change that hides settings from the search
// box shows up here.
const real = import.meta.glob(
  ['../views/SettingsView.vue', '../components/settings/**/*.vue'],
  { eager: true, query: '?raw', import: 'default' }
)
const realSources = Object.fromEntries(
  Object.entries(real).map(([path, text]) => [
    path
      .split('/')
      .pop()
      .replace(/\.vue$/, ''),
    text,
  ])
)

const VIEW = `<template>
  <PageHeader />
  <template v-if="section === 'general'">
    <SettingGroup :title="t('a.group')" :description="t('a.groupHint')">
      <SettingRow :label="t('a.row')" :description="t('a.rowHint')">
        <UiSwitch :aria-label="t('a.row')" @click="() => x > 1" />
      </SettingRow>
      <!-- <SettingRow :label="t('a.commented')" /> -->
    </SettingGroup>
    <Child />
  </template>
  <template v-else-if="section === 'doctor'">
    <SettingGroup label="x" title="Navidrome">
      <UiButton @click="run">{{ t('d.run') }}</UiButton>
      <UiButton>{{ t('common.close') }}</UiButton>
      <UiButton>{{ t('d.count', { n }) }}</UiButton>
    </SettingGroup>
  </template>
  <!-- Save bar -->
  <SettingRow :label="t('save.bar')" />
</template>
<script setup>
const x = '<SettingRow :label="t(\\'not.template\\')" />'
</script>`

const CHILD = `<template>
  <SettingGroup :title="t('c.group')">
    <SettingRow :label="t('c.row')" />
  </SettingGroup>
  <DuplicateGroupCard />
</template>`

const CARD = `<template>
  <UiButton>{{ t('card.merge') }}</UiButton>
</template>`

const entries = parseSettingsSources({
  SettingsView: VIEW,
  Child: CHILD,
  DuplicateGroupCard: CARD,
})

describe('parseSettingsSources', () => {
  it('reads groups, rows and buttons with their section and group', () => {
    const brief = entries.map((e) => [
      e.section,
      e.kind,
      e.label.key || e.label.text,
      e.group?.key || e.group?.text || null,
    ])
    expect(brief).toEqual([
      ['general', 'group', 'a.group', null],
      ['general', 'row', 'a.row', 'a.group'],
      ['general', 'group', 'c.group', null],
      ['general', 'row', 'c.row', 'c.group'],
      ['doctor', 'group', 'Navidrome', null],
      ['doctor', 'button', 'd.run', 'Navidrome'],
    ])
    expect(entries[1].description).toEqual({ key: 'a.rowHint' })
  })

  it('finds the settings on the real page', () => {
    const found = parseSettingsSources(realSources)
    const keys = found.map((e) => e.label.key)
    expect(found.length).toBeGreaterThan(150)
    expect(keys).toContain('settings.theme')
    // The Doctor lives on the Maintenance page now: Settings keeps only a
    // row that says where it went, found by its name.
    const doctor = found.filter((e) => e.label.key === 'doctor.title')
    expect(doctor.map((e) => e.section)).toEqual(['library'])
    expect(keys).toContain('settings.doctorMoved')
    expect(keys).not.toContain('doctor.runCheckup')
    expect(new Set(found.map((e) => e.section)).size).toBeGreaterThan(10)
  })

  it('finds Export diagnostics in About by its name, logs or bug report', async () => {
    const en = (await import('../i18n/locales/en.js')).default
    const t = (key) => key.split('.').reduce((o, k) => o?.[k], en) ?? key
    const found = parseSettingsSources(realSources)
    const sections = [{ id: 'about', label: 'About' }]
    for (const query of ['diagnostics', 'logs', 'bug report']) {
      const hits = searchSettings(found, query, t, sections)
      expect(hits.map((h) => h.label.key)).toContain('settings.diagnostics')
    }
    const entry = found.find((e) => e.label.key === 'settings.diagnostics')
    expect(entry.section).toBe('about')
  })
})

describe('searchSettings', () => {
  const words = {
    'a.group': 'Appearance',
    'a.groupHint': 'Just for you',
    'a.row': 'Thème',
    'a.rowHint': 'Light or dark',
    'c.group': 'Covers',
    'c.row': 'Cover size',
    'd.run': 'Run a check-up',
  }
  const t = (key) => words[key] ?? key
  const sections = [
    { id: 'general', label: 'General' },
    { id: 'doctor', label: 'Doctor' },
  ]

  it('needs every word, ignores accents and ranks names first', () => {
    const results = searchSettings(entries, 'theme', t, sections)
    expect(results.map((r) => r.text)).toEqual(['Thème'])
    expect(results[0].where).toBe('General › Appearance')

    const cover = searchSettings(entries, 'cover', t, sections)
    expect(cover.map((r) => r.text)).toEqual(['Covers', 'Cover size'])

    expect(searchSettings(entries, 'cover dark', t, sections)).toEqual([])
    expect(searchSettings(entries, '  ', t, sections)).toEqual([])
  })

  it('matches explanations and sections, and only open sections', () => {
    expect(
      searchSettings(entries, 'dark', t, sections).map((r) => r.text)
    ).toEqual(['Thème'])
    const doctor = searchSettings(entries, 'doctor', t, sections)
    expect(doctor[0]).toMatchObject({ kind: 'section', text: 'Doctor' })
    expect(doctor.map((r) => r.text)).toContain('Run a check-up')

    const generalOnly = searchSettings(entries, 'check', t, [sections[0]])
    expect(generalOnly).toEqual([])
  })
})

describe('normalize', () => {
  it('normalizes text', () => {
    expect(normalize('  Thème\n Clair ')).toBe('theme clair')
  })
})

describe('scrollToAnchor', () => {
  afterEach(() => vi.useRealTimers())

  function row() {
    const classes = new Set()
    return {
      scrollIntoView: vi.fn(),
      classList: {
        add: (c) => classes.add(c),
        remove: (c) => classes.delete(c),
      },
      classes,
    }
  }

  it('scrolls to the row once it shows up and lights it up', async () => {
    vi.useFakeTimers()
    const target = row()
    let shown = null
    const done = scrollToAnchor(
      'artist-photos',
      () => true,
      (id) => (id === 'artist-photos' ? shown : null)
    )
    await vi.advanceTimersByTimeAsync(400)
    expect(target.scrollIntoView).not.toHaveBeenCalled()
    shown = target
    await vi.advanceTimersByTimeAsync(100)
    expect(await done).toBe(true)
    expect(target.scrollIntoView).toHaveBeenCalledTimes(1)
    expect(target.classes.has('setting-found')).toBe(true)
  })

  it('stops when Settings is left: no scroll on the next page', async () => {
    vi.useFakeTimers()
    // Settings -> /maintenance#doctor: the next page has a #doctor too.
    const doctor = row()
    let onSettings = true
    const done = scrollToAnchor(
      'doctor',
      () => onSettings,
      () => (onSettings ? null : doctor)
    )
    await vi.advanceTimersByTimeAsync(200)
    onSettings = false
    await vi.advanceTimersByTimeAsync(5000)
    expect(await done).toBe(false)
    expect(doctor.scrollIntoView).not.toHaveBeenCalled()
    expect(doctor.classes.has('setting-found')).toBe(false)
  })
})

describe('a search pick in another section', () => {
  afterEach(() => vi.useRealTimers())

  function row() {
    const classes = new Set()
    return {
      isConnected: true,
      scrollIntoView: vi.fn(),
      classList: {
        add: (c) => classes.add(c),
        remove: (c) => classes.delete(c),
      },
      classes,
    }
  }

  it('goes on after the old page unmounts, then lights up the row', async () => {
    vi.useFakeTimers()
    // From General, "Automatically get artist photos": the jump starts on
    // the General page, which unmounts when Downloads & files mounts.
    const general = jumpState()
    const current = general.start()
    general.leave()
    expect(current()).toBe(true)
    let artistPhotos = null
    const done = followSettingTarget(() => artistPhotos, current)
    await vi.advanceTimersByTimeAsync(300)
    // The new section is there now.
    artistPhotos = row()
    await vi.advanceTimersByTimeAsync(2000)
    await done
    expect(artistPhotos.scrollIntoView).toHaveBeenCalledTimes(1)
    expect(artistPhotos.classes.has('setting-found')).toBe(true)
  })

  it('a newer pick takes over from an older one', async () => {
    const jumps = jumpState()
    const first = jumps.start()
    const second = jumps.start()
    expect(first()).toBe(false)
    expect(second()).toBe(true)
  })

  it('follows a row that is replaced by a fresh copy', async () => {
    vi.useFakeTimers()
    const old = row()
    let shown = old
    const done = followSettingTarget(
      () => shown,
      () => true
    )
    await vi.advanceTimersByTimeAsync(100)
    expect(old.scrollIntoView).toHaveBeenCalledTimes(1)
    old.isConnected = false
    const fresh = row()
    shown = fresh
    await vi.advanceTimersByTimeAsync(100)
    expect(fresh.scrollIntoView).toHaveBeenCalledTimes(1)
    expect(fresh.classes.has('setting-found')).toBe(true)
    await vi.advanceTimersByTimeAsync(3000)
    await done
  })
})
