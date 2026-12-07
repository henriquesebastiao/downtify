// Synchronized playback: the maths a follower uses to stay with the leader.
// Pure, so they're unit-testable; the group, the clock and the player live
// in model/sync.js. Positions are in seconds, clocks in milliseconds.

/** Past this error (seconds) a follower jumps instead of bending its speed. */
export const SEEK_THRESHOLD = 0.25
/** Under this error (seconds) a follower is in sync: speed 1. */
export const DEAD_ZONE = 0.015
/** How far past the target a jump lands, to cover the time it takes. */
export const SEEK_LEAD = 0.15
/** Largest speed change used to catch up, either way. */
export const MAX_RATE_SHIFT = 0.05
/** The most the user can shift this device, in ms either way. */
export const MAX_DELAY_MS = 500

const clamp = (value, low, high) => Math.min(high, Math.max(low, value))

/** Under this error (seconds) the measures are stable: a tighter zone. */
export const STABLE_DEAD_ZONE = 0.01
/** The last measures must spread less than this (seconds) to be stable. */
export const STABLE_SPREAD = 0.008
/** How many of the last position errors are smoothed together. */
export const ERROR_WINDOW = 4
/** Clock samples kept (a sliding window). */
export const CLOCK_WINDOW = 30
/** A sample slower than this many times the best round trip is dropped. */
export const OUTLIER_FACTOR = 3
/** Floor (ms) for the best round trip, so a loopback's 0.1 ms isn't a bar. */
export const MIN_DELAY_FLOOR_MS = 2
/** The drift is only estimated over this much time (ms) and this many samples. */
export const DRIFT_MIN_SPAN_MS = 10000
export const DRIFT_MIN_SAMPLES = 8
/** A clock never drifts more than this (parts per million). */
export const MAX_DRIFT_PPM = 500
/** The drift is extrapolated no further than this past the last sample (ms). */
export const MAX_EXTRAPOLATION_MS = 30000

/**
 * The local clock in ms since the epoch, from the monotonic and fine
 * `performance.timeOrigin + performance.now()` (the system clock `Date.now()`
 * when the browser has none): it never jumps backwards.
 */
export function localNow() {
  const perf = globalThis.performance
  if (
    perf &&
    typeof perf.now === 'function' &&
    Number.isFinite(perf.timeOrigin)
  ) {
    return perf.timeOrigin + perf.now()
  }
  return Date.now()
}

function median(values) {
  const sorted = values.slice().sort((a, b) => a - b)
  const middle = sorted.length >> 1
  return sorted.length % 2
    ? sorted[middle]
    : (sorted[middle - 1] + sorted[middle]) / 2
}

/**
 * One NTP exchange: `t0` we sent, `t1` the server received, `t2` the server
 * answered, `t3` we received (ms). `{delay, offset, at}`: the round trip
 * without the server's own time, the server clock minus ours, and when (`t3`).
 * `null` when a stamp is missing or the order is impossible.
 */
export function ntpSample({ t0, t1, t2, t3 } = {}) {
  if (![t0, t1, t2, t3].every(Number.isFinite) || t3 < t0 || t2 < t1) {
    return null
  }
  return {
    delay: Math.max(0, t3 - t0 - (t2 - t1)),
    offset: (t1 - t0 + (t2 - t3)) / 2,
    at: t3,
  }
}

/**
 * The sample of a `clock_pong` received at `t3`. A server that answers with
 * `server` only (one stamp) is read as if it had received and answered at once.
 */
export function pongSample(data, t3) {
  const t1 = Number.isFinite(data?.t1) ? data.t1 : data?.server
  const t2 = Number.isFinite(data?.t2) ? data.t2 : t1
  return ntpSample({ t0: data?.t0, t1, t2, t3 })
}

/** The window with `sample` added, the oldest ones dropped. */
export function pushSample(samples, sample, max = CLOCK_WINDOW) {
  return sample ? [...(samples || []), sample].slice(-max) : samples || []
}

/** Slope of `y` over `x` by least squares; `0` without a spread. */
function slope(points) {
  const n = points.length
  const mx = points.reduce((sum, p) => sum + p.x, 0) / n
  const my = points.reduce((sum, p) => sum + p.y, 0) / n
  let num = 0
  let den = 0
  for (const p of points) {
    num += (p.x - mx) * (p.y - my)
    den += (p.x - mx) ** 2
  }
  return den ? num / den : 0
}

/**
 * The clock from a window of samples `{delay, offset, at}`: samples slower
 * than 3 times the best round trip are rejected; the drift is the slope of
 * the offset over time on the rest (when they cover enough time); the
 * offset is the median over the quarter with the smallest delay, each
 * brought to the last sample's time by the drift. `null` without a sample.
 * `{offset, at, drift, driftPpm, delay, count}`: `offset` holds at `at`.
 */
