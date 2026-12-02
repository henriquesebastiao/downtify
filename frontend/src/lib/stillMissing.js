// The Queue's "Still missing" list (GET /api/queue/missing): what to do
// to try its songs again. Pure, so it's unit-testable.

/**
 * How to try *songs* again: the queue jobs to retry (their saved song)
 * and the watches to check (each once, however many of its songs are
 * listed). A song already downloading again is left alone.
 */
export function retryPlan(songs) {
  const jobs = []
  const watchIds = new Set()
  for (const song of songs || []) {
    if (song.retrying) continue
    if (song.song) jobs.push(song.song)
    for (const watch of song.watches || []) watchIds.add(watch.id)
  }
  return { jobs, watchIds: [...watchIds] }
}
