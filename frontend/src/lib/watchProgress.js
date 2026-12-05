// The Monitor page's progress rings (GET /api/monitor/progress): per watch,
// its songs in the library (green), still to try (yellow) and failing (red).
// See downtify/monitor/watch_progress.py.

/** The ring's parts, in the order they are drawn from the top. */
export const RING_PARTS = [
  { key: 'done', tone: 'text-accent', label: 'watchProgress.done' },
  { key: 'to_go', tone: 'text-warn', label: 'watchProgress.toGo' },
  { key: 'failed', tone: 'text-danger', label: 'watchProgress.failed' },
]

/** `Map(watch id -> progress row)` from a progress response. */
export function progressById(data) {
  return new Map((data?.watches || []).map((row) => [row.id, row]))
}

/**
 * The share of `part` downloaded, as a whole percent - rounded down, so a
 * watch shows 100 only when nothing is left. `null` with nothing to count.
 */
export function percentDone(part) {
  const total = Number(part?.total) || 0
  if (!total) return null
  return Math.floor(((Number(part.done) || 0) / total) * 100)
}

/**
 * The arcs of a ring of `circumference`: `{key, tone, length, offset}` for
 * each non-empty part, `offset` being where it starts (SVG
 * stroke-dashoffset, counted back from the top).
 */
export function ringArcs(part, circumference) {
  const total = Number(part?.total) || 0
  if (!total) return []
  const arcs = []
  let start = 0
  for (const { key, tone } of RING_PARTS) {
    const value = Number(part[key]) || 0
    if (!value) continue
    const length = (value / total) * circumference
    arcs.push({ key, tone, length, offset: -start })
    start += length
  }
  return arcs
}

/**
 * One word for where a watch stands: `empty` (nothing counted yet),
 * `complete`, `failing` (only failures left), or `going`.
 */
export function progressState(part) {
  const total = Number(part?.total) || 0
  if (!total) return 'empty'
  if (part.done >= total) return 'complete'
  if (!part.to_go) return 'failing'
  return 'going'
}