export function estimateClock(samples) {
  const valid = (samples || []).filter(
    (s) =>
      s &&
      Number.isFinite(s.delay) &&
      Number.isFinite(s.offset) &&
      Number.isFinite(s.at)
  )
  if (!valid.length) return null
  const best = Math.min(...valid.map((s) => s.delay))
  const limit = OUTLIER_FACTOR * Math.max(best, MIN_DELAY_FLOOR_MS)
  const kept = valid.filter((s) => s.delay <= limit)
  const last = Math.max(...kept.map((s) => s.at))
  let drift = 0
  const span = last - Math.min(...kept.map((s) => s.at))
  if (kept.length >= DRIFT_MIN_SAMPLES && span >= DRIFT_MIN_SPAN_MS) {
    drift = slope(kept.map((s) => ({ x: s.at, y: s.offset })))
    drift = clamp(drift, -MAX_DRIFT_PPM / 1e6, MAX_DRIFT_PPM / 1e6)
  }
  const quarter = kept
    .slice()
    .sort((a, b) => a.delay - b.delay)
    .slice(0, Math.max(1, Math.ceil(kept.length / 4)))
  return {
    offset: median(quarter.map((s) => s.offset + drift * (last - s.at))),
    at: last,
    drift,
    driftPpm: drift * 1e6,
    delay: best,
    count: kept.length,
  }
}

/** The server clock minus ours at local time `local`, drift extrapolated. */
export function offsetAt(estimate, local) {
  if (!estimate) return 0
  const since = clamp(local - estimate.at, 0, MAX_EXTRAPOLATION_MS)
  return estimate.offset + estimate.drift * since
}

/**
 * The output latency (seconds) from an AudioContext's `getOutputTimestamp()`
 * (`{contextTime, performanceTime}`: the context time of the sound leaving
 * the speaker at that `performance.now()` instant), the context's own
 * `currentTime` and `performance.now()` now: how far the speaker lags what
 * the context renders. `null` when the context hasn't started to output
 * (zeros) or the answer isn't sensible.
 */
export function outputLatencyFrom(stamp, contextNow, perfNow) {
  const { contextTime, performanceTime } = stamp || {}
  if (
    ![contextTime, performanceTime, contextNow, perfNow].every(Number.isFinite)
  )
    return null
  if (contextTime <= 0 && performanceTime <= 0) return null
  const latency = contextNow - contextTime - (perfNow - performanceTime) / 1000
  if (latency < -0.005 || latency > 1) return null
  return Math.max(0, latency)
}

/**
 * Smooths the position error: the last measures `history` plus `err`, their
 * median as `value` (a noisy `currentTime` isn't chased), and the dead zone
 * to use: tighter (10 ms) while the last measures are steady.
 */
export function smoothError(history, err, size = ERROR_WINDOW) {
  const list = Number.isFinite(err)
    ? [...(history || []), err].slice(-size)
    : history || []
  if (!list.length) return { history: [], value: NaN, deadZone: DEAD_ZONE }
  const steady =
    list.length >= size &&
    Math.max(...list) - Math.min(...list) <= STABLE_SPREAD
  return {
    history: list,
    value: median(list),
    deadZone: steady ? STABLE_DEAD_ZONE : DEAD_ZONE,
  }
}

/** The user's "Sync delay" in seconds, from a value in ms kept to ±500. */
export function delaySeconds(ms) {
  const value = Number(ms)
  if (!Number.isFinite(value)) return 0
  return clamp(Math.round(value), -MAX_DELAY_MS, MAX_DELAY_MS) / 1000
}

/**
 * Where this device's audio should be right now. `state` is the leader's
 * last `sync_state` (`position` at server time `at`, its output
 * `latency`), `now` the server time now, `latSelf` this device's output
 * latency and `offsetUser` its manual delay, all in seconds but the clocks.
 * With `out: true` the state's `at` is already the instant the sound leaves
 * the leader's speaker, so its `latency` is not subtracted again.
 */
export function expectedPosition(state, now, latSelf = 0, offsetUser = 0) {
  const position = Number(state?.position) || 0
  const at = Number(state?.at)
  const latency = state?.out === true ? 0 : Number(state?.latency) || 0
  const elapsed = Number.isFinite(at) ? (now - at) / 1000 : 0
  return position + elapsed + ((Number(latSelf) || 0) - latency) + offsetUser
}

/**
 * What a follower does about `err` (its position minus the expected one;
 * positive = ahead): `{seek, rate}`. `seek` (seconds, `expected` plus a
 * small lead) only comes with a large error; otherwise the speed bends by
 * at most 5 %, and a device within the dead zone (15 ms; `deadZone` says
 * otherwise, 10 ms when the measures are steady) plays at 1.
 */
