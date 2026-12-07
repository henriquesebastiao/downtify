import { describe, expect, it } from 'vitest'
import {
  QUEUE_ROW_GAP,
  queueRowEstimate,
  queueRowKey,
} from '../lib/queueList.js'

describe('queueRowEstimate', () => {
  it('sizes compact queued/done rows as the cover tile plus gap', () => {
    expect(queueRowEstimate('queued')).toBe(56 + QUEUE_ROW_GAP)
    expect(queueRowEstimate('done')).toBe(56 + QUEUE_ROW_GAP)
  })

  it('gives active and failed rows extra room for progress / forms', () => {
    expect(queueRowEstimate('active')).toBeGreaterThan(
      queueRowEstimate('queued')
    )
    expect(queueRowEstimate('failed')).toBeGreaterThan(
      queueRowEstimate('active')
    )
  })
})

describe('queueRowKey', () => {
  it('keys a row by its song, not its position', () => {
    const before = [{ key: 'a' }, { key: 'b' }]
    const after = [{ key: 'b' }, { key: 'a' }]
    expect(queueRowKey(before, 0)).toBe('a')
    expect(queueRowKey(after, 1)).toBe('a')
  })

  it('falls back to the index past the end of the list', () => {
    expect(queueRowKey([], 3)).toBe(3)
  })
})
