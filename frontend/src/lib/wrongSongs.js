// What the Wrong songs section shows about a suspect
// (downtify/upgrade/wrong_songs.py): its reasons, notes and why a
// replacement found nothing, as locale keys.

// Surest first, as the server sorts them.
export const REASONS = [
  'clean',
  'other_recording',
  'title_word',
  'length',
  'maybe_clean',
]
export const NOTES = ['acoustid_same', 'replaced_still_suspect']
export const WHYS = [
  'slskd_off',
  'no_slskd_copy',
  'youtube_paused',
  'no_youtube_match',
  'same_audio_again',
  'replace_failed',
  'missing',
  'failed',
]

export const reasonKey = (reason) =>
  `wrongSongs.reasons.${REASONS.includes(reason) ? reason : 'length'}`
export const noteKey = (note) => `wrongSongs.notes.${note}`
export const whyKey = (why) =>
  `wrongSongs.why.${WHYS.includes(why) ? why : 'failed'}`

/** The reasons that are sure ("Maybe clean" is shown apart, muted). */
export const sureReasons = (reasons) =>
  (reasons || []).filter((reason) => reason !== 'maybe_clean')

function clock(seconds) {
  const total = Math.round(Number(seconds) || 0)
  const minutes = Math.floor(total / 60)
  return `${minutes}:${String(total % 60).padStart(2, '0')}`
}

/** Both lengths, when the length is one of the reasons. */
export function lengthLine(row) {
  if (!row?.reasons?.includes('length')) return null
  return { file: clock(row.file_seconds), song: clock(row.reference_seconds) }
}

/** The first-run message: before any check, until it is dismissed. */
export function introVisible(status, dismissed) {
  if (!status || dismissed || status.ever_checked) return false
  return status.check?.state !== 'running'
}
