// The Maintenance page's state: what heavy library jobs are running or
// waiting, and the memory they share (GET /api/maintenance). One copy is
// kept for the whole app: the sidebar badge reads it every 30 s while an
// admin is signed in, and the page reads it every 3 s while it is open.
import {
  computed,
  effectScope,
  getCurrentInstance,
  onMounted,
  onUnmounted,
  ref,
  watch,
} from 'vue'

import { t } from '/src/i18n'
import API from '/src/model/api'
import { useAuth } from '/src/model/auth'
import { onWaiting } from '/src/model/waiting'

const PAGE_MS = 3000
const BADGE_MS = 30000

const view = ref(null)
const loading = ref(false)
const failed = ref(false)

/** Running heavy jobs plus the ones waiting in line (the nav badge). */
export function badgeCount(data) {
  if (!data) return 0
  const heavy = (data.running || []).filter((job) => job.heavy).length
  return heavy + (data.waiting || []).length
}

const badge = computed(() => badgeCount(view.value))

/**
 * Whether a job kind already runs or waits on the queue: 'running',
 * 'waiting', or '' (then the page may offer to start it).
 */
export function queueState(data, kind) {
  if (!data || !kind) return ''
  if ((data.running || []).some((job) => job.heavy && job.kind === kind)) {
    return 'running'
  }
  if ((data.waiting || []).some((job) => job.kind === kind)) return 'waiting'
  return ''
}

/** A message, or '' when the language has no text for that key. */
function known(translate, key) {
  const text = translate(key)
  return text === key ? '' : text
}

/**
 * The step a running job is at, in the reader's language when the server
 * gave its key (the Doctor's steps), else its own words; a key with
 * no text anywhere shows nothing.
 */
export function stepText(job, translate = t) {
  const said = job?.step_key
    ? known(translate, `doctor.step.${job.step_key}`)
    : ''
  return said || job?.step || ''
}

/**
 * Why a job failed: a refused start's code in the reader's language,
 * else the server's own text.
 */
export function errorText(job, translate = t) {
  if (job?.error_code) {
    const text = known(translate, `doctor.error.${job.error_code}`)
    if (text) return text
  }
  return job?.error || ''
}

/**
 * Why a start the page asked for was refused (the answer's ``detail``):
 * the Doctor's message for its codes (no formats picked, a check to run
 * again first), else the server's words, else a plain "couldn't start".
 */
export function startErrorText(detail, translate = t) {
  if (detail?.code === 'doctor_busy') return translate('maintenance.doctorBusy')
  const said = errorText(
    {
      error_code: detail?.code,
      error: typeof detail === 'string' ? detail : '',
    },
    translate
  )
  return said || translate('maintenance.startFailed')
}

/** How full the memory budget is, in whole percent; null if unknown. */
export function memoryPercent(memory) {
  if (!memory || !memory.budget || memory.used == null) return null
  return Math.round((memory.used / memory.budget) * 100)
}

/** "about 1 h 40 min", "about 12 min" or "under a minute". */
export function timeLeft(seconds, translate = t) {
  if (seconds == null || !Number.isFinite(seconds)) return ''
  if (seconds < 60) return translate('maintenance.underMinute')
  const minutes = Math.round(seconds / 60)
  const hours = Math.floor(minutes / 60)
  if (hours < 1) return translate('maintenance.aboutMinutes', { m: minutes })
  return translate('maintenance.aboutHours', { h: hours, m: minutes % 60 })
}

/**
 * Bytes as "2.1 GB" (or "512 MB" below a gigabyte). Binary units (GiB),
 * like the budget the user sets and the recommendation.
 */
export function formatBytes(bytes) {
  if (bytes == null) return '—'
  const gb = bytes / 1024 ** 3
  if (gb >= 1) return `${gb.toFixed(1)} GB`
  return `${Math.round(bytes / 1024 ** 2)} MB`
}

/**
 * The "Memory by task" rows (GET /api/maintenance `usage`): each kind of
 * work with its average, usual peak and highest, and how much its usual
 * peak is above Downtify's idle average (`extra`, null when unknown).
 */
