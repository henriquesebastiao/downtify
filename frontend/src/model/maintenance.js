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
import { useUi } from '/src/model/ui'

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

/** A 202 `{waiting: true, ...}` from a job's start route. */
export function isWaiting(res) {
  return res?.status === 202 && Boolean(res?.data?.waiting)
}

/**
 * When a start route answered "waiting in line", say so once and return
 * true: the body is not the job's state, so the caller must not use it.
 */
export function notifyWaiting(res) {
  if (!isWaiting(res)) return false
  const position = res.data.position
  useUi().toast(t('maintenance.waitingToast', { n: position }), {
    action: {
      label: t('maintenance.open'),
      run: () =>
        import('/src/router').then((m) => m.default.push('/maintenance')),
    },
    timeout: 8000,
  })
  load()
  return true
}

/**
 * Use a start route's answer as the job's state, unless it says the job
 * is waiting in line (then: one toast, `apply` is not called).
 * Returns true when the answer was applied.
 */
export function applyUnlessWaiting(res, apply) {
  if (notifyWaiting(res)) return false
  apply(res.data)
  return true
}

/**
 * Send `files` in chunks; if any chunk was kept in line, say so once
 * for the whole click rather than once per chunk.
 */
export async function sendInChunks(files, size, send) {
  let waiting = null
  for (let i = 0; i < files.length; i += size) {
    const res = await send(files.slice(i, i + size))
    if (isWaiting(res)) waiting = res
  }
  if (waiting) notifyWaiting(waiting)
}

async function load() {
  loading.value = true
  try {
    const res = await API.maintenance()
    view.value = res.data
    failed.value = false
  } catch {
    failed.value = true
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
  await API.removeMaintenanceRun(runId)
  await load()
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
  return { view, loading, failed, load, start, remove, badge }
}
