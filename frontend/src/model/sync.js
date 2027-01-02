// Synchronized playback: several players of the account play the same song
// at the same time. One is the leader (it gives the tempo through
// `sync_state` frames); the others are followers and line their audio up on
// it every 250 ms. The group comes from `GET /api/playback/sync` and
// `playback_sync` frames; the clock from `clock_ping` / `clock_pong`.
// When the leader goes, the next member takes over (`handover`), and when
// it falls silent the successor asks for the lead; meanwhile the followers
// carry on by themselves. The device the user touches leads: a follower
// sends play, pause, seek, next and previous to the leader, and starting
// another song or queue on it makes it the leader (`take`).
import { computed, ref, watch } from 'vue'

import API from '/src/model/api'
import { t } from '/src/i18n'
import {
  LEADER_SILENCE_MS,
  PRESENCE_MS,
  idleDevices,
  soundsHere,
  correction,
  delaySeconds,
  estimateClock,
  expectedPosition,
  handoverPlan,
  leaderSilent,
  localNow,
  offsetAt,
  pickLeader,
  pongSample,
  pushSample,
  roleIn,
  sameTrack,
  smoothError,
  successor,
  MAX_DELAY_MS,
  SEEK_THRESHOLD,
} from '/src/lib/sync'
import { onFirstGesture } from '/src/lib/audioUnlock'
import { saveDeviceName, storedDeviceName } from '/src/lib/deviceName'
import { loadCommand } from '/src/lib/handoff'
import { normalizeTrack } from '/src/lib/library'
import { useAccount } from '/src/model/account'
import { useHandoff } from '/src/model/handoff'
import {
  playerOutputLatency,
  playerOutputStamp,
  resumeEqualizer,
  unlockEqualizer,
  useEqualizer,
} from '/src/model/equalizer'
import { usePlayer } from '/src/model/player'
import { useUi } from '/src/model/ui'

const DELAY_KEY = 'downtify-sync-delay'
const AUTO_KEY = 'downtify-sync-auto'
const BROWSER_KEY = 'downtify-browser-id'
const ALIGN_MS = 250
const EMIT_MS = 1000
// One ping every 2 s while a member, after a burst of 8 on joining.
const CLOCK_MS = 2000
const PINGS = 8
const PING_GAP_MS = 100
// A jump needs time to settle: no second one right behind it.
const SEEK_SETTLE_MS = 1000

function storage() {
  try {
    return typeof localStorage !== 'undefined' ? localStorage : null
  } catch {
    return null
  }
}

function storedDelay() {
  const value = Number(storage()?.getItem(DELAY_KEY))
  return Number.isFinite(value)
    ? Math.max(-MAX_DELAY_MS, Math.min(MAX_DELAY_MS, Math.round(value)))
    : 0
}

function storedAuto() {
  return storage()?.getItem(AUTO_KEY) !== 'false'
}

/** An id the tabs of this browser share (one browser is one device). */
function browserId() {
  const store = storage()
  let id = store?.getItem(BROWSER_KEY) || ''
  if (!id) {
    id = Math.random().toString(36).slice(2, 12)
    try {
      store?.setItem(BROWSER_KEY, id)
    } catch {
      // Not kept: this tab alone stands for the browser.
    }
  }
  return id
}

/** "Sync automatically": this device joins the account's devices by itself. */
const autoSync = ref(storedAuto())
/** The name the user gave this device ("Name of this device"), or `''`. */
const chosenName = ref(storedDeviceName())
/** The devices connected now (`presence` frames): `[{id, player, auto_sync}]`. */
const present = ref([])
/** The account's group (`{id, leader, members}`) or `null`. */
const group = ref(null)
/** This tab's own player session (`{id, player, paused, track}`), if known. */
const selfSession = ref(null)
/** "Sync delay" of this device, in ms. */
const userDelayMs = ref(storedDelay())

const role = computed(() => roleIn(group.value, API.clientId))
/** Whether this device's audio sounds (a silent member follows muted). */
const sounds = computed(() => soundsHere(group.value, API.clientId))
/** Connected devices other than this tab. */
const others = computed(() =>
  present.value.filter((d) => d.player !== API.clientId)
)
/** Output latency of this device in seconds (re-measured every 30 s). */
const measuredLatency = ref(0)
/** Whether the leader is playing (a follower should then be too). */
const leaderPlaying = ref(false)
/** This tab took the lead over by a handover (it may need a gesture). */
const tookLead = ref(false)
const graphState = useEqualizer().graphState
/** How long a volume change waits before it is announced (ms). */
const VOLUME_PRESENCE_MS = 150
/** How long a click's expected state stands before the real one returns. */
const PENDING_MS = 3000
/** What the user just asked of the group (`{playing}`), until it shows. */
const pending = ref(null)
let pendingTimer = null

