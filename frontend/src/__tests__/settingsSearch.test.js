import { describe, expect, it } from 'vitest'
import {
  normalize,
  parseSettingsSources,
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
    expect(keys).toContain('doctor.title')
    expect(keys).toContain('doctor.runCheckup')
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
