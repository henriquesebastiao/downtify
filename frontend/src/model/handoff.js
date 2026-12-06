// "Continue here": the account's other players (tabs, the apps) heard
// from lately, and picking up what one of them plays. The list comes
// from `GET /api/playback/sessions`, asked again every 30 s while the
// page is visible; taking over a song tells its player to pause
// (`playback_transferred` over the WebSocket).
import { ref } from 'vue'

import API from '/src/model/api'
import { t } from '/src/i18n'
import { otherSessions, resumePlan } from '/src/lib/handoff'
import { normalizeTrack } from '/src/lib/library'
import { usePlayer } from '/src/model/player'
import { useUi } from '/src/model/ui'

const POLL_MS = 30000
const sessions = ref([])
let started = false

async function refresh() {
  try {
    const res = await API.getPlaybackSessions()
    sessions.value = otherSessions(res.data, {
      playing: usePlayer().currentTrack.value?.file || '',
    })
  } catch {
    // Keep the last list: the next poll tries again.
  }
}

function onMessage(data) {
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
  sessions.value = sessions.value.filter((s) => s.id !== session.id)
  API.transferPlayback(session.id).catch(() => {
    // It went quiet meanwhile: nothing left to pause.
  })
  return true
}

export function useHandoff() {
  return { sessions, refresh, start, continueFrom }
}