/**
 * Whether the group plays, as every device shows it: what the user just
 * asked for until the leader's state says so (or `PENDING_MS` passed), else
 * the leader's own state (what it plays here, what its frames say there).
 */
const groupPlaying = computed(() => {
  if (!group.value) return false
  if (pending.value) return pending.value.playing
  // Not a member (it doesn't sync): what the leader reports of itself.
  if (!role.value) {
    const session = useHandoff().sessions.value.find(
      (s) => s.id === group.value.leader?.id
    )
    return Boolean(session && !session.paused)
  }
  if (role.value === 'leader') return Boolean(usePlayer().isPlaying?.value)
  return leaderPlaying.value
})

/**
 * True when this device should be playing the group's music but the browser
 * wouldn't let it: a refused play() or a suspended AudioContext, both
 * lifted by a click.
 */
const needsGesture = computed(() => {
  if (!group.value) return false
  if (role.value === 'leader' && !tookLead.value) return false
  if (!role.value || !sounds.value) return false
  const player = usePlayer()
  const blocked = Boolean(player.playBlocked?.value)
  const wants =
    role.value === 'leader'
      ? player.isPlaying.value || blocked
      : leaderPlaying.value
  return wants && (blocked || graphState.value === 'suspended')
})

function clearPending() {
  clearTimeout(pendingTimer)
  pendingTimer = null
  if (!pending.value) return
  pending.value = null
  if (wasSilent) remoteTick()
}

/** Show `playing` at once; the leader's state takes over when it agrees. */
function expectPlaying(playing) {
  clearTimeout(pendingTimer)
  pending.value = { playing: Boolean(playing) }
  pendingTimer = setTimeout(clearPending, PENDING_MS)
  if (wasSilent) remoteTick()
}

let started = false
let presenceTimer = null
// This device was a silent member and now sounds: the prompt says so.
let listenPrompt = false
// The clock: a sliding window of NTP samples and the estimate drawn from it.
let clock = null
let samples = []
let pingTimers = []
let clockTimer = null
let emitTimer = null
let alignTimer = null
let stopWatch = null
let audioCleanup = null
let lastState = null
let lastStateAt = 0
let lastLoadKey = ''
let lastSeekAt = 0
let lastLeadAt = 0
let warnedKey = ''
let scratch = null
let joinToast = null
let lastErr = null
let lastRawErr = null
let errHistory = []
let lastRate = 1
let wasSilent = false
// The audio must load the leader's song whatever it holds now.
let forceLoad = false
// Above 0 while this tab's own calls into the player run: the player hands
// every gesture to the follower delegate, which must let these through.
let internal = 0
// A follower started something of its own and is asking for the lead.
let launching = false
// When a handover last loaded the queue here (a claim must not undo it).
let handoverLoadedAt = 0
// Counts group updates, so a slow answer never overwrites a newer frame.
let changes = 0

/** The server clock now (ms): ours plus the estimated offset and drift. */
const serverNow = () => {
  const local = localNow()
  return local + offsetAt(clock, local)
}

const clampLatency = (value) =>
  Math.min(1, Math.max(0, Number.isFinite(value) ? value : 0))

/**
 * Measure this device's output latency: on the player's own AudioContext
 * while it runs, else on a scratch one made or woken during a gesture (a
 * context made out of one stays suspended and reports 0). Without either,
 * the last measure stands.
 */
function measureLatency(gesture = false) {
  const own = playerOutputLatency()
  if (own !== null) {
    measuredLatency.value = clampLatency(own)
    return
  }
  const sticky = globalThis.navigator?.userActivation?.hasBeenActive === true
  try {
    if (!scratch && (gesture || sticky)) {
      const Context =
        typeof window !== 'undefined' &&
        (window.AudioContext || window.webkitAudioContext)
      if (Context) scratch = new Context()
    }
    if (!scratch) return
    if (scratch.state !== 'running') {
      if (gesture || sticky) scratch.resume?.()?.catch?.(() => {})
      if (scratch.state !== 'running') return
    }
    measuredLatency.value = clampLatency(
      (Number(scratch.outputLatency) || 0) + (Number(scratch.baseLatency) || 0)
    )
  } catch {
    // Keep the last measure.
  }
}

/**
 * This device's output latency in seconds: read off the AudioContext's
 * output timestamp while that runs, else the last measure.
 */
const outputLatency = () => playerOutputStamp() ?? measuredLatency.value

