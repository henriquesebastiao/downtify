// "Upgrade YouTube downloads" (downtify/upgrade/youtube_upgrade.py):
// files that really came from YouTube (about 128–160 kbps whatever their
// label says), replaced by real Soulseek copies. Pure, so it's
// unit-testable; the page is views/YoutubeUpgradeView.vue.

/** Why a file couldn't be upgraded: each has a label and a hint
 * (youtubeUpgrade.reasons.<r> / youtubeUpgrade.hints.<r>). */
export const REASONS = new Set([
  'no_results',
  'no_match',
  'low_confidence',
  'quality_filtered',
  'not_better',
  'search_failed',
  'no_tags',
  'transfer_failed',
  'tag_mismatch',
  'length_mismatch',
  'unreadable',
  'copy_is_transcode',
  'rejected',
  'trash_off',
  'trash_refused',
  'merge_refused',
  'target_exists',
  'write_failed',
  'dedupe_missing',
  'dedupe_invalid',
  'dedupe_replacement_pending',
  'failed',
])

/** Reasons a settings change can't fix: "Try again all" leaves them
 * (youtube_store.NO_RETRY_REASONS). */
export const NO_RETRY = new Set(['no_tags', 'not_better', 'rejected'])

const known = (reason) => (REASONS.has(reason) ? reason : 'failed')

/** The i18n key naming a reason (unknown ones read as "failed"). */
export function reasonLabel(reason) {
  return `youtubeUpgrade.reasons.${known(reason)}`
}

/** The i18n key of a reason's hint: what may help, often an slskd
 * setting, or that nothing in the settings will. */
export function reasonHint(reason) {
  return `youtubeUpgrade.hints.${known(reason)}`
}

/** Whether "Try again all" covers a reason. */
export function canRetry(reason) {
  return !NO_RETRY.has(reason)
}

/** The reason groups to show: those Try again can help first, then the
 * rest; most files first, then by name. Empty groups are left out. */
export function sortReasons(list) {
  return (list || [])
    .filter((item) => item && item.count > 0)
    .slice()
    .sort(
      (a, b) =>
        Number(!canRetry(a.reason)) - Number(!canRetry(b.reason)) ||
        b.count - a.count ||
        String(a.reason).localeCompare(String(b.reason))
    )
}

const STOPS = new Set(['unreachable', 'offline', 'not_configured'])

/** The i18n key for why a run stopped by itself (slskd couldn't be used). */
export function stopKey(reason) {
  return `youtubeUpgrade.stopped.${STOPS.has(reason) ? reason : 'unreachable'}`
}

const ERRORS = new Set([
  'slskd_off',
  'trash_off',
  'library_only',
  'not_ready',
  'not_in_review',
  'failed',
])

/** The i18n key for a refused request (Start, Accept…). */
export function errorKey(code) {
  return `youtubeUpgrade.errors.${ERRORS.has(code) ? code : 'failed'}`
}

/** Files found to upgrade: every state but "fine" (checked, real quality). */
export function foundCount(counts) {
  return Object.entries(counts || {})
    .filter(([status]) => status !== 'fine')
    .reduce((sum, [, n]) => sum + (Number(n) || 0), 0)
}

/** Whether files with no known source are being checked right now. */
export function analysingNow(status) {
  const a = status?.analysing
  return Boolean(status?.running && a && a.total > 0 && a.done < a.total)
}

/** The i18n key for why a file waits for review. */
export function reviewKey(reason) {
  return `youtubeUpgrade.review.${reason === 'unsure' ? 'unsure' : 'weak_match'}`
}

/** What a review offers: the Soulseek copy, as the page shows it; null
 * when the row has none. */
export function reviewCandidate(row) {
  const c = row?.review?.candidate
  if (!c) return null
  const filename = String(c.filename || '').replace(/\\/g, '/')
  const name = filename.split('/').pop() || ''
  const dot = name.lastIndexOf('.')
  return {
    name,
    format: dot > 0 ? name.slice(dot + 1).toLowerCase() : '',
    bitrate: Number(c.bitRate || c.bitrate || 0),
    vbr: Boolean(c.isVariableBitRate),
    size: Number(c.size || 0),
    username: String(c.username || ''),
    score: Number(c.match_score || 0),
  }
}
