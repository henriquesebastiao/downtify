// A song the server won't download, on purpose: its code stands where a
// failure's message would (`message` of a queue job, `error` of a watch's
// failing song). See DownloadPolicyBlocked in downtify/downloads/policy.py.
const BLOCK_TEXT = new Map([
  // An admin stopped it, or its attempt budget ran out.
  ['download_excluded', 'downloadPolicy.blocked'],
  // It is in the music trash, or was until its time there ran out.
  ['library_trash_excluded', 'trash.downloadBlocked'],
  // The same recording is downloading already: not excluded at all.
  ['download_already_active', 'downloadPolicy.alreadyActive'],
])

/** The refusal code in a queue message or a saved error, or ''. Before
 * the queue knew these codes, a refused download was saved as
 * `Error: <code>`. */
export function blockReason(text) {
  const code = String(text || '')
    .trim()
    .replace(/^Error:\s*/, '')
  return BLOCK_TEXT.has(code) ? code : ''
}

/** What to show for a refusal code, or '' for any other text. */
export function blockText(text, t) {
  const code = blockReason(text)
  return code ? t(BLOCK_TEXT.get(code)) : ''
}
