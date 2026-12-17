import { beforeEach, describe, expect, it, vi } from 'vitest'

const fixture = vi.hoisted(() => ({
  listeners: [],
  api: {
    getQueueState: vi.fn(),
    pauseQueue: vi.fn(),
    resumeQueue: vi.fn(),
    onMessage: vi.fn(),
  },
}))

vi.mock('/src/model/api', () => ({ default: fixture.api }))

let model
let queuePause

beforeEach(async () => {
  vi.resetModules()
  vi.clearAllMocks()
  fixture.listeners = []
  fixture.api.onMessage.mockImplementation((fn) => fixture.listeners.push(fn))
  fixture.api.getQueueState.mockResolvedValue({
    data: { paused: false, state: 'running', active: 0 },
  })
  model = await import('../model/queuePause')
  queuePause = model.useQueuePause()
  await model.refreshQueueState()
})

describe('YouTube hold in the queue state', () => {
  it('is not held when the server says nothing', () => {
    expect(queuePause.youtubeHold.value).toEqual({
      held: false,
      checking: false,
      parked: 0,
    })
  })

  it('reads held and the parked count from a queue_state frame', () => {
    fixture.listeners[0]({
      type: 'queue_state',
      paused: false,
      youtube_hold: { held: true, parked: 3 },
    })
    expect(queuePause.youtubeHold.value).toEqual({
      held: true,
      checking: false,
      parked: 3,
    })
    // Not a pause: other downloads still run.
    expect(queuePause.paused.value).toBe(false)
  })

  it('knows a hold that only waits for the first cookie check', () => {
    expect(
      model.youtubeHoldFrom({ youtube_hold: { held: true, checking: true } })
        .checking
    ).toBe(true)
  })

  it('cleans odd values', () => {
    expect(
      model.youtubeHoldFrom({ youtube_hold: { held: 1, parked: -2 } })
    ).toEqual({ held: true, checking: false, parked: 0 })
    expect(model.youtubeHoldFrom(null)).toEqual({
      held: false,
      checking: false,
      parked: 0,
    })
  })
})
