// Queue list layout: row estimates for the window virtualizer.
// Compact queued/done rows are a 40px tile + py-2 + 8px gap.

export const QUEUE_ROW_GAP = 8

/** Estimated row height including the gap below it. */
export function queueRowEstimate(state) {
  if (state === 'failed') return 220
  if (state === 'active') return 104
  return 56 + QUEUE_ROW_GAP
}

/**
 * Key the virtualizer by song, the same key Vue uses for the row.
 * Keyed by position, a song that moves (it fails, finishes, or the
 * All tab re-sorts) hands its slot to another row: the virtualizer
 * stops watching one of the two, and that row keeps a stale height
 * and overlaps the next one, even after a window resize.
 */
export function queueRowKey(items, index) {
  return items[index]?.key ?? index
}