export function memoryUsageRows(usage) {
  const rows = Array.isArray(usage) ? usage : []
  const idle = rows.find((row) => row.key === 'idle')
  const base = idle && idle.average != null ? idle.average : null
  return rows.map((row) => {
    const job = row.key.startsWith('job:')
    const top = row.peak != null ? row.peak : row.highest
    return {
      ...row,
      job,
      label: job ? row.title || row.key.slice(4) : null,
      extra:
        base != null && row.key !== 'idle' && top != null
          ? Math.max(0, top - base)
          : null,
    }
  })
}

// The answers of start routes that wait in line live in waiting.js (no
// sign-in state there, so download and settings models can use them);
// they are re-exported here, and a waiting answer refreshes this view.
export {
  applyUnlessWaiting,
  isWaiting,
  notifyWaiting,
  sendInChunks,
  startedBody,
  waitingText,
} from '/src/model/waiting'
onWaiting(() => load())

// Readings can overlap (the timer's and one after a change): an older
// one that answers late must not replace a newer one.
let asked = 0
let shown = 0

async function load() {
  const turn = ++asked
  loading.value = true
  try {
    const res = await API.maintenance()
    if (turn < shown) return
    shown = turn
    view.value = res.data
    failed.value = false
  } catch {
    if (turn > shown) failed.value = true
  } finally {
    loading.value = false
  }
}

async function start(kind) {
  const res = await API.startMaintenance(kind)
  await load()
  return res
}

async function remove(runId) {
  try {
    await API.removeMaintenanceRun(runId)
  } finally {
    // Also when it was refused (it started meanwhile): show the line as
    // it is now.
    await load()
  }
}

/** Put a waiting run at `position` in line (1 = next), then read again. */
async function moveRun(runId, position) {
  try {
    await API.moveMaintenanceRun(runId, position)
  } finally {
    // Also after a 404 (it started or was removed meanwhile): show the
    // line as it is now.
    await load()
  }
}

/** Stop the job a running run started, then read again. */
async function stopRun(runId) {
  try {
    await API.stopMaintenanceRun(runId)
  } finally {
    await load()
  }
}

/** Pause or resume the queue, then read again. */
async function setPaused(paused) {
  await API.pauseMaintenance(paused)
  await load()
}

/** Turn Focus mode on or off, then read again, also when refused. */
async function setFocus(on) {
  try {
    const res = await API.setMaintenanceFocus(on)
    // A reading asked for before this answer may still say the old state.
    shown = ++asked
    if (view.value) view.value = { ...view.value, focus: res.data }
  } finally {
    await load()
  }
}

let users = 0
let pageUsers = 0
let timer = null
let watching = false

function stopTimer() {
  clearTimeout(timer)
  timer = null
}

function schedule() {
  stopTimer()
  if (!users || !useAuth().isAdmin.value) return
  timer = setTimeout(
    async () => {
      if (useAuth().isAdmin.value) await load()
      schedule()
    },
    pageUsers ? PAGE_MS : BADGE_MS
  )
}

function kick() {
  stopTimer()
  if (!users || !useAuth().isAdmin.value) return
  load()
  schedule()
}

/**
 * `fast`: the page itself, which reads every 3 s while it is mounted.
 * Everything else (the nav) reads every 30 s while an admin is in.
 */
export function useMaintenance({ fast = false } = {}) {
  if (getCurrentInstance()) {
    onMounted(() => {
      users += 1
      if (fast) pageUsers += 1
      if (!watching) {
        watching = true
        // Its own scope, so no one component's unmount stops it.
        effectScope(true).run(() => watch(useAuth().isAdmin, kick))
      }
      if (fast || !view.value) kick()
      else schedule()
    })
    onUnmounted(() => {
      users -= 1
      if (fast) pageUsers -= 1
      if (!users) stopTimer()
      else schedule()
    })
  }
  return {
    view,
    loading,
    failed,
    load,
    start,
    remove,
    moveRun,
    stopRun,
    setPaused,
    setFocus,
    badge,
  }
}