// ── Presence ─────────────────────────────────────────────────────────
/** Tell the server this tab is connected (and whether it joins by itself). */
function sendPresence() {
  const volume = usePlayer().volume?.value
  API.send({
    type: 'presence',
    auto_sync: autoSync.value,
    browser: browserId(),
    name: chosenName.value,
    // This device's own level: the other devices' panels show it.
    ...(Number.isFinite(volume) ? { volume } : {}),
  })
}

/** Name this device (`''`: back to the one the server finds). */
function setDeviceName(value) {
  chosenName.value = saveDeviceName(value)
  sendPresence()
  return chosenName.value
}

/** The switch: a device that stops syncing leaves the group. */
function keepAuto(on) {
  autoSync.value = Boolean(on)
  try {
    storage()?.setItem(AUTO_KEY, String(autoSync.value))
  } catch {
    // Not kept: it still applies until the page closes.
  }
  sendPresence()
}

async function setAutoSync(on) {
  keepAuto(on)
  if (!autoSync.value && selfMember()) await leave()
}

// ── Clock ────────────────────────────────────────────────────────────
function ping() {
  API.send({ type: 'clock_ping', t0: localNow() })
}

/** The steady ping while a member: the window slides, the latency is read. */
function tick() {
  measureLatency()
  ping()
}

/** A burst of pings that starts the window over (joining, reconnecting). */
function calibrate() {
  measureLatency()
  samples = []
  clock = null
  pingTimers.forEach(clearTimeout)
  pingTimers = []
  ping()
  for (let i = 1; i < PINGS; i++) {
    pingTimers.push(setTimeout(ping, i * PING_GAP_MS))
  }
}

function onPong(data) {
  const sample = pongSample(data, localNow())
  if (!sample) return
  samples = pushSample(samples, sample)
  clock = estimateClock(samples)
}

// ── Leader ───────────────────────────────────────────────────────────
function emitState() {
  const current = group.value
  if (!current || role.value !== 'leader') return
  const player = usePlayer()
  const track = player.currentTrack.value
  if (!track || !(track.file || track.track_id)) return
  // With the AudioContext running, the instant sent is when this position
  // leaves the speaker (`out: true`), not when it was decoded.
  const stamp = playerOutputStamp()
  const latency = stamp ?? outputLatency()
  API.send({
    type: 'sync_state',
    group: current.id,
    track: {
      file: track.file || undefined,
      track_id: track.track_id || undefined,
      title: track.title || '',
      artist: (track.artists || []).join(', ') || track.artist || '',
      album: track.album || '',
      duration: Number(track.duration) || player.duration?.value || 0,
    },
    index: player.currentIndex.value,
    position: player.getAudio().currentTime,
    at: serverNow() + (stamp === null ? 0 : stamp * 1000),
    playing: Boolean(player.isPlaying.value),
    latency,
    ...(stamp === null ? {} : { out: true }),
  })
}

function startLeading() {
  const player = usePlayer()
  emitState()
  emitTimer = setInterval(() => {
    if (player.isPlaying.value) emitState()
  }, EMIT_MS)
  stopWatch = watch(
    () => [player.isPlaying.value, player.currentTrack.value?.file],
    () => emitState()
  )
  const onSeeked = () => emitState()
  audioCleanup = watch(
    () => player.currentIndex?.value,
    (_, __, onCleanup) => {
      const audio = player.getAudio()
      audio.addEventListener?.('seeked', onSeeked)
      onCleanup(() => audio.removeEventListener?.('seeked', onSeeked))
    },
    { immediate: true }
  )
}

// ── Follower ─────────────────────────────────────────────────────────
function toastOnce(key, text) {
  if (warnedKey === key) return
  warnedKey = key
  useUi().toast(text, { kind: 'error' })
}

function selfMember() {
  return (group.value?.members || []).find((m) => m.player === API.clientId)
}

/** The successor asks to lead once the leader has been silent too long. */
function watchLeader() {
  const current = group.value
  const next = successor(current)
  if (!next || next.player !== API.clientId) return
  const now = localNow()
  if (!leaderSilent({ state: lastState, lastAt: lastStateAt, now })) return
  if (now - lastLeadAt < LEADER_SILENCE_MS) return
  lastLeadAt = now
  API.leadPlaybackSync(next.id).catch(() => {
    // 409: the leader is back. The next frame says who leads.
  })
}

function align() {
  internal += 1
  try {
    alignOnce()
  } finally {
    internal -= 1
  }
}

