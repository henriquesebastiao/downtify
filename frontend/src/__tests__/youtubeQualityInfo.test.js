import { describe, expect, it, vi } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

vi.mock('/src/model/api', () => ({ default: {} }))
vi.mock('/src/model/auth', async () => {
  const { ref } = await import('vue')
  return { useAuth: () => ({ loaded: ref(false), isAdmin: ref(false) }) }
})
vi.mock('/src/components/ui/AppIcon.vue', () => ({
  default: { render: () => null },
}))

import YoutubeQualityInfo from '../components/settings/YoutubeQualityInfo.vue'
import { useSettingsManager } from '../model/settings'
import en from '../i18n/locales/en.js'
import viewSource from '../views/SettingsView.vue?raw'

const render = () => renderToString(createSSRApp(YoutubeQualityInfo))
// The rendered HTML escapes apostrophes.
const plain = (html) => html.replaceAll('&#39;', "'")

describe('YoutubeQualityInfo', () => {
  it('shows the four parts', async () => {
    const html = plain(await render())
    for (const heading of [
      'What YouTube downloads',
      'After Downtify converts it to “MP3 320”',
      'So',
      'Keeping the original (Opus) instead',
    ]) {
      expect(html).toContain(`>${heading}</dt>`)
    }
  })

  it('keeps the Sonos sentence and the 2.5× size line', async () => {
    const html = plain(await render())
    expect(html).toContain("Sonos speakers can't play Opus files at all.")
    expect(html).toContain('2.5×')
    expect(html).toContain('4-minute song')
  })

  it('is folded away by default', async () => {
    expect(await render()).not.toContain('<details open')
  })
})

describe('keep YouTube original setting', () => {
  it('is off by default and has a label and hint', () => {
    expect(useSettingsManager().settings.value.keep_youtube_original).toBe(
      false
    )
    expect(en.settings.keepYoutubeOriginal).toBe(
      'Keep YouTube’s original audio'
    )
    expect(en.settings.keepYoutubeOriginalHint).toContain('Opus')
  })
})

describe('hints next to the format, bitrate and keep-original rows', () => {
  const view = viewSource.replace(/\r\n/g, '\n')

  it('Format and Bitrate hints change while the original is kept', () => {
    expect(view).toMatch(
      /s\.keep_youtube_original\s*\?\s*t\('settings\.formatKeepYoutubeHint'\)/
    )
    expect(view).toMatch(
      /s\.keep_youtube_original\s*\?\s*t\('settings\.bitrateKeepYoutubeHint'\)/
    )
    expect(en.settings.formatKeepYoutubeHint).toBe(
      'Used for other sources; YouTube songs keep their original audio.'
    )
    expect(en.settings.bitrateKeepYoutubeHint).toBe(
      'Not used for YouTube songs while their original audio is kept.'
    )
  })

  it('the toggle is dimmed with a note when the format is Original', () => {
    const row = view.slice(
      view.indexOf("t('settings.keepYoutubeOriginal')"),
      view.indexOf('<YoutubeQualityInfo')
    )
    expect(row).toContain("s.format === 'original'")
    expect(row).toContain('keepYoutubeOriginalCovered')
    expect(row).toContain('pointer-events-none opacity-40')
    expect(en.settings.keepYoutubeOriginalCovered).toBe(
      'Already covered: the Original format keeps every source’s own audio.'
    )
  })
})
