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

describe('named holds in the queue state', () => {
  it('has no holds when the server says nothing', () => {
    expect(queuePause.holds.value).toEqual([])
    expect(queuePause.companion.value).toBe(false)
  })

  it('knows when the Spotify companion holds the queue', () => {
    for (const fn of fixture.listeners) {
      fn({ type: 'queue_state', paused: true, holds: ['companion'] })
    }
    expect(queuePause.holds.value).toEqual(['companion'])
    expect(queuePause.companion.value).toBe(true)
  })

  it('tells the ordinary pause apart from a hold', () => {
    for (const fn of fixture.listeners) {
      fn({
        type: 'queue_state',
        paused: true,
        holds: ['companion'],
        user_paused: false,
      })
    }
    expect(queuePause.userPaused.value).toBe(false)
    for (const fn of fixture.listeners) {
      fn({
        type: 'queue_state',
        paused: true,
        holds: ['companion'],
        user_paused: true,
      })
    }
    expect(queuePause.userPaused.value).toBe(true)
  })

  it('takes an old server without user_paused as paused', () => {
    for (const fn of fixture.listeners) {
      fn({ type: 'queue_state', paused: true })
    }
    expect(queuePause.userPaused.value).toBe(true)
  })

  it('reads holds safely', () => {
    expect(model.holdsFrom({ holds: ['companion', 3, ''] })).toEqual([
      'companion',
    ])
    expect(model.holdsFrom({ holds: 'companion' })).toEqual([])
    expect(model.holdsFrom(null)).toEqual([])
  })
})
