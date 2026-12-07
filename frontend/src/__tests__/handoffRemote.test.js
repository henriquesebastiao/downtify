import { describe, expect, it } from 'vitest'

import {
  PAUSED_HEARTBEAT_MAX_MS,
  applyPlaybackState,
  canContinue,
  loadCommand,
  loadPlan,
  otherDevices,
  otherSessions,
  pausedHeartbeatDue,
} from '../lib/handoff'

const queue = { items: [{ file: 'a.mp3' }, { file: 'b.mp3' }], index: 1 }
const phone = {
  id: 'dev:app',
  player: 'app',
  client: 'Pixel',
  paused: false,
  track: { file: 'b.mp3' },
  queue,
}

describe('applyPlaybackState', () => {
  it('updates a known player and keeps its queue', () => {
    const next = applyPlaybackState([phone], {
      session: { id: 'dev:app', player: 'app', paused: true, queue: null },
    })
    expect(next).toHaveLength(1)
    expect(next[0].paused).toBe(true)
    expect(next[0].queue).toBe(queue)
    expect(next[0].client).toBe('Pixel')
  })

  it('adds a player it did not know', () => {
    const next = applyPlaybackState([phone], {
      session: { id: 'dev:tv', player: 'tv', client: 'TV' },
    })
    expect(next.map((s) => s.id)).toEqual(['dev:app', 'dev:tv'])
  })

  it('removes a stopped player', () => {
    expect(
      applyPlaybackState([phone], { id: 'dev:app', stopped: true })
    ).toEqual([])
    const list = [phone]
    expect(applyPlaybackState(list, { id: 'zzz', stopped: true })).toBe(list)
  })

  it('leaves this tab out', () => {
    const list = [phone]
    expect(
      applyPlaybackState(
        list,
        { session: { id: ':me', player: 'me' } },
        { self: 'me' }
      )
    ).toBe(list)
    expect(
      applyPlaybackState(list, { session: { id: ':x', current: true } })
    ).toBe(list)
  })
})

describe('devices and what can be continued', () => {
  const appOnly = { id: 'dev:x', track: { track_id: 't' }, queue: null }
  const mine = { ...phone, id: ':me', current: true }

  it('lists every other device, loadable or not', () => {
    expect(otherDevices([mine, phone, appOnly]).map((s) => s.id)).toEqual([
      'dev:app',
      'dev:x',
    ])
    expect(otherDevices(null)).toEqual([])
  })

  it('only offers Continue here when there is something to load', () => {
    expect(canContinue(phone)).toBe(true)
    expect(canContinue(appOnly)).toBe(false)
    expect(otherSessions([mine, phone, appOnly]).map((s) => s.id)).toEqual([
      'dev:app',
    ])
  })

  it('leaves out the paused device whose song plays here', () => {
    const paused = { ...phone, paused: true }
    expect(canContinue(paused, { playing: 'b.mp3' })).toBe(false)
    expect(canContinue(phone, { playing: 'b.mp3' })).toBe(true)
  })
})

describe('load order', () => {
  it('carries the queue and the position', () => {
    const order = loadCommand([{ file: 'a.mp3', title: 'A' }], 0, 12.5)
    expect(order.position).toBe(12.5)
    expect(order.queue.items[0].file).toBe('a.mp3')
    expect(order.queue.index).toBe(0)
  })

  it('is null without a library song', () => {
    expect(loadCommand([{ stream: true }], 0, 3)).toBeNull()
    expect(loadCommand([], -1, 3)).toBeNull()
  })

  it('plays the playable songs at the right index', () => {
    const plan = loadPlan({
      position: 7,
      queue: {
        items: [{ track_id: 'x' }, { file: 'a' }, { file: 'b' }],
        index: 2,
      },
    })
    expect(plan).toEqual({
      rows: [{ file: 'a' }, { file: 'b' }],
      index: 1,
      at: 7,
    })
    expect(
      loadPlan({ queue: { items: [{ track_id: 'x' }], index: 0 } })
    ).toBeNull()
    expect(loadPlan(null)).toBeNull()
  })
})

describe('pausedHeartbeatDue', () => {
  const base = { paused: true, pausedAt: 1000, lastSent: 1000, every: 30000 }
  it('is due every 30 s while paused', () => {
    expect(pausedHeartbeatDue({ ...base, now: 20000 })).toBe(false)
    expect(pausedHeartbeatDue({ ...base, now: 31000 })).toBe(true)
  })
  it('stops 30 minutes after the pause', () => {
    expect(
      pausedHeartbeatDue({
        ...base,
        lastSent: 1000 + PAUSED_HEARTBEAT_MAX_MS,
        now: 1000 + PAUSED_HEARTBEAT_MAX_MS + 40000,
      })
    ).toBe(false)
  })
  it('is never due while playing', () => {
    expect(pausedHeartbeatDue({ ...base, paused: false, now: 99999 })).toBe(
      false
    )
  })
})
