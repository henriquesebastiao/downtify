import { effectScope } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  getSoulseekFiles: vi.fn(),
  searchSoulseekFiles: vi.fn(),
  stopSoulseekSearch: vi.fn(() => Promise.resolve()),
}))
vi.mock('/src/model/api', () => ({ default: api }))

import { POLL_MS, useSoulseekSearch } from '../model/soulseekSearch.js'

const answer = (data) => ({ data: { available: true, ...data } })
const file = { id: 'x', name: 'Halo.mp3' }

describe('searching Soulseek for "Replace audio"', () => {
  let scope
  let search

  beforeEach(() => {
    vi.useFakeTimers()
    vi.clearAllMocks()
    api.getSoulseekFiles.mockResolvedValue(answer({ state: 'none' }))
    scope = effectScope()
    search = scope.run(() => useSoulseekSearch())
  })
  afterEach(() => {
    scope.stop()
    vi.useRealTimers()
  })

  it('is offered only when slskd is on', async () => {
    api.getSoulseekFiles.mockResolvedValueOnce({ data: { available: false } })
    await search.open('a.mp3')
    expect(search.available.value).toBe(false)
    await search.open('b.mp3')
    expect(search.available.value).toBe(true)
    // Library-only mode, or a server that doesn't answer.
    api.getSoulseekFiles.mockRejectedValueOnce(new Error('403'))
    await search.open('c.mp3')
    expect(search.available.value).toBe(false)
  })

  it('reads a running search until it is done', async () => {
    await search.open('a.mp3')
    api.searchSoulseekFiles.mockResolvedValue(answer({ state: 'searching' }))
    await search.search('halo')
    expect(search.searching.value).toBe(true)
    api.getSoulseekFiles.mockRejectedValueOnce(new Error('missed'))
    await vi.advanceTimersByTimeAsync(POLL_MS)
    expect(search.searching.value).toBe(true)
    api.getSoulseekFiles.mockResolvedValue(
      answer({ state: 'done', files: [file] })
    )
    await vi.advanceTimersByTimeAsync(POLL_MS)
    expect(search.found.value.files).toEqual([file])
    const reads = api.getSoulseekFiles.mock.calls.length
    await vi.advanceTimersByTimeAsync(POLL_MS * 3)
    expect(api.getSoulseekFiles).toHaveBeenCalledTimes(reads)
  })

  it('ends a search when the dialog closes, and ignores its answer', async () => {
    await search.open('a.mp3')
    let reply
    api.searchSoulseekFiles.mockReturnValue(
      new Promise((resolve) => {
        reply = resolve
      })
    )
    const asked = search.search('halo')
    search.close()
    expect(api.stopSoulseekSearch).toHaveBeenCalledWith('a.mp3')
    reply(answer({ state: 'done', files: [file] }))
    await asked
    expect(search.found.value.files).toEqual([])
  })

  it('keeps what the server said when a search is refused', async () => {
    await search.open('a.mp3')
    api.searchSoulseekFiles.mockRejectedValue({
      response: { data: { detail: 'slskd is off' } },
    })
    await search.search('halo')
    expect(search.found.value.state).toBe('error')
    expect(search.found.value.detail).toBe('slskd is off')
  })
})
