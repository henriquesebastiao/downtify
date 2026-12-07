import { describe, expect, it, vi } from 'vitest'
import {
  correction,
  delaySeconds,
  estimateClock,
  expectedPosition,
  handoverPlan,
  leaderSilent,
  localNow,
  ntpSample,
  offsetAt,
  outputLatencyFrom,
  pickLeader,
  pongSample,
  pushSample,
  roleIn,
  sameTrack,
  smoothError,
  successor,
} from '../lib/sync'

describe('ntpSample', () => {
  it('computes the delay and the offset of four stamps', () => {
    // The server is 5000 ms ahead; 10 ms each way, 3 ms spent answering.
    const sample = ntpSample({ t0: 1000, t1: 6010, t2: 6013, t3: 1023 })
    expect(sample).toEqual({ delay: 20, offset: 5000, at: 1023 })
  })

  it('rejects a missing stamp or an impossible order', () => {
    expect(ntpSample({ t0: 1, t1: 2, t3: 4 })).toBeNull()
    expect(ntpSample({ t0: 5, t1: 1, t2: 2, t3: 3 })).toBeNull()
    expect(ntpSample({ t0: 1, t1: 5, t2: 4, t3: 6 })).toBeNull()
    expect(ntpSample()).toBeNull()
  })
})

describe('pongSample', () => {
  it('reads t1 and t2 of a four-stamp pong', () => {
    const sample = pongSample({ t0: 0, t1: 105, t2: 106, server: 105 }, 12)
    expect(sample).toEqual({ delay: 11, offset: 99.5, at: 12 })
  })

  it('reads an old pong with `server` alone as one stamp', () => {
    const sample = pongSample({ t0: 0, server: 105 }, 10)
    expect(sample).toEqual({ delay: 10, offset: 100, at: 10 })
  })
})

describe('estimateClock', () => {
  const sample = (at, delay, offset) => ({ at, delay, offset })

  it('is null without a sample', () => {
    expect(estimateClock([])).toBeNull()
    expect(estimateClock(null)).toBeNull()
  })

  it('rejects the samples slower than 3 times the best', () => {
    const clock = estimateClock([
      sample(1000, 4, 100),
      sample(2000, 5, 101),
      sample(3000, 60, 400),
      sample(4000, 4, 99),
    ])
    expect(clock.count).toBe(3)
    expect(clock.offset).toBe(100)
    expect(clock.delay).toBe(4)
  })

  it('takes the median offset of the quickest quarter', () => {
    const list = [
      sample(1000, 2, 10),
      sample(1100, 2.1, 12),
      sample(1200, 2.2, 14),
      sample(1300, 5, 30),
      sample(1400, 5, 31),
      sample(1500, 5, 32),
      sample(1600, 5, 33),
      sample(1700, 5, 34),
    ]
    // The quarter is the 2 quickest: offsets 10 and 12, median 11.
    expect(estimateClock(list).offset).toBe(11)
  })

  it('keeps a floor under the best delay so a loopback is no bar', () => {
    const clock = estimateClock([sample(1000, 0.1, 5), sample(2000, 5, 6)])
    expect(clock.count).toBe(2)
  })

  it('estimates the drift of the offset over time', () => {
    // 50 ppm: the offset grows 0.05 ms every second, over 40 s.
    const list = []
    for (let i = 0; i < 20; i++) {
      list.push(sample(i * 2000, 3, 100 + i * 2000 * 50e-6))
    }
    const clock = estimateClock(list)
    expect(clock.driftPpm).toBeCloseTo(50, 3)
    // The offset holds at the last sample and is extrapolated after it.
    const last = 19 * 2000
    expect(clock.at).toBe(last)
    expect(clock.offset).toBeCloseTo(100 + last * 50e-6, 6)
    expect(offsetAt(clock, last + 1000)).toBeCloseTo(
      100 + (last + 1000) * 50e-6,
      6
    )
  })

  it('has no drift on too few samples or too short a span', () => {
    const few = [sample(0, 3, 100), sample(20000, 3, 110)]
    expect(estimateClock(few).driftPpm).toBe(0)
    const short = Array.from({ length: 10 }, (_, i) =>
      sample(i * 100, 3, 100 + i)
    )
    expect(estimateClock(short).driftPpm).toBe(0)
  })

  it('clamps an absurd drift', () => {
    const list = Array.from({ length: 10 }, (_, i) =>
      sample(i * 2000, 3, i * 2000)
    )
    expect(estimateClock(list).driftPpm).toBe(500)
  })
})

