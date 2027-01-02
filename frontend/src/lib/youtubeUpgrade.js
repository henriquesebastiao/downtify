// "Upgrade YouTube downloads" (downtify/upgrade/youtube_upgrade.py):
// files that really came from YouTube (about 128–160 kbps whatever their
// label says), replaced by real Soulseek copies, automatically. Pure, so
// it's unit-testable; the page is its Maintenance section
// (components/maintenance/sections/YoutubeUpgradeSection.vue) and the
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

const STOPS = new Set(['unreachable', 'offline', 'not_configured', 'busy'])

/** The i18n key for why a run stopped by itself (slskd couldn't be used). */
export function stopKey(reason) {
  return `youtubeUpgrade.stopped.${STOPS.has(reason) ? reason : 'unreachable'}`
}

const ERRORS = new Set([
  'slskd_off',
  'trash_off',
  'library_only',
  'not_ready',
  'bad_date',
  'nothing_to_recheck',
  'recheck_running',
  'failed',
])

/** The i18n key for a refused request (Start, Stop…). */
export function errorKey(code) {
  return `youtubeUpgrade.errors.${ERRORS.has(code) ? code : 'failed'}`
}

/** The reasons that mean "no slskd copy was good enough": the ones a
 * Recheck looks at again (youtube_store.NO_COPY_REASONS). */
export const NO_COPY_REASONS = new Set([
  'no_results',
  'no_match',
  'weak_match',
  'low_confidence',
  'quality_filtered',
  'not_better',
  'copy_is_transcode',
  'tag_mismatch',
  'length_mismatch',
  'unreadable',
])

const FORMAT_NAMES = { mp3: 'MP3', m4a: 'M4A', ogg: 'OGG', opus: 'Opus' }
const UNKNOWN = '—'

function when(text, locale) {
  const date = new Date(text)
  if (!text || Number.isNaN(date.getTime())) return UNKNOWN
  try {
    return new Intl.DateTimeFormat(locale || undefined, {
      dateStyle: 'medium',
    }).format(date)
  } catch {
    return date.toLocaleDateString()
  }
}

const part = (value) =>
  value === undefined || value === null || value === '' ? UNKNOWN : value

/** What a song's row says about its last try with no slskd copy: when,
 * and the rules it was judged by (`row.settings`, an object or null);
 * a value the rules don't have reads as "—". `t` is the translate
 * function, `locale` the date's language. */
export function triedWith(row, t, locale) {
  const date = when(row?.tried_at, locale)
  const rules = row?.settings
  if (!rules || typeof rules !== 'object') {
    return t('youtubeUpgrade.triedNoSettings', { date })
  }
  const formats = Array.isArray(rules.formats)
    ? rules.formats.map((f) => FORMAT_NAMES[f] || String(f).toUpperCase())
    : []
  return t('youtubeUpgrade.tried', {
    date,
    formats: formats.length ? formats.join(', ') : UNKNOWN,
    kbps: part(rules.min_kbps),
    seconds: part(rules.length_seconds),
    percent: part(rules.length_percent),
    mix: part(rules.mix_percent),
  })
}

/** The UTC instant (ISO text) of local midnight at the start of a date
 * field's `YYYY-MM-DD`: "before 10 December" is where the user is.
 * '' when the text isn't a real date. */
export function beforeInstant(dateText) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(dateText || ''))
  if (!match) return ''
  const [year, month, day] = match.slice(1).map(Number)
  const local = new Date(year, month - 1, day)
  // A date that rolled over (31 February) isn't one.
  if (
    local.getFullYear() !== year ||
    local.getMonth() !== month - 1 ||
    local.getDate() !== day
  ) {
    return ''
  }
  // Years under 100 are mapped to 19xx by the constructor.
  local.setFullYear(year)
  return Number.isNaN(local.getTime()) ? '' : local.toISOString()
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

/** The i18n key for why a run waits before its next song: the download
 * queue is paused, or its downloads are still going; '' when it doesn't. */
export function waitKey(status) {
  if (!status?.running || !status.waiting_for_downloads) return ''
  return status.downloads_paused
    ? 'youtubeUpgrade.queuePaused'
    : 'youtubeUpgrade.waitingForDownloads'
}

/** What the Queue page says about the YouTube upgrade, from its status
 * (GET /api/library/youtube-upgrade): `running` with how many are `left`
 * of the `total` that can still be upgraded (gone songs don't count),
 * the `current` song and `wait` (waitKey: paused queue or busy
 * downloads); `nightly` when it isn't running but runs each night; null
 * when there's nothing to say. */
export function queueBanner(status) {
  if (!status) return null
  const counts = status.counts || {}
  if (status.running) {
    return {
      kind: 'running',
      wait: waitKey(status),
      left: Number(counts.waiting) || 0,
      total: foundCount(counts) - (Number(counts.missing) || 0),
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
