import { beforeEach, describe, expect, it, vi } from 'vitest'

import en from '../i18n/locales/en.js'

const api = vi.hoisted(() => ({ soundsLikeStatus: vi.fn() }))
vi.mock('/src/model/api', () => ({ default: api }))

const failure = (code) => ({ response: { data: { detail: { code } } } })

describe('sounds like this', () => {
  beforeEach(() => {
    vi.resetModules()
    api.soundsLikeStatus.mockReset()
  })

  it('is offered once AudioMuse-AI is connected, asking only once', async () => {
    api.soundsLikeStatus.mockResolvedValue({ data: { ready: true } })
    const { useSoundsLike } = await import('../model/soundsLike.js')
    const mix = useSoundsLike()
    expect(mix.ready.value).toBe(false)
    useSoundsLike()
    await mix.refresh()
    expect(mix.ready.value).toBe(true)
    expect(api.soundsLikeStatus).toHaveBeenCalledTimes(1)
  })

  it('is offered as soon as the settings are saved', async () => {
    api.soundsLikeStatus.mockResolvedValueOnce({ data: { ready: false } })
    api.soundsLikeStatus.mockResolvedValueOnce({ data: { ready: true } })
    const { useSoundsLike, recheckSoundsLike } =
      await import('../model/soundsLike.js')
    const mix = useSoundsLike()
    await mix.refresh()
    expect(mix.ready.value).toBe(false)
    await recheckSoundsLike()
    expect(mix.ready.value).toBe(true)
  })

  it('is not offered when the server cannot say', async () => {
    api.soundsLikeStatus.mockRejectedValue(new Error('offline'))
    const { useSoundsLike } = await import('../model/soundsLike.js')
    const mix = useSoundsLike()
    await mix.refresh()
    expect(mix.ready.value).toBe(false)
  })

  it('has words for every reason a mix can fail', async () => {
    const { mixErrorKey } = await import('../model/soundsLike.js')
    for (const code of Object.keys(en.soundsLike.error)) {
      expect(mixErrorKey(failure(code))).toBe(`soundsLike.error.${code}`)
    }
    expect(mixErrorKey(failure('something_new'))).toBe(
      'soundsLike.error.failed'
    )
    expect(mixErrorKey(new Error('offline'))).toBe('soundsLike.error.failed')
  })
})
