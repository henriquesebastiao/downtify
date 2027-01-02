// The download queue's pause switch: `GET /api/queue/state` plus the
// `queue_state` frames the server pushes whenever it changes. A paused
// queue starts nothing new; `pausing` means downloads already running
// are still finishing. `focus` means Focus mode holds normal downloads
// (`paused` is true then too); resuming turns it off. `memory` is the
// memory guard's say, apart from the pause: `careful` runs fewer
// downloads at once, `hold` starts none until memory drops. `holds`
// names what else holds normal downloads (`companion`: the Spotify
// companion is down and set to pause them). `youtubeHold` says YouTube
// downloads wait for the cookies (signed out) and how many songs are
// parked behind it.
import { computed, reactive, ref } from 'vue'

import API from '/src/model/api'

const status = reactive({
  paused: false,
  focus: false,
  state: 'running',
  active: 0,
  memory: 'normal',
  holds: [],
  userPaused: false,
  youtubeHold: { held: false, checking: false, parked: 0 },
})
const busy = ref(false)

export function holdsFrom(data) {
  const raw = data?.holds
  if (!Array.isArray(raw)) return []
  return raw.filter((name) => typeof name === 'string' && name)
}

/** `{held, parked}` from a queue state answer (missing = not held). */
export function youtubeHoldFrom(data) {
  const raw = data?.youtube_hold
  return {
    held: Boolean(raw?.held),
    // Held only until the cookies' first check: nothing to say yet.
    checking: Boolean(raw?.checking),
    parked: Math.max(0, Number(raw?.parked) || 0),
  }
}

function apply(data) {
  if (!data || typeof data !== 'object') return
  status.paused = Boolean(data.paused)
  status.focus = Boolean(data.focus)
  status.state = data.state || (status.paused ? 'paused' : 'running')
  status.active = Number(data.active) || 0
  status.memory = ['careful', 'hold'].includes(data.memory)
    ? data.memory
    : 'normal'
  status.holds = holdsFrom(data)
  // The ordinary pause alone (Resume lifts it); older servers don't
  // tell it apart, and nothing but it paused there.
  status.userPaused =
    'user_paused' in data ? Boolean(data.user_paused) : status.paused
  status.youtubeHold = youtubeHoldFrom(data)
}

export async function refreshQueueState() {
  const res = await API.getQueueState()
  apply(res.data)
}

API.onMessage((data) => {
  if (data?.type === 'queue_state') apply(data)
})

refreshQueueState().catch(() => {})

async function change(request) {
  busy.value = true
  try {
    const res = await request()
    apply(res.data)
  } finally {
    busy.value = false
  }
}

export function useQueuePause() {
  return {
    status,
    busy,
    paused: computed(() => status.paused),
    // Held by Focus mode: say that, not "paused".
    focus: computed(() => status.focus),
    // Paused, with downloads still running to completion.
    draining: computed(() => status.state === 'pausing'),
    // The memory guard holds or slows the queue (not a pause).
    memory: computed(() => status.memory),
    holds: computed(() => status.holds),
    // The Spotify companion is down and holds normal downloads.
    companion: computed(() => status.holds.includes('companion')),
    userPaused: computed(() => status.userPaused),
    // YouTube downloads wait for the cookies (not a pause).
    youtubeHold: computed(() => status.youtubeHold),
    pause: () => change(API.pauseQueue),
    resume: () => change(API.resumeQueue),
    refresh: refreshQueueState,
  }
}
