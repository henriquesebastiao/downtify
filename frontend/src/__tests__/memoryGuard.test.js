import { describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  state: { paused: false, focus: false, state: 'running', active: 1 },
  listeners: [],
}))
vi.mock('/src/model/api', () => {
  const known = {
    getQueueState: async () => ({ data: api.state }),
    onMessage: (fn) => api.listeners.push(fn),
  }
  // Anything else the models touch at import time is a no-op.
  return {
    default: new Proxy(known, {
      get: (target, key) => (key in target ? target[key] : () => {}),
    }),
  }
})

import { memoryUsageRows } from '/src/model/maintenance'
import { refreshQueueState, useQueuePause } from '/src/model/queuePause'

describe('memory by task', () => {
  it('names each kind of work and says how far above idle it goes', () => {
    const rows = memoryUsageRows([
      { key: 'idle', average: 400, peak: 450, highest: 500, runs: 3 },
      { key: 'downloads_full', average: 900, peak: 1200, highest: 1500 },
      {
        key: 'job:doctor_scan',
        title: 'Doctor',
        average: 800,
        peak: null,
        highest: 1000,
      },
    ])
    expect(rows.map((row) => [row.key, row.job, row.label, row.extra])).toEqual(
      [
        ['idle', false, null, null],
        ['downloads_full', false, null, 800],
        ['job:doctor_scan', true, 'Doctor', 600],
      ]
    )
  })

  it('has no extra without an idle figure, and copes with nothing', () => {
    expect(memoryUsageRows([{ key: 'downloads', peak: 900 }])[0].extra).toBe(
      null
    )
    expect(memoryUsageRows(undefined)).toEqual([])
  })
})

describe('queue memory state', () => {
  it('follows the server and ignores unknown values', async () => {
    const pause = useQueuePause()
    api.state = { ...api.state, memory: 'hold' }
    await refreshQueueState()
    expect(pause.memory.value).toBe('hold')
    expect(pause.paused.value).toBe(false)
    for (const fn of api.listeners)
      fn({ type: 'queue_state', memory: 'careful' })
    expect(pause.memory.value).toBe('careful')
    for (const fn of api.listeners) fn({ type: 'queue_state', memory: 'odd' })
    expect(pause.memory.value).toBe('normal')
  })
})