function alignOnce() {
  if (role.value !== 'follower' || !lastState?.track || launching) return
  watchLeader()
  if (wasSilent) {
    remoteTick()
    return
  }
  const player = usePlayer()
  const audio = player.getAudio()
  const state = lastState
  leaderPlaying.value = Boolean(state.playing)
  const key = state.track.file || state.track.track_id || ''
  const now = serverNow()

  if (forceLoad || !sameTrack(player.currentTrack.value, state.track)) {
    if (key === lastLoadKey) return
    if (!state.track.file) {
      lastLoadKey = key
      toastOnce(key, t('sync.noSong'))
      return
    }
    lastLoadKey = key
    forceLoad = false
    const at = state.playing
      ? expectedPosition(state, now, outputLatency(), userDelaySeconds())
      : state.position
    player.resumeQueue([normalizeTrack(state.track)], { index: 0, at })
    lastSeekAt = localNow()
    errHistory = []
    if (!state.playing) player.pause()
    return
  }
  lastLoadKey = key

  if (!state.playing) {
    errHistory = []
    if (!audio.paused) player.pause()
    player.setRateOverride(1)
    if (Math.abs(audio.currentTime - state.position) > 0.05) {
      audio.currentTime = state.position
    }
    return
  }

  const expected = expectedPosition(
    state,
    now,
    outputLatency(),
    userDelaySeconds()
  )
  // Free-wheeling past the end of a song the leader never reported ending.
  const length = Number(state.track.duration) || 0
  if (length && expected > length) return
  // A song that ended here a little before the leader's: wait for the
  // leader's next one instead of restarting this one from the top.
  const end = Number(audio.duration) || length
  if (audio.ended && end && expected >= end - 1) return
  const settled = localNow() - lastSeekAt > SEEK_SETTLE_MS
  // A noisy `currentTime` isn't chased: the speed bends on the median of
  // the last few errors; only a large raw error jumps at once.
  lastRawErr = audio.currentTime - expected
  const smooth = smoothError(errHistory, lastRawErr)
  errHistory = smooth.history
  lastErr = smooth.value
  const fix =
    Math.abs(lastRawErr) > SEEK_THRESHOLD
      ? correction(lastRawErr, expected)
      : correction(smooth.value, expected, smooth.deadZone)
  lastRate = fix.rate
  // Nothing to correct until a click lets this device play: a suspended
  // context or a refused play() stalls the audio, and asking again every
  // 250 ms would only be refused again.
  if (needsGesture.value || graphState.value === 'suspended') return
  if (audio.paused) {
    if (usePlayer().playBlocked?.value) return
    if (settled) {
      audio.currentTime = Math.max(0, expected + 0.15)
      lastSeekAt = localNow()
      errHistory = []
    }
    player.play()
    return
  }
  if (fix.seek !== undefined && settled) {
    audio.currentTime = fix.seek
    lastSeekAt = localNow()
    errHistory = []
  }
  player.setRateOverride(fix.rate)
}

const userDelaySeconds = () => delaySeconds(userDelayMs.value)

/** The leader is silent and a song ended here: go on with its queue. */
function onFollowerEnded() {
  if (role.value !== 'follower') return
  if (!leaderSilent({ state: lastState, lastAt: lastStateAt, now: localNow() }))
    return
  internal += 1
  try {
    goOnWithQueue()
  } finally {
    internal -= 1
  }
}

function goOnWithQueue() {
  const leader = useHandoff().sessions.value.find(
    (s) => s.id === group.value?.leader?.id
  )
  const queue = leader?.queue
  if (!queue?.items) return
  const upcoming = queue.items.slice(queue.index + 1).find((item) => item?.file)
  if (!upcoming) return
  const player = usePlayer()
  player.resumeQueue([normalizeTrack(upcoming)], { index: 0, at: 0 })
  lastLoadKey = upcoming.file
}

function startFollowing() {
  const player = usePlayer()
  player.setFollowing(true)
  player.setFollowerDelegate?.(followerGesture)
  lastState = null
  lastLoadKey = ''
  warnedKey = ''
  alignTimer = setInterval(align, ALIGN_MS)
  const audio = player.getAudio()
  audio.addEventListener?.('ended', onFollowerEnded)
  audioCleanup = () => audio.removeEventListener?.('ended', onFollowerEnded)
}

// ── The device the user touches leads ────────────────────────────────

/** Send an order to the leader (the tab that gives the tempo). */
function relay(action, extra = {}) {
  const leader = group.value?.leader
  if (!leader) return Promise.resolve(false)
  const handoff = useHandoff()
  const known = handoff.sessions.value.find((s) => s.id === leader.id)
  return handoff.command(known || { id: leader.id, client: '?' }, action, extra)
}

/**
 * A follower's gesture that needs the lead because the leader is a
 * forgotten device (paused for over 10 minutes, or gone): this device
 * leads and is the only one to sound. `false` when the leader is still
 * there (or the group is gone): the order then goes to the leader.
 */
