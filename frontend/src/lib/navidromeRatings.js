import { computed, ref } from 'vue'

import API from '/src/model/api'
import { useUi } from '/src/model/ui'
import { startedBody } from '/src/model/waiting'
import { currentLocale, t } from '/src/i18n'

const FAST_MS = 1500
const SLOW_MS = 15000

function formatDate(iso) {
  try {
    return new Date(iso).toLocaleString(currentLocale.value)
  } catch {
    return iso
  }
}

function failureText(failed) {
  const code = failed?.error?.code
  const message = failed?.error?.message || ''
  if (code === 'deezer_unreachable') return t('settings.ratingsFailedDeezer')
  if (code === 'deezer_closed') return t('settings.ratingsFailedDeezerClosed')
  if (code === 'youtube_music_unreachable') {
    return t('settings.ratingsFailedYouTubeMusic')
  }
  if (code === 'navidrome_failed') {
    return t('settings.ratingsFailedNavidrome', { message })
  }
  return t('settings.ratingsFailed', { message })
}

function sourceName(source) {
  return t(
    source === 'youtube_music'
      ? 'settings.ratingsSourceYoutube_music'
      : 'settings.ratingsSourceDeezer'
  )
}

// Plays run into the billions, so they are shortened ("830M"); Deezer's
// popularity is shown in full.
function numberFormat(source) {
  if (source !== 'youtube_music') return (n) => Number(n).toLocaleString()
  const compact = new Intl.NumberFormat(currentLocale.value, {
    notation: 'compact',
  })
  return (n) => compact.format(Number(n))
}

// What the settings page shows for a ratings status: the job in
// progress, the last finished run, the next scheduled run and, after a
// preview, the songs it would change.
export function describeRatings({ job, last, nextRunAt }, now = Date.now()) {
  const running = job?.state === 'running'
  const progress = job?.progress || { done: 0, total: 0, step: '' }
  // A result from before there was a choice came from Deezer.
  const source = last?.result?.source || 'deezer'
  const view = {
    running,
    source,
    sourceName: sourceName(source),
    numberHeading: t(
      source === 'youtube_music'
        ? 'settings.ratingsColPlays'
        : 'settings.ratingsColRank'
    ),
    formatNumber: numberFormat(source),
    percent: progress.total ? (progress.done / progress.total) * 100 : 0,
    indeterminate: progress.step !== 'rating' || !progress.total,
    progressText: '',
    lastError: '',
    lastText: t('settings.ratingsNever'),
    nextText: '',
    changes: [],
    changesTruncated: false,
    unmatched: [],
    unmatchedCount: 0,
  }
  if (running) {
    view.progressText =
      progress.step !== 'rating'
        ? t('settings.ratingsReading')
        : t('settings.ratingsProgress', {
            done: progress.done.toLocaleString(),
            total: progress.total.toLocaleString(),
          })
  }
  if (last?.state === 'failed') {
    view.lastError = failureText(last)
  } else if (last) {
    const result = last.result || {}
    const text = t(
      last.preview ? 'settings.ratingsLastPreview' : 'settings.ratingsLast',
      {
        when: formatDate(last.finished_at),
        rated: (result.rated ?? 0).toLocaleString(),
        skipped: (result.skipped ?? 0).toLocaleString(),
        notFound: (result.not_found ?? 0).toLocaleString(),
        source: view.sourceName,
      }
    )
    view.lastText =
      last.state === 'stopped'
        ? `${text} · ${t('settings.ratingsStopped')}`
        : text
  }
  // Only a finished preview has changes worth listing.
  if (last?.preview && last.result) {
    view.changes = last.result.changes || []
    // The server keeps the first 500 songs of a long preview.
    view.changesTruncated = (last.result.rated ?? 0) > view.changes.length
    view.unmatched = last.result.unmatched || []
    view.unmatchedCount = last.result.not_found ?? view.unmatched.length
  }
  // Nothing starts while a run is going, so no next run is promised.
  const when = nextRunAt && !running ? new Date(nextRunAt).getTime() : NaN
  if (!Number.isNaN(when)) {
    // The server sends the Unix epoch when nothing has run yet, and a
    // past time while it waits for its hourly check.
    view.nextText =
      when <= now
        ? t('settings.ratingsNextSoon')
        : t('settings.ratingsNext', { when: formatDate(nextRunAt) })
  }
  return view
}

