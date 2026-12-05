// "Upgrade YouTube downloads" (downtify/upgrade/youtube_upgrade.py):
// files that really came from YouTube (about 128–160 kbps whatever their
// label says), replaced by real Soulseek copies, automatically. Pure, so
// it's unit-testable; the page is views/YoutubeUpgradeView.vue and the
// Queue page's banner components/queue/YoutubeUpgradeBanner.vue.

/** Why a file couldn't be upgraded (it stays as its YouTube copy): each
 * has a label and a hint (youtubeUpgrade.reasons.<r> /
 * youtubeUpgrade.hints.<r>). */
export const REASONS = new Set([
  'no_results',
  'no_match',
  'weak_match',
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

/** Reasons trying again can't fix: "Try again all" leaves them
 * (youtube_store.NO_RETRY_REASONS). */
export const NO_RETRY = new Set(['no_tags', 'not_better'])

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
  'failed',
])

/** The i18n key for a refused request (Start, Stop…). */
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

/** What the Queue page says about the YouTube upgrade, from its status
 * (GET /api/library/youtube-upgrade): `running` (working through the
 * songs, or `waiting` for the downloads to finish) with how many are
 * `left` of the `total` found and the `current` song; `nightly` when it
 * isn't running but runs each night; null when there's nothing to say. */
export function queueBanner(status) {
  if (!status) return null
  const counts = status.counts || {}
  if (status.running) {
    return {
      kind: 'running',
      waiting: Boolean(status.waiting_for_downloads),
      left: Number(counts.waiting) || 0,
      total: foundCount(counts),
      current: status.current ? fileName(status.current) : '',
    }
  }
  if (status.nightly) return { kind: 'nightly' }
  return null
}

/** A library path's file name ("Artist/Album/Song.mp3" → "Song.mp3"). */
export function fileName(path) {
  return (
    String(path || '')
      .replace(/\\/g, '/')
      .split('/')
      .pop() || ''
  )
}
