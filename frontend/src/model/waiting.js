// What the app does with a start route's 202 `{waiting, position}`: the
// job waits its turn behind other library jobs on the Maintenance page.
// Kept apart from model/maintenance.js (which needs the sign-in state),
// so any model can use it.
import { t } from '/src/i18n'
import { useUi } from '/src/model/ui'

const listeners = new Set()

/** Call `fn` after each waiting answer was said (the Maintenance view). */
export function onWaiting(fn) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

/** A 202 `{waiting: true, ...}` from a job's start route. */
export function isWaiting(res) {
  return res?.status === 202 && Boolean(res?.data?.waiting)
}

/**
 * What a waiting answer says: "Queued: runs after <title>", or its place
 * in line when the answer doesn't name the job ahead.
 */
export function waitingText(data, translate = t) {
  return data?.ahead_title
    ? translate('maintenance.queuedAfter', { title: data.ahead_title })
    : translate('maintenance.waitingToast', { n: data?.position })
}

/**
 * When a start route answered "waiting in line", say so once and return
 * true: the body is not the job's state, so the caller must not use it.
 */
export function notifyWaiting(res) {
  if (!isWaiting(res)) return false
  useUi().toast(waitingText(res.data), {
    action: {
      label: t('maintenance.open'),
      run: () =>
        import('/src/router').then((m) => m.default.push('/maintenance')),
    },
    timeout: 8000,
  })
  for (const fn of listeners) fn()
  return true
}

/**
 * Use a start route's answer as the job's state, unless it says the job
 * is waiting in line (then: one toast, `apply` is not called).
 * Returns true when the answer was applied.
 */
export function applyUnlessWaiting(res, apply) {
  if (notifyWaiting(res)) return false
  apply(res.data)
  return true
}

/**
 * A start route's body, or null when it says the job is waiting in line
 * (then that is said once, as by `notifyWaiting`): a waiting body is
 * never the job's state.
 */
export function startedBody(res) {
  return notifyWaiting(res) ? null : res?.data
}

/**
 * Send `files` in chunks; if any chunk was kept in line, say so once
 * for the whole click rather than once per chunk. Returns every chunk's
 * answer, in order.
 */
export async function sendInChunks(files, size, send) {
  let waiting = null
  const answers = []
  for (let i = 0; i < files.length; i += size) {
    const res = await send(files.slice(i, i + size))
    answers.push(res)
    if (isWaiting(res)) waiting = res
  }
  if (waiting) notifyWaiting(waiting)
  return answers
}