async function claim() {
  const me = selfMember()
  if (!me || lastState?.playing) return false
  const seen = changes
  try {
    const res = await API.leadPlaybackSync(me.id, { claim: true })
    if (seen === changes) setGroup(res.data || null)
    return true
  } catch {
    return false
  }
}

/** This device, silent until now, leads and sounds: load what was shown. */
function loadShown() {
  const state = lastState
  forceLoad = false
  // The handover that made this device the leader has loaded the queue.
  if (!state?.track?.file || localNow() - handoverLoadedAt < 5000) return
  usePlayer().resumeQueue([normalizeTrack(state.track)], {
    index: 0,
    at: state.position,
  })
}

/**
 * Starting another song or queue on a member: it is sent to the leader as
 * a `load`, so the music goes on where it sounds. A device that sounds
 * plays it here at once too (inside the user's click, so the browser lets
 * it); a silent one loads it only to read the queue, then lets go of the
 * audio. When the leader is a forgotten device this one leads instead.
 */
async function launch(name, run) {
  const silent = wasSilent
  launching = true
  run()
  if (silent) usePlayer().releaseAudio?.()
  try {
    if (await claim()) {
      if (silent) run()
      return
    }
    const player = usePlayer()
    const here = ['enqueue', 'playNext'].includes(name)
    const order = loadCommand(
      player.playlist.value,
      player.currentIndex.value,
      here ? player.currentTime.value : 0
    )
    if (order) await relay('load', order)
  } finally {
    launching = false
  }
}

/**
 * What the player asks when the user touches this tab while it follows
 * (`player.setFollowerDelegate`): `true` when taken over here. The calls
 * of the synchronization itself are let through.
 */
function followerGesture(action, extra, run) {
  if (internal || role.value !== 'follower') return false
  if (action === 'launch') {
    void launch(extra?.name, run)
    return true
  }
  if (['play', 'pause', 'next', 'previous'].includes(action)) {
    // The button turns at once; the leader's state confirms it.
    expectPlaying(action !== 'pause')
  }
  if (action === 'play') {
    void (async () => {
      const silent = wasSilent
      if (await claim()) {
        internal += 1
        try {
          if (silent) loadShown()
          usePlayer().play()
        } finally {
          internal -= 1
        }
      } else if (!(await relay(action, extra))) clearPending()
    })()
    return true
  }
  void relay(action, extra).then((ok) => ok || clearPending())
  return true
}

// ── Group lifecycle ──────────────────────────────────────────────────
function teardown() {
  const player = usePlayer()
  pingTimers.forEach(clearTimeout)
  pingTimers = []
  for (const timer of [clockTimer, emitTimer, alignTimer]) clearInterval(timer)
  clockTimer = emitTimer = alignTimer = null
  stopWatch?.()
  stopWatch = null
  audioCleanup?.()
  audioCleanup = null
  player.setFollowing(false)
  player.setRemoteView?.(null)
  listenPrompt = false
  player.setFollowerDelegate?.(null)
  player.setRateOverride(null)
  clearPending()
  launching = false
  lastState = null
  leaderPlaying.value = false
  tookLead.value = false
  lastErr = null
  lastRawErr = null
  errHistory = []
  lastRate = 1
  hideJoinPrompt()
}

function deviceName(leader) {
  if (leader?.player === API.clientId) return t('sync.thisDevice')
  const session = useHandoff().sessions.value.find((s) => s.id === leader?.id)
  return session?.client || '?'
}

/**
 * This tab became the leader: carry on from what the old one played, with its
 * whole queue. When this tab already sounds that very song the audio is left
 * alone and the queue is swapped under it.
 */
function takeOver(handover) {
  const player = usePlayer()
  const state = handover?.state
  const plan = handoverPlan(handover, serverNow(), { latSelf: outputLatency() })
  if (
    !wasSilent &&
    state?.track &&
    sameTrack(player.currentTrack.value, state.track)
  ) {
    const index = plan
      ? plan.rows.findIndex((row) => sameTrack(row, state.track))
      : -1
    if (index >= 0) player.adoptQueue?.(plan.rows.map(normalizeTrack), index)
    return
  }
  tookLead.value = true
  if (!plan) return
  handoverLoadedAt = localNow()
  player.resumeQueue(plan.rows.map(normalizeTrack), {
    index: plan.index,
    at: plan.at,
  })
  if (!plan.playing) player.pause()
}

/**
 * A member that doesn't sound here downloads nothing: its audio is
 * unloaded and the interface shows the shared playback (`remoteTick`).
 * Getting the sound loads the leader's song again.
 */