describe('offsetAt', () => {
  it('is 0 without a clock, and flat without drift', () => {
    expect(offsetAt(null, 5)).toBe(0)
    expect(offsetAt({ offset: 7, at: 100, drift: 0 }, 5000)).toBe(7)
  })
  it('stops extrapolating after 30 s', () => {
    const clock = { offset: 0, at: 0, drift: 1e-4 }
    expect(offsetAt(clock, 30000)).toBeCloseTo(3)
    expect(offsetAt(clock, 120000)).toBeCloseTo(3)
  })
})

describe('pushSample', () => {
  it('slides over the last 30', () => {
    let list = []
    for (let i = 0; i < 40; i++) list = pushSample(list, { at: i })
    expect(list).toHaveLength(30)
    expect(list[0].at).toBe(10)
    expect(pushSample(list, null)).toBe(list)
  })
})

describe('localNow', () => {
  it('is the time origin plus the monotonic clock', () => {
    const before = performance.timeOrigin + performance.now()
    const now = localNow()
    expect(now).toBeGreaterThanOrEqual(before)
    expect(now - before).toBeLessThan(1000)
  })

  it('falls back on Date.now() without performance', () => {
    const real = globalThis.performance
    vi.stubGlobal('performance', undefined)
    try {
      expect(Math.abs(localNow() - Date.now())).toBeLessThan(50)
    } finally {
      vi.stubGlobal('performance', real)
    }
  })
})

describe('outputLatencyFrom', () => {
  it('is how far the speaker lags the context head', () => {
    // The sound leaving at perf 1000 is the context's second 5.00; the
    // context now (perf 1010) is at 5.06: 50 ms behind after 10 ms elapsed.
    const stamp = { contextTime: 5, performanceTime: 1000 }
    expect(outputLatencyFrom(stamp, 5.06, 1010)).toBeCloseTo(0.05)
  })

  it('is null before the context outputs, or on nonsense', () => {
    const zero = { contextTime: 0, performanceTime: 0 }
    expect(outputLatencyFrom(zero, 1, 1000)).toBeNull()
    expect(outputLatencyFrom({}, 1, 1000)).toBeNull()
    expect(outputLatencyFrom(null, 1, 1000)).toBeNull()
    expect(
      outputLatencyFrom({ contextTime: 1, performanceTime: 5 }, 9, 5)
    ).toBeNull()
    expect(
      outputLatencyFrom({ contextTime: 9, performanceTime: 5 }, 1, 5)
    ).toBeNull()
  })
})

describe('smoothError', () => {
  it('takes the median of the last four errors', () => {
    let history = []
    for (const err of [0.02, 0.5, 0.02, 0.03, 0.04]) {
      history = smoothError(history, err).history
    }
    expect(history).toEqual([0.5, 0.02, 0.03, 0.04])
    expect(smoothError(history, 0.04).value).toBeCloseTo(0.035)
  })

  it('does not follow a lone spike', () => {
    const quiet = [0.001, 0.002, 0.001]
    expect(smoothError(quiet, 0.2).value).toBeLessThan(0.01)
  })

  it('tightens the dead zone to 10 ms only when the measures are steady', () => {
    const steady = smoothError([0.01, 0.012, 0.011], 0.012)
    expect(steady.deadZone).toBe(0.01)
    expect(smoothError([0.01, 0.012], 0.011).deadZone).toBe(0.015)
    expect(smoothError([0.01, 0.05, 0.011], 0.012).deadZone).toBe(0.015)
  })

  it('ignores a measure that is not a number', () => {
    expect(smoothError([0.01], NaN).history).toEqual([0.01])
    expect(smoothError([], NaN).value).toBeNaN()
  })
})

describe('expectedPosition', () => {
  const state = { position: 10, at: 1000, latency: 0.05 }
  it('adds the time elapsed, the latency gap and the user delay', () => {
    expect(expectedPosition(state, 3000, 0.15, 0.02)).toBeCloseTo(
      10 + 2 + 0.1 + 0.02
    )
  })
  it('does not subtract the leader latency when `at` is its output instant', () => {
    const out = { ...state, out: true }
    expect(expectedPosition(out, 3000, 0.15, 0)).toBeCloseTo(10 + 2 + 0.15)
  })
  it('is the leader position right when it was taken', () => {
    expect(expectedPosition({ position: 4, at: 50 }, 50)).toBe(4)
  })
})

describe('correction', () => {
  it('jumps past the lead on a large error', () => {
    expect(correction(0.4, 30)).toEqual({ seek: 30.15, rate: 1 })
    expect(correction(-1, 30).seek).toBeCloseTo(30.15)
  })
  it('bends the speed on a small error, never more than 5 %', () => {
    expect(correction(0.05).rate).toBeCloseTo(0.975)
    expect(correction(-0.1).rate).toBeCloseTo(1.05)
    expect(correction(0.2).rate).toBeCloseTo(0.95)
    expect(correction(0.05).seek).toBeUndefined()
  })
  it('takes a tighter dead zone when told', () => {
    expect(correction(0.012, 0, 0.01).rate).toBeLessThan(1)
    expect(correction(0.012)).toEqual({ rate: 1 })
  })
  it('plays at 1 within the dead zone', () => {
    expect(correction(0.01)).toEqual({ rate: 1 })
    expect(correction(-0.015)).toEqual({ rate: 1 })
    expect(correction(NaN)).toEqual({ rate: 1 })
  })
})

