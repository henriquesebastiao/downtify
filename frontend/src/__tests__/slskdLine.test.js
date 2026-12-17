import { describe, expect, it } from 'vitest'
import en from '/src/i18n/locales/en.js'
import {
  ACCEPTED_KBPS,
  slskdRules,
} from '/src/components/maintenance/slskdLine'

// The slskd line above the YouTube upgrade and Low-bitrate sections shows
// the rules those jobs really pick copies by, not slskd's own minimum
// bitrate or format list.
describe('slskdRules', () => {
  it('uses the fixed floor, Formats to avoid and the length tolerances', () => {
    const rules = slskdRules({
      avoid_formats: ['ogg', 'opus'],
      slskd: {
        min_bitrate: 320,
        extensions: ['flac'],
        duration_tolerance_seconds: 5,
        duration_tolerance_percent: 20,
      },
    })
    expect(rules).toEqual({
      kbps: 256,
      avoid: ['OGG', 'OPUS'],
      seconds: 5,
      percent: 20,
    })
    expect(ACCEPTED_KBPS).toBe(256)
  })

  it('falls back to the server defaults and shows nothing without settings', () => {
    expect(slskdRules({})).toEqual({
      kbps: 256,
      avoid: [],
      seconds: 10,
      percent: 15,
    })
    expect(slskdRules(null)).toBeNull()
  })

  it('has its English text', () => {
    expect(en.maintenance.slskdNeeds).toContain('{kbps}')
    expect(en.maintenance.slskdAvoid).toContain('{formats}')
    expect(en.maintenance.slskdLength).toContain('{seconds}')
  })
})
