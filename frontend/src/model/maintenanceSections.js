import { reactive } from 'vue'

// Which Maintenance sections are unfolded. A per-browser convenience, so it
// lives in localStorage; without it every section starts closed. The queue
// board is always shown and never folds.
// Every section, in page order. The page, the sidebar sub-entries and the
// phone chips all read this list; `subEntry: false` keeps a section out of
// the sidebar and the chips (the memory panel has no job to jump to).
export const SECTIONS = [
  { id: 'queue', labelKey: 'maintenance.boardTitle', subEntry: true },
  { id: 'memory', labelKey: 'maintenance.memoryTitle', subEntry: false },
  { id: 'library-upgrade', labelKey: 'upgrade.title', subEntry: true },
  { id: 'youtube-upgrade', labelKey: 'youtubeUpgrade.title', subEntry: true },
  { id: 'wrong-songs', labelKey: 'wrongSongs.title', subEntry: true },
  { id: 'low-bitrate', labelKey: 'lowBitrate.title', subEntry: true },
  { id: 'doctor', labelKey: 'doctor.title', subEntry: true },
  { id: 'loudness', labelKey: 'maintenance.sectionLoudness', subEntry: true },
  { id: 'ratings', labelKey: 'maintenance.sectionRatings', subEntry: true },
  {
    id: 'artist-pictures',
    labelKey: 'maintenance.sectionArtistPictures',
    subEntry: true,
  },
  { id: 'ai-helper', labelKey: 'maintenance.sectionAiHelper', subEntry: true },
]
export const SECTION_IDS = SECTIONS.map((section) => section.id)

/** The ids of sections that have a running or waiting job (the nav dots). */
export function busySectionIds(view) {
  const busy = new Set()
  for (const run of [...(view?.running || []), ...(view?.waiting || [])]) {
    if (run?.section) busy.add(run.section)
  }
  return busy
}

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
    // A fix asked for by hand (an AI helper apply queues one per song)
    // doesn't reopen a section the user closed.
    if (!key || run.hand_fix || opened.has(key)) continue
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
