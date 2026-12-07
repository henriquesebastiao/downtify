// "Continue here": picking up on this device what another one of the
// same account plays. Pure, so they're unit-testable; the polling and
// the player live in model/handoff.js.

/** Most songs of the queue sent with a playback report (the server's cap). */
export const MAX_REPORTED_QUEUE = 500
/** Songs kept before the playing one when a long queue is cut. */
const QUEUE_HISTORY = 50

function reportable(track) {
  return Boolean(
    track?.file && !track.stream && !track.isPodcast && !track.isPreview
  )
}

/**
 * The `queue` of a playback report: the library songs of `tracks` and
 * which one plays (`index` in `tracks`), cut to MAX_REPORTED_QUEUE songs
 * around it. `null` when the playing song isn't a library song: there is
 * nothing another device could load.
 */
export function queueReport(tracks, index) {
  const items = []
  let current = -1
  ;(tracks || []).forEach((track, i) => {
    if (!reportable(track)) return
    if (i === index) current = items.length
    items.push({
      file: track.file,
      title: track.title || '',
      artist: (track.artists || []).join(', ') || track.artist || '',
      album: track.album || '',
      duration: Number(track.duration) || 0,
    })
  })
  if (current < 0) return null
  const start = Math.max(
    0,
    Math.min(current - QUEUE_HISTORY, items.length - MAX_REPORTED_QUEUE)
  )
  return {
    items: items.slice(start, start + MAX_REPORTED_QUEUE),
    index: current - start,
  }
}

/** What tells two queue reports apart (to send a queue only when it changed). */
export function queueSignature(queue) {
  if (!queue) return ''
  return `${queue.index}\n${queue.items.map((item) => item.file).join('\n')}`
}

/**
 * What another player of the account offers to load here: its queue
 * (songs this browser can play: they have a `file`) and where in it, or
 * just its song when it sent no queue. `null` when there's nothing
 * playable.
 */
export function resumePlan(session) {
  const songs = (session?.queue?.items || []).filter((item) => item?.file)
  const playing = session?.track?.file
  if (songs.length) {
    const reported = session.queue.items[session.queue.index]
    let index = songs.indexOf(reported)
    if (index < 0 && playing)
      index = songs.findIndex((item) => item.file === playing)
    return {
      rows: songs,
      index: Math.max(0, index),
      at: index < 0 ? 0 : Number(session.position) || 0,
    }
  }
  if (!playing) return null
  return { rows: [session.track], index: 0, at: Number(session.position) || 0 }
}

/**
 * Whether this device can pick up what `session` plays. A paused one on
 * the song `playing` here is left out: it's the one this device just
 * took over.
 */
export function canContinue(session, { playing = '' } = {}) {
  return Boolean(
    session &&
    !session.current &&
    !(playing && session.paused && session.track?.file === playing) &&
    resumePlan(session)
  )
}

/**
 * The account's other players that have something this one can load.
 */
export function otherSessions(sessions, { playing = '' } = {}) {
  return (sessions || []).filter((session) => canContinue(session, { playing }))
}

/** Every player of the account but this one, loadable or not. */
export function otherDevices(sessions) {
  return (sessions || []).filter((session) => session && !session.current)
}

/**
 * The device list after a `playback_state` frame: a player's new state
 * replaces (or joins) its row, and `stopped` removes it. The frame has no
 * queue, so the one already known is kept. `self` is this tab's player id.
 */
export function applyPlaybackState(sessions, frame, { self = '' } = {}) {
  const list = sessions || []
  if (!frame) return list
  if (frame.stopped) {
    return list.some((s) => s.id === frame.id)
      ? list.filter((s) => s.id !== frame.id)
      : list
  }
  const incoming = frame.session
  if (!incoming?.id || incoming.current) return list
  if (self && incoming.player === self) return list
  const known = list.find((s) => s.id === incoming.id)
  const merged = { ...known, ...incoming }
  if (!incoming.queue && known?.queue) merged.queue = known.queue
  return known
    ? list.map((s) => (s.id === incoming.id ? merged : s))
    : [...list, merged]
}

/**
 * The `load` order that sends this tab's queue to another player: its
 * library songs, which one plays and where. `null` when the playing song
 * isn't a library song (nothing the other device could load).
 */
export function loadCommand(tracks, index, position = 0) {
  const queue = queueReport(tracks, index)
  if (!queue) return null
  return { queue, position: Math.max(0, Number(position) || 0) }
}

/**
 * What an incoming `load` order plays here: the queue and position it
 * carries as a resume plan, or `null` when none of its songs is playable.
 */
export function loadPlan(order) {
  const items = order?.queue?.items || []
  return resumePlan({
    queue: order?.queue,
    track: items[order?.queue?.index] || null,
    position: order?.position,
  })
}

/** A paused player keeps answering "I'm here" for at most 30 minutes. */
export const PAUSED_HEARTBEAT_MAX_MS = 30 * 60 * 1000

/**
 * Whether a paused tab should repeat its report now, so the server keeps
 * it as a player that can be driven: every `every` ms, for at most 30
 * minutes after the pause.
 */
export function pausedHeartbeatDue({ paused, pausedAt, lastSent, now, every }) {
  if (!paused || !pausedAt) return false
  if (now - pausedAt > PAUSED_HEARTBEAT_MAX_MS) return false
  return now - lastSent >= every
}

/** A session's song as one line: `Title · Artist`. */
export function sessionLabel(session) {
  const track = session?.track || {}
  return [track.title, track.artist].filter(Boolean).join(' · ')
}
