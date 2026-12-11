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

// Run keys that already opened a section this page load (not saved), so a
// section the user closed stays closed while the same run goes on.
const opened = new Set()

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
    if (!run || !run.key || opened.has(run.key)) continue
    opened.add(run.key)
    if (SECTION_IDS.includes(run.section)) setOpen(run.section, true)
  }
}