function applyOutput(wasRole) {
  const player = usePlayer()
  // Auto-sync often leaves the other devices as silent remotes.
  // Only simultaneous speakers need identical transition timing.
  player.setSoleOutput?.(
    role.value === 'leader' &&
      sounds.value &&
      group.value.members.every(
        (member) => isSelf(member) || member.output === false
      )
  )
  const silent = Boolean(role.value) && !sounds.value
  if (silent && !wasSilent) player.releaseAudio?.()
  if (!silent && wasSilent) {
    player.setRemoteView?.(null)
    // The audio holds nothing (or an old song): load the leader's.
    forceLoad = true
    lastLoadKey = ''
    // A silent member now sounds: if the browser refuses, say so.
    if (role.value && wasRole) listenPrompt = true
  }
  wasSilent = silent
  if (!role.value) forceLoad = false
  if (silent) remoteTick()
}

/** Show the leader's playback here, extrapolated from its last state. */
function remoteTick() {
  const player = usePlayer()
  const state = lastState
  if (!state?.track) {
    player.setRemoteView?.(null)
    return
  }
  const playing = pending.value ? pending.value.playing : Boolean(state.playing)
  const elapsed = state.playing ? (serverNow() - state.at) / 1000 : 0
  player.setRemoteView?.({
    track: normalizeTrack(state.track),
    position: Math.max(0, state.position + elapsed),
    playing,
  })
}

function setGroup(next, handover = null) {
  changes += 1
  const before = group.value
  const wasRole = role.value
  group.value = next || null
  const nowRole = role.value
  const account = useAccount()
  // A member's player closing at a song's end must not look like a stop.
  if (account.inSyncGroup) account.inSyncGroup.value = Boolean(nowRole)
  const changed = (before?.id || '') !== (next?.id || '') || wasRole !== nowRole
  if (changed) {
    clearPending()
    if (wasRole) teardown()
    if (nowRole) {
      calibrate()
      clockTimer = setInterval(tick, CLOCK_MS)
      const player = usePlayer()
      player.setRateOverride(1)
      if (nowRole === 'leader') {
        // Starting a song of its own wins over the queue the group had.
        if (handover && !launching) takeOver(handover)
        startLeading()
      } else startFollowing()
    }
  }
  applyOutput(wasRole)
  // A change the user asked for (Play here, claim, take, leaving) is no news.
  const asked = ['output', 'claim', 'take', 'leave'].includes(handover?.reason)
  if (!handover || !nowRole || asked) return
  useUi().toast(t('sync.tookOver', { device: deviceName(next?.leader) }))
}

async function load() {
  const seen = changes
  try {
    const res = await API.getPlaybackSync()
    // A frame that came meanwhile is newer than this answer.
    if (seen === changes) setGroup(res.data || null)
  } catch {
    // No group known: a frame tells when one starts.
  }
}

function onMessage(data) {
  switch (data?.type) {
    case 'playback_sync':
      setGroup(data.group, data.handover)
      break
    case 'presence':
      present.value = Array.isArray(data.devices) ? data.devices : []
      break
    case 'clock_pong':
      onPong(data)
      break
    case 'sync_state':
      if (role.value !== 'follower' || data.group !== group.value?.id) break
      lastState = data
      leaderPlaying.value = Boolean(data.playing)
      if (pending.value && pending.value.playing === Boolean(data.playing))
        clearPending()
      lastStateAt = localNow()
      lastLeadAt = 0
      align()
      break
    default:
  }
}

/** Follow the group (once signed in): its frames, the clock, reconnects. */
function start() {
  if (started) return
  started = true
  // An order from another device may start the sound with no touch here:
  // the first touch of the page unlocks the audio for it.
  onFirstGesture(() => {
    usePlayer().unlockAudio?.()
    unlockEqualizer()
  })
  watch(needsGesture, syncJoinPrompt)
  // A follower's play button shows the group's state, not its audio's.
  watch(
    [role, groupPlaying],
    ([now, playing]) =>
      usePlayer().setPlayingView?.(now === 'follower' ? playing : null),
    { immediate: true }
  )
  // The leader's own player agrees with what was asked: it shows.
  watch(
    () => usePlayer().isPlaying?.value,
    (playing) => {
      if (
        role.value === 'leader' &&
        pending.value?.playing === Boolean(playing)
      )
        clearPending()
    }
  )
  // A volume change (the user's, or another device's order) is announced,
  // slowly enough for a slider drag not to flood the socket.
  let volumeTimer = null
  watch(
    () => usePlayer().volume?.value,
    () => {
      clearTimeout(volumeTimer)
      volumeTimer = setTimeout(sendPresence, VOLUME_PRESENCE_MS)
    }
  )
  void load()
  API.onMessage(onMessage)
  API.onOpen?.(() => {
    sendPresence()
    void load()
    if (group.value) calibrate()
  })
  // The socket may be open already: say so now, then every 30 s.
  sendPresence()
  presenceTimer = setInterval(sendPresence, PRESENCE_MS)
}