describe('sameTrack', () => {
  it('compares files, else track ids', () => {
    expect(sameTrack({ file: 'a.mp3' }, { file: 'a.mp3', title: 'x' })).toBe(
      true
    )
    expect(sameTrack({ file: 'a.mp3' }, { file: 'b.mp3' })).toBe(false)
    expect(sameTrack({ track_id: 't' }, { track_id: 't' })).toBe(true)
    expect(sameTrack({ file: 'a' }, { track_id: 'a' })).toBe(false)
    expect(sameTrack(null, null)).toBe(false)
  })
})

describe('delaySeconds', () => {
  it('converts ms and keeps within 500', () => {
    expect(delaySeconds(120)).toBe(0.12)
    expect(delaySeconds(900)).toBe(0.5)
    expect(delaySeconds('x')).toBe(0)
  })
})

describe('pickLeader', () => {
  const me = { id: 'd:me', player: 'me', paused: false, track: {} }
  const phone = { id: 'd:ph', player: 'ph', paused: false, track: {} }
  const idle = { id: 'd:id', player: 'id', paused: true, track: {} }
  it('prefers this tab when it plays', () => {
    expect(pickLeader([phone, me], 'me')).toBe(me)
  })
  it('then another that plays', () => {
    expect(pickLeader([idle, phone, { ...me, paused: true }], 'me')).toBe(phone)
  })
  it('then this tab, then the first', () => {
    expect(pickLeader([idle, { ...me, paused: true }], 'me').id).toBe('d:me')
    expect(pickLeader([idle], 'me')).toBe(idle)
    expect(pickLeader([], 'me')).toBeNull()
  })
})

describe('roles', () => {
  const group = {
    id: 'g',
    leader: { id: 'd:a', player: 'a' },
    members: [
      { id: 'd:a', player: 'a' },
      { id: 'd:b', player: 'b' },
      { id: 'd:c', player: 'c' },
    ],
  }
  it('tells leader, follower and outsider', () => {
    expect(roleIn(group, 'a')).toBe('leader')
    expect(roleIn(group, 'c')).toBe('follower')
    expect(roleIn(group, 'z')).toBe('')
    expect(roleIn(null, 'a')).toBe('')
  })
  it('names the first member after the leader as successor', () => {
    expect(successor(group).id).toBe('d:b')
    expect(successor({ leader: { id: 'd:a' }, members: [{ id: 'd:a' }] })).toBe(
      null
    )
  })
})

describe('leaderSilent', () => {
  const state = { playing: true }
  it('is silent after 4 s without news from a playing leader', () => {
    expect(leaderSilent({ state, lastAt: 1000, now: 5001 })).toBe(true)
    expect(leaderSilent({ state, lastAt: 1000, now: 4900 })).toBe(false)
  })
  it('is never silent when it was paused or unheard', () => {
    expect(
      leaderSilent({ state: { playing: false }, lastAt: 0, now: 99999 })
    ).toBe(false)
    expect(leaderSilent({ state: null, lastAt: 0, now: 99999 })).toBe(false)
    expect(leaderSilent({ state, lastAt: NaN, now: 99999 })).toBe(false)
  })
})

describe('handoverPlan', () => {
  const queue = {
    items: [{ file: 'a.mp3' }, { track_id: 'x' }, { file: 'b.mp3' }],
    index: 0,
  }
  it('finds the song of the last state and extrapolates its position', () => {
    const plan = handoverPlan(
      {
        queue,
        state: {
          track: { file: 'b.mp3' },
          position: 10,
          at: 1000,
          playing: true,
          latency: 0,
        },
      },
      3000
    )
    expect(plan.rows.map((r) => r.file)).toEqual(['a.mp3', 'b.mp3'])
    expect(plan.index).toBe(1)
    expect(plan.at).toBeCloseTo(12)
    expect(plan.playing).toBe(true)
  })
  it('falls back to the queue index and keeps a paused position', () => {
    const plan = handoverPlan(
      { queue, state: { position: 7, playing: false } },
      9999
    )
    expect(plan).toMatchObject({ index: 0, at: 7, playing: false })
  })
  it('has nothing to load without a queue', () => {
    expect(handoverPlan({ queue: null, state: null }, 0)).toBeNull()
  })
})