export function correction(err, expected = 0, deadZone = DEAD_ZONE) {
  const gap = Number(err)
  if (!Number.isFinite(gap)) return { rate: 1 }
  const size = Math.abs(gap)
  if (size > SEEK_THRESHOLD) {
    return { seek: Math.max(0, expected + SEEK_LEAD), rate: 1 }
  }
  if (size > deadZone) {
    return { rate: 1 - clamp(gap / 2, -MAX_RATE_SHIFT, MAX_RATE_SHIFT) }
  }
  return { rate: 1 }
}

/** What identifies a song across devices: its file, else its track id. */
function songKey(track) {
  if (track?.file) return `file:${track.file}`
  if (track?.track_id) return `id:${track.track_id}`
  return ''
}

/** Whether two songs (library rows, or `sync_state` tracks) are the same. */
export function sameTrack(a, b) {
  const key = songKey(a)
  return Boolean(key) && key === songKey(b)
}

/**
 * The leader among the devices picked for a group: the one that plays,
 * this tab first, else this tab, else the first picked. `devices` are
 * `{id, player, paused}`; `self` is this tab's player id. `null` when empty.
 */
export function pickLeader(devices, self = '') {
  const list = (devices || []).filter((d) => d?.id)
  const playing = (d) => !d.paused && Boolean(d.track)
  return (
    list.find((d) => d.player === self && playing(d)) ||
    list.find(playing) ||
    list.find((d) => d.player === self) ||
    list[0] ||
    null
  )
}

/** Whether `group` has the device with player id `player` as a member. */
export function inGroup(group, player) {
  return Boolean(
    group && (group.members || []).some((m) => m.player === player)
  )
}

/** The group's role for the tab `player`: 'leader', 'follower' or ''. */
export function roleIn(group, player) {
  if (!inGroup(group, player)) return ''
  return group.leader?.player === player ? 'leader' : 'follower'
}

/** How often a tab repeats its presence (ms). */
export const PRESENCE_MS = 30000

/**
 * Whether the tab `player` sounds: out of a group it always does; a
 * member sounds unless the group says `output: false` (a missing flag, from
 * an older server, means it sounds).
 */
export function soundsHere(group, player) {
  const member = (group?.members || []).find((m) => m.player === player)
  return !member || member.output !== false
}

/**
 * The present devices that are neither this tab nor already listed as a
 * session: connected, playing nothing.
 */
export function idleDevices(present, sessions, self) {
  const known = new Set((sessions || []).map((s) => s.id))
  return (present || []).filter((d) => d.player !== self && !known.has(d.id))
}

/**
 * What a device is, from the name it goes by (and, for this one, its user
 * agent): `'phone'`, `'computer'`, or `''` when nothing says (an app named
 * by its owner, a host name that tells nothing).
 */
export function deviceKind(name) {
  const text = String(name || '')
  if (
    /android|iphone|ipad|\bios\b|phone|mobile|pixel|galaxy|tablet/i.test(text)
  )
    return 'phone'
  if (
    /windows|macos|mac os|linux|\bpc\b|desktop|laptop|firefox|chrome|safari|edge|opera|computer/i.test(
      text
    )
  )
    return 'computer'
  return ''
}

/** A leader that sent nothing for this long, while playing, is gone (ms). */
export const LEADER_SILENCE_MS = 4000

/**
 * The member that takes over when the leader goes: the first one after it
 * (members are ordered, the leader first). `null` when nobody is left.
 */
export function successor(group) {
  const leader = group?.leader?.id
  return (group?.members || []).find((m) => m?.id && m.id !== leader) || null
}

/**
 * Whether the leader fell silent: its last `sync_state` said it played and
 * nothing came since `silence` ms. `lastAt` is when it arrived (local ms).
 */
export function leaderSilent({
  state,
  lastAt,
  now,
  silence = LEADER_SILENCE_MS,
}) {
  if (!state?.playing || !Number.isFinite(lastAt)) return false
  return now - lastAt > silence
}

/**
 * What a new leader loads from a `handover`: the known queue as rows, the
 * index of the song the old leader played (found by file, else by the
 * queue's own index) and the position it has reached by `now`. `null`
 * without a queue to load.
 */
export function handoverPlan(handover, now, { latSelf = 0 } = {}) {
  const state = handover?.state || null
  let items = (handover?.queue?.items || []).filter((i) => i?.file)
  // No queue known (the old leader never sent one): the song it played.
  if (!items.length && state?.track?.file) items = [state.track]
  if (!items.length) return null
  let index = state?.track
    ? items.findIndex((i) => sameTrack(i, state.track))
    : -1
  if (index < 0) {
    const reported = handover?.queue?.items?.[handover.queue.index]
    index = Math.max(0, items.indexOf(reported))
  }
  const at = state
    ? Math.max(
        0,
        state.playing
          ? expectedPosition(state, now, latSelf, 0)
          : Number(state.position) || 0
      )
    : 0
  return {
    rows: items,
    index,
    at,
    playing: state ? state.playing !== false : true,
  }
}