function runErrorText(err) {
  const detail = err?.response?.data?.detail
  if (detail?.code === 'navidrome_not_configured') {
    return t('settings.ratingsNotConfigured')
  }
  if (detail?.code === 'ratings_busy') return t('settings.ratingsBusy')
  if (typeof detail === 'string' && detail) return detail
  return t('settings.ratingsFailed', { message: err?.message || '' })
}

// Polls the ratings job (fast while one runs) and starts or stops it.
// `getOptions` is read when a run starts, never changed.
export function useNavidromeRatings(getOptions) {
  const job = ref(null)
  const last = ref(null)
  const nextRunAt = ref(null)
  const runError = ref('')
  // True while the start request is in flight: both buttons wait.
  const starting = ref(false)
  let timer = null
  let gone = false

  const view = computed(() =>
    describeRatings({
      job: job.value,
      last: last.value,
      nextRunAt: nextRunAt.value,
    })
  )

  async function refresh() {
    clearTimeout(timer)
    try {
      const { data } = await API.navidromeRatingsStatus()
      job.value = data.job || null
      last.value = data.last || null
      nextRunAt.value = data.next_run_at || null
    } catch {
      // The next poll tries again.
    }
    if (!gone) {
      timer = setTimeout(
        refresh,
        job.value?.state === 'running' ? FAST_MS : SLOW_MS
      )
    }
  }

  async function start(preview) {
    if (starting.value) return
    starting.value = true
    runError.value = ''
    try {
      // A run that waits its turn behind other library jobs (202) is
      // said once; its body is not the job.
      const data = startedBody(
        await API.navidromeRatingsRun({
          preview,
          ...getOptions(),
        })
      )
      if (data?.state) job.value = data
    } catch (err) {
      runError.value = runErrorText(err)
    } finally {
      starting.value = false
    }
    await refresh()
  }

  async function stop() {
    try {
      await API.navidromeRatingsCancel()
    } catch {
      // Looking again shows what really happened.
    }
    await refresh()
  }

  function dispose() {
    gone = true
    clearTimeout(timer)
  }

  return { view, runError, starting, refresh, start, stop, dispose }
}

// The grading a run uses (grading_for in navidrome_ratings.py): YouTube
// Music has no worldwide one, so it compares with the artist instead.
export function shownGrading({ source, grading }) {
  return source === 'youtube_music' && grading === 'absolute'
    ? 'artist'
    : grading
}

// A real run from YouTube Music over songs that have stars replaces the
// ones set by hand too, so it is asked first.
export function needsConfirm(options, preview) {
  return !preview && options.source === 'youtube_music' && !options.skip_rated
}

// Whether a real run with these options may start: asks when it would
// replace the stars set by hand.
export async function confirmRun(options) {
  if (!needsConfirm(options, false)) return true
  return Boolean(
    await useUi().confirm({
      title: t('settings.ratingsConfirmTitle'),
      body: t('settings.ratingsConfirmBody'),
      confirmLabel: t('settings.ratingsConfirmRun'),
    })
  )
}

// The choices of the "Popularity from" (`source`), "Repeat" (`repeat`)
// or "Grading" (`grading`) option, labelled in the page's language.
const RATING_CHOICES = {
  repeat: ['off', 'daily', 'weekly', 'monthly'],
  grading: ['absolute', 'artist', 'album'],
  source: ['deezer', 'youtube_music'],
}
export function ratingChoices(option, t, source = 'deezer') {
  const prefix = option[0].toUpperCase() + option.slice(1)
  const values = (RATING_CHOICES[option] || []).filter(
    (value) => value !== 'absolute' || source !== 'youtube_music'
  )
  return values.map((value) => ({
    value,
    label: t(
      `settings.ratings${prefix}${value[0].toUpperCase()}${value.slice(1)}`
    ),
  }))
}
