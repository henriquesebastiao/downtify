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
