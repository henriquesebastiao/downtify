// The account's other players (tabs, the apps) heard from lately: picking
// up what one of them plays ("Continue here"), driving it from here, and
// obeying the same orders sent by another device. The list comes from
// `GET /api/playback/sessions`, asked again every 30 s while the page is
// visible, and follows `playback_state` frames in between; taking over a
// song tells its player to pause (`playback_transferred`); orders arrive
// as `playback_command`.
import { ref } from 'vue'

import API from '/src/model/api'
import { t } from '/src/i18n'
import {
  applyPlaybackState,
  canContinue,
  loadCommand,
  loadPlan,
  otherDevices,
  queueReport,
  resumePlan,
} from '/src/lib/handoff'
import { normalizeTrack } from '/src/lib/library'
import { useAccount } from '/src/model/account'
import { usePlayer } from '/src/model/player'
import { useUi } from '/src/model/ui'

const POLL_MS = 30000
const sessions = ref([])
let started = false

async function refresh() {
  try {
    const res = await API.getPlaybackSessions()
    sessions.value = otherDevices(res.data)
  } catch {
    // Keep the last list: the next poll tries again.
  }
}

// What this tab does when another device sends it an order.
function runCommand(data) {
  const player = usePlayer()
  let state = null
  switch (data.action) {
    case 'play':
      player.play()
      state = 'playing'
      break
    case 'pause':
      player.pause()
      state = 'paused'
      break
    case 'next':
      player.next()
      state = 'playing'
      break
    case 'previous':
      player.prev()
      state = 'playing'
      break
    case 'seek':
      if (!Number.isFinite(Number(data.position))) return
      player.seek(Number(data.position))
      break
    case 'volume': {
      // The same path as the player's own slider: applied and kept. The
      // account report (the player watches its volume) and the presence
      // announce the new level to the other devices.
      const level = Number(data.level)
      if (!Number.isFinite(level) || level < 0 || level > 1) return
      player.setVolume(level)
      return
    }
    case 'load': {
      const plan = loadPlan(data)
      if (!plan) return
      player.resumeQueue(plan.rows.map(normalizeTrack), {
        index: plan.index,
        at: plan.at,
      })
      useUi().toast(t('handoff.playingFrom', { device: data.from || '?' }))
      state = 'playing'
      break
    }
    default:
      return
  }
  useAccount().reportNow(state)
}

function onMessage(data) {
  if (data?.type === 'playback_command') {
    if (data.player === API.clientId) runCommand(data)
    return
  }
  if (data?.type === 'playback_state') {
    sessions.value = applyPlaybackState(sessions.value, data, {
      self: API.clientId,
    })
    return
  }
  if (data?.type !== 'playback_transferred') return
  if (data.player === API.clientId) {
    // Another device took over this tab's song.
    const player = usePlayer()
    if (player.isPlaying.value) player.pause()
    useUi().toast(t('handoff.moved', { device: data.to || '?' }))
    return
  }
  void refresh()
}

/** Start following the account's other players (once signed in). */
function start() {
  if (started) return
  started = true
  void refresh()
  API.onMessage(onMessage)
  if (typeof document === 'undefined') return
  setInterval(() => {
    if (!document.hidden) void refresh()
  }, POLL_MS)
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) void refresh()
  })
}

/**
 * Load what `session` plays (its queue, at its position) here and tell
 * it to pause. Whether there was anything to play.
 */
function continueFrom(session) {
  const plan = resumePlan(session)
  if (!plan) {
    useUi().toast(t('handoff.failed'), { kind: 'error' })
    return false
  }
  usePlayer().resumeQueue(plan.rows.map(normalizeTrack), {
    index: plan.index,
    at: plan.at,
  })
  // It pauses: the next frame confirms it.
  sessions.value = sessions.value.map((s) =>
    s.id === session.id ? { ...s, paused: true } : s
  )
  API.transferPlayback(session.id).catch(() => {
    // It went quiet meanwhile: nothing left to pause.
  })
  return true
}

/** Whether "Continue here" has something to load from `session`. */
function canContinueFrom(session) {
  return canContinue(session, {
    playing: usePlayer().currentTrack.value?.file || '',
  })
}

/** Whether this tab has a library song loaded that another device can play. */
function canListenElsewhere() {
  const player = usePlayer()
  return Boolean(
    queueReport(player.playlist?.value, player.currentIndex?.value)
  )
}

/** Drive another player from here; false (and a toast) when it fails. */
async function command(session, action, extra = {}) {
  try {
    await API.playbackCommand(session.id, action, extra)
    return true
  } catch {
    useUi().toast(
      t('handoff.commandFailed', { device: session.client || '?' }),
      {
        kind: 'error',
      }
    )
    return false
  }
}

/** Send this tab's queue and position to `session`, then pause here. */
async function listenThere(session) {
  const player = usePlayer()
  const order = loadCommand(
    player.playlist.value,
    player.currentIndex.value,
    player.currentTime.value
  )
  if (!order) return false
  if (!(await command(session, 'load', order))) return false
  player.pause()
  useUi().toast(t('handoff.sentTo', { device: session.client || '?' }))
  return true
}

export function useHandoff() {
  return {
    sessions,
    refresh,
    start,
    continueFrom,
    canContinueFrom,
    canListenElsewhere,
    command,
    listenThere,
  }
}