/** Learn this tab's own session id (the panel offers "This device"). */
async function refreshSelf() {
  try {
    const res = await API.getPlaybackSessions()
    selfSession.value = (res.data || []).find((s) => s.current) || null
  } catch {
    // Keep what was known.
  }
}

/** Start a group out of the picked sessions; whether it worked. */
async function startGroup(picked) {
  const devices = (picked || []).filter((d) => d?.id)
  const leader = pickLeader(devices, API.clientId)
  if (!leader || devices.length < 2) return false
  measureLatency(true)
  // The leader first, the others in the order picked.
  const members = [leader, ...devices.filter((d) => d.id !== leader.id)]
  try {
    const res = await API.startPlaybackSync(
      leader.id,
      members.map((d) => d.id)
    )
    setGroup(res.data)
    return true
  } catch {
    useUi().toast(t('sync.failed'), { kind: 'error' })
    return false
  }
}

/** Take this device out of the group. */
async function leave() {
  const me = selfMember()
  if (!me) return false
  try {
    await API.leavePlaybackSync(me.id)
    setGroup(null)
    // Leaving by hand ends the automatic joining too, or it would undo it.
    if (autoSync.value) keepAuto(false)
    return true
  } catch {
    useUi().toast(t('sync.failed'), { kind: 'error' })
    return false
  }
}

/** End the group for everyone. */
async function stop() {
  try {
    await API.stopPlaybackSync()
    setGroup(null)
    return true
  } catch {
    useUi().toast(t('sync.failed'), { kind: 'error' })
    return false
  }
}

/** Name of the device that leads, for the prompt. */
function leaderName() {
  const leader = group.value?.leader
  if (!leader || leader.player === API.clientId) return ''
  return (
    useHandoff().sessions.value.find((s) => s.id === leader.id)?.client || ''
  )
}

/**
 * "Join the sync": run from a click, so the browser lets this device play.
 * Wakes the audio graph, plays, and lets the next alignment settle it.
 */
function join() {
  measureLatency(true)
  resumeEqualizer()
  const player = usePlayer()
  try {
    player
      .getAudio()
      .play()
      ?.catch?.(() => {})
  } catch {
    // Still blocked: the prompt stays.
  }
}

function hideJoinPrompt() {
  if (joinToast === null) return
  useUi().dismiss?.(joinToast)
  joinToast = null
  listenPrompt = false
}

function syncJoinPrompt(needed) {
  // A leader the browser keeps from sounding says it is not playing, or the
  // group would hand the music back to the old device after the grace.
  if (needed && role.value === 'leader') useAccount().reportNow?.('paused')
  if (!needed) return hideJoinPrompt()
  if (joinToast !== null) return
  const device = leaderName()
  const text = listenPrompt
    ? t('sync.tapToListen')
    : device
      ? t('sync.joinPromptDevice', { device })
      : t('sync.joinPrompt')
  joinToast =
    useUi().toast(text, {
      timeout: 0,
      action: {
        label: t('sync.join'),
        run: () => {
          joinToast = null
          join()
        },
      },
    }) ?? -1
}

function setDelay(ms) {
  const value = Number(ms)
  userDelayMs.value = Number.isFinite(value)
    ? Math.max(-MAX_DELAY_MS, Math.min(MAX_DELAY_MS, Math.round(value)))
    : 0
  try {
    storage()?.setItem(DELAY_KEY, String(userDelayMs.value))
  } catch {
    // Not kept: it still applies until the page closes.
  }
}

/** Only these members (`'all'`: every one) sound; the others follow muted. */
async function setOutput(ids) {
  const seen = changes
  try {
    const res = await API.outputPlaybackSync(ids)
    if (seen === changes) setGroup(res.data || null)
    return true
  } catch {
    useUi().toast(t('sync.failed'), { kind: 'error' })
    return false
  }
}

/** "Play here": this device alone sounds. */
function playHere() {
  const me = selfMember()
  if (me) return setOutput([me.id])
  useUi().toast(t('sync.failed'), { kind: 'error' })
  return Promise.resolve(false)
}

/** "Play there": the listed device alone sounds. */
function playThere(session) {
  if (session?.id) return setOutput([session.id])
  useUi().toast(t('sync.failed'), { kind: 'error' })
  return Promise.resolve(false)
}

