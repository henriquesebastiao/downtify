import { describe, expect, it } from 'vitest'
import { retryPlan } from '/src/lib/stillMissing'

const queueSong = { song_id: 'q', name: 'Queue song' }

describe('retryPlan', () => {
  it('retries queue jobs and checks each watch once', () => {
    const plan = retryPlan([
      { song_id: 'a', song: null, watches: [{ id: 1 }, { id: 2 }] },
      { song_id: 'b', song: null, watches: [{ id: 1 }] },
      { song_id: 'q', song: queueSong, watches: [] },
    ])
    expect(plan.jobs).toEqual([queueSong])
    expect(plan.watchIds.sort()).toEqual([1, 2])
  })

  it('leaves a song already downloading again alone', () => {
    const plan = retryPlan([
      { song_id: 'q', song: queueSong, watches: [{ id: 3 }], retrying: true },
    ])
    expect(plan).toEqual({ jobs: [], watchIds: [] })
  })

  it('handles nothing', () => {
    expect(retryPlan(undefined)).toEqual({ jobs: [], watchIds: [] })
  })
})
