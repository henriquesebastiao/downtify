import { describe, expect, it } from 'vitest'
import { MAX_START_SECONDS, audibleStart } from '../lib/songStart'

const RATE = 1000
/** A song out of `[seconds, level]` parts. */
function song(...parts) {
  return Float32Array.from(
    parts.flatMap(([seconds, level]) =>
      Array.from({ length: seconds * RATE }, (_, i) => (i % 2 ? level : -level))
    )
  )
}

describe('where a song becomes audible', () => {
  it('leaves a song that starts at once alone', () => {
    expect(audibleStart(song([60, 0.3]), RATE)).toBe(0)
  })

  it('skips a blank, keeping a hair before the first sound', () => {
    expect(audibleStart(song([4, 0], [60, 0.3]), RATE)).toBeCloseTo(3.9)
  })

  it('skips an intro too faint to hear, not a quiet one', () => {
    expect(audibleStart(song([5, 0.002], [60, 0.3]), RATE)).toBeCloseTo(4.9)
    expect(audibleStart(song([5, 0.03], [60, 0.3]), RATE)).toBe(0)
  })

  it('judges a quiet song by its own level', () => {
    expect(audibleStart(song([60, 0.004]), RATE)).toBe(0)
  })

  it('is not fooled by a click in the silence', () => {
    const samples = song([2, 0], [0.1, 0.5], [2, 0], [60, 0.3])
    expect(audibleStart(samples, RATE)).toBeCloseTo(4)
  })

  it('gives up on a silent file or an endless blank', () => {
    expect(audibleStart(song([60, 0]), RATE)).toBe(0)
    expect(audibleStart(new Float32Array(0), RATE)).toBe(0)
    const late = song([MAX_START_SECONDS + 5, 0], [200, 0.3])
    expect(audibleStart(late, RATE)).toBe(0)
  })
})