/**
 * The speaker of a device in the group: sounds → stops, silent → sounds, the
 * others as they are. The last device that sounds can't be silenced.
 */
function toggleOutput(session) {
  const members = group.value?.members || []
  const target = members.find((m) => m.id === session?.id)
  if (!target) return Promise.resolve(false)
  const on = new Set(members.filter((m) => m.output !== false).map((m) => m.id))
  if (on.has(target.id)) {
    if (on.size <= 1) return Promise.resolve(false)
    on.delete(target.id)
  } else on.add(target.id)
  return setOutput(on.size === members.length ? 'all' : [...on])
}

/** Whether a member of the group is this tab. */
const isSelf = (member) => Boolean(member) && member.player === API.clientId

/** "Play on all devices". */
const playAll = () => setOutput('all')

/** Whether a listed device sounds. */
function soundsOn(session) {
  const member = group.value?.members?.find((m) => m.id === session?.id)
  return Boolean(member && member.output !== false)
}

/** The role of a listed device in the group: 'leader', 'follower' or ''. */
function memberRole(session) {
  const current = group.value
  if (!current || !session) return ''
  if (current.leader?.id === session.id) return 'leader'
  return current.members.some((m) => m.id === session.id) ? 'follower' : ''
}

/**
 * Drive a device from here. An order for a follower goes to the leader (the
 * followers obey it); one for the leader's own tab runs here.
 */
async function drive(session, action) {
  const handoff = useHandoff()
  if (memberRole(session) !== 'follower') {
    return handoff.command(session, action)
  }
  const leader = group.value.leader
  if (leader.player !== API.clientId) return relay(action)
  const player = usePlayer()
  const run = {
    play: [player.play, 'playing'],
    pause: [player.pause, 'paused'],
    next: [player.next, 'playing'],
    previous: [player.prev, 'playing'],
  }[action]
  if (!run) return false
  run[0]()
  useAccount().reportNow(run[1])
  return true
}

/**
 * One order for the whole group, from the panel's single row of controls
 * (`play`, `pause`, `next`, `previous`): the leader runs it here, a follower
 * sends it to the leader (or leads, for a forgotten one). The button turns at
 * once; whether it went through.
 */
async function controlGroup(action) {
  if (!group.value) return false
  if (!role.value) {
    expectPlaying(action !== 'pause')
    const sent = await relay(action)
    if (!sent) clearPending()
    return sent
  }
  if (role.value === 'follower') {
    return followerGesture(action, {}, () => {})
  }
  const player = usePlayer()
  const run = {
    play: [player.play, 'playing'],
    pause: [player.pause, 'paused'],
    next: [player.next, 'playing'],
    previous: [player.prev, 'playing'],
  }[action]
  if (!run) return false
  expectPlaying(action !== 'pause')
  run[0]()
  useAccount().reportNow(run[1])
  return true
}

export function useSync() {
  return {
    group,
    role,
    sounds,
    autoSync,
    setAutoSync,
    deviceName: chosenName,
    setDeviceName,
    others,
    present,
    idleDevices: (sessions) =>
      idleDevices(present.value, sessions, API.clientId),
    setOutput,
    playHere,
    playThere,
    playAll,
    toggleOutput,
    isSelf,
    soundsOn,
    selfSession,
    userDelayMs,
    start,
    refreshSelf,
    startGroup,
    leave,
    stop,
    setDelay,
    join,
    needsGesture,
    measuredLatency,
    memberRole,
    drive,
    groupPlaying,
    controlGroup,
  }
}

// Read-only diagnostics for the browser console while tuning by ear.
if (typeof window !== 'undefined') {
  const ms = (value) =>
    value === null ? null : Math.round(value * 1000 * 10) / 10
  Object.defineProperty(window, '__downtifySync', {
    configurable: true,
    get: () => ({
      role: role.value || '',
      clockOffsetMs: Math.round(offsetAt(clock, localNow())),
      // Best round trip of the window, without the server's own time.
      delayMs: clock ? Math.round(clock.delay * 100) / 100 : null,
      rttMs: clock ? Math.round(clock.delay * 100) / 100 : null,
      driftPpm: clock ? Math.round(clock.driftPpm * 10) / 10 : 0,
      samples: clock ? clock.count : 0,
      outputClock:
        playerOutputStamp() === null ? 'currentTime' : 'output-timestamp',
      latencyMs: ms(outputLatency()),
      // Smoothed error (median of the last four); the raw one beside it.
      errMs: ms(lastErr),
      rawErrMs: ms(lastRawErr),
      rate: lastRate,
      blocked: needsGesture.value,
    }),
  })
}
