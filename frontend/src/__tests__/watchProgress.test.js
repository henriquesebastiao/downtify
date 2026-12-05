import { describe, expect, it } from 'vitest'
import {
  percentDone,
  progressById,
  progressState,
  ringArcs,
} from '../lib/watchProgress'
import { sortWatches } from '../lib/watches'
import { MONITOR_COLUMNS, monitorLayout } from '../lib/monitorColumns'

const part = (done, toGo, failed) => ({
  done,
  to_go: toGo,
  failed,
  total: done + toGo + failed,
})

describe('watch progress rings', () => {
  it('rounds the percent down, so 100% means nothing is left', () => {
    expect(percentDone(part(999, 1, 0))).toBe(99)
    expect(percentDone(part(5, 0, 0))).toBe(100)
    expect(percentDone(part(0, 0, 0))).toBeNull()
    expect(percentDone(null)).toBeNull()
  })

  it('draws green, then yellow, then red, end to end', () => {
    const arcs = ringArcs(part(50, 30, 20), 100)
    expect(arcs.map((a) => [a.key, a.tone, a.length, a.offset])).toEqual([
      ['done', 'text-accent', 50, -0],
      ['to_go', 'text-warn', 30, -50],
      ['failed', 'text-danger', 20, -80],
    ])
  })

  it('leaves out empty parts and draws nothing with nothing counted', () => {
    expect(ringArcs(part(4, 0, 0), 10).map((a) => a.key)).toEqual(['done'])
    expect(ringArcs(part(0, 0, 0), 10)).toEqual([])
  })

  it('tells where a watch stands', () => {
    expect(progressState(part(0, 0, 0))).toBe('empty')
    expect(progressState(part(3, 0, 0))).toBe('complete')
    expect(progressState(part(3, 0, 2))).toBe('failing')
    expect(progressState(part(3, 1, 2))).toBe('going')
  })

  it('maps rows by watch id', () => {
    const map = progressById({ watches: [{ id: 7, ...part(1, 1, 0) }] })
    expect(map.get(7).total).toBe(2)
    expect(progressById(null).size).toBe(0)
  })

  it('sorts watches by progress and by failed songs', () => {
    const items = [{ id: 1 }, { id: 2 }, { id: 3 }]
    const facts = new Map([
      [1, { progress: part(1, 9, 0) }],
      [2, { progress: part(9, 0, 5) }],
      [3, { progress: null }],
    ])
    const ids = (key) =>
      sortWatches(items, key, 'desc', facts).map((item) => item.id)
    expect(ids('progress')).toEqual([2, 1, 3])
    expect(ids('failed')).toEqual([2, 1, 3])
  })

  it('has a Progress column that can be hidden', () => {
    expect(MONITOR_COLUMNS.map((col) => col.key)).toContain('progress')
    expect(monitorLayout({ hidden: ['progress'] }).hidden).toEqual(['progress'])
  })
})
