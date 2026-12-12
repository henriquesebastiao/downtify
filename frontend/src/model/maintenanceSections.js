import { reactive } from 'vue'

// Which Maintenance sections are unfolded. A per-browser convenience, so it
// lives in localStorage; without it every section starts closed. The queue
// board is always shown and never folds.
export const SECTION_IDS = [
  'queue',
  'memory',
  'library-upgrade',
  'youtube-upgrade',
  'low-bitrate',
]

const STORE_KEY = 'downtify.maintenance.open'

function read() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORE_KEY) || '{}')
    return saved && typeof saved === 'object' ? saved : {}
  } catch {
    return {}
  }
}

const state = reactive({})
for (const [id, value] of Object.entries(read())) {
  if (SECTION_IDS.includes(id)) state[id] = Boolean(value)
}

// Runs that already opened a section this page load (not saved), so a
// section the user closed stays closed while the same run goes on. A
// queue run shows first as `run:<id>` and then under its task's key, so
// it is known by its run id when it has one.
const opened = new Set()
const runKey = (run) => (run.run_id ? `run:${run.run_id}` : run.key)

export function isOpen(id) {
  if (id === 'queue') return true
  return Boolean(state[id])
}

export function setOpen(id, open) {
  if (id === 'queue' || !SECTION_IDS.includes(id)) return
  state[id] = Boolean(open)
  try {
    localStorage.setItem(
      STORE_KEY,
      JSON.stringify({ ...read(), [id]: state[id] })
    )
  } catch {
    // Storage blocked: the section just won't remember it.
  }
}

export function openFromHash(hash) {
  const id = String(hash || '').replace(/^#/, '')
  if (!SECTION_IDS.includes(id)) return null
  if (id !== 'queue') setOpen(id, true)
  return id
}

export function autoOpen(runs) {
  for (const run of runs || []) {
    const key = run && runKey(run)
    if (!key || opened.has(key)) continue
    opened.add(key)
    if (SECTION_IDS.includes(run.section)) setOpen(run.section, true)
  }
}

/**
 * What a section's header says, from GET /api/maintenance: its running
 * job ({state:'running', percent|null}, or state 'paused' when it is
 * paused by hand and only holds its turn), else its first waiting job
 * ({state:'waiting', position}), else its count ({state:'count', count}).
 * Null when there's nothing to say (an unknown count is never "0").
 */
export function sectionStatus(view, id) {
  const running = (view?.running || []).find((run) => run.section === id)
  if (running) {
    const percent = running.total
      ? Math.min(100, Math.round((100 * running.done) / running.total))
      : null
    return { state: running.paused ? 'paused' : 'running', percent }
  }
  const waiting = (view?.waiting || [])
    .filter((run) => run.section === id)
    .sort((a, b) => a.position - b.position)[0]
  if (waiting) return { state: 'waiting', position: waiting.position }
  const count = view?.sections?.[id]?.count
  if (typeof count === 'number') return { state: 'count', count }
  return null
}
