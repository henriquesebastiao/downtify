// The Soulseek half of "Replace audio" (downtify/upgrade/soulseek_pick.py):
// one search per track, run by the server and read here until it's done.
import { computed, onScopeDispose, ref } from 'vue'
import API from '/src/model/api'

/** How often a running search is read (ms). */
export const POLL_MS = 2000

const NOTHING = { state: 'none', query: '', files: [], error: '' }

export function useSoulseekSearch() {
  // Whether slskd is on and set up: the dialog offers Soulseek only then.
  const available = ref(false)
  const found = ref(NOTHING)
  let file = ''
  let timer = null

  const searching = computed(() => found.value.state === 'searching')

  function wait() {
    clearTimeout(timer)
    timer = searching.value ? setTimeout(read, POLL_MS) : null
  }

  function show(asked, data) {
    // The dialog moved on to another track, or closed.
    if (asked !== file) return
    available.value = data.available !== false
    found.value = { ...NOTHING, ...data }
    wait()
  }

  async function read() {
    const asked = file
    if (!asked) return
    try {
      const { data } = await API.getSoulseekFiles(asked)
      show(asked, data)
    } catch {
      // A missed look is tried again; the first one failing just means
      // Soulseek isn't offered.
      if (asked === file) wait()
    }
  }

  /** Follow the track `path`: is Soulseek there, and what did it find? */
  function open(path) {
    close()
    file = path
    return read()
  }

  async function search(query = '') {
    const asked = file
    if (!asked) return
    found.value = { ...NOTHING, state: 'searching', query }
    try {
      const { data } = await API.searchSoulseekFiles(asked, query)
      show(asked, data)
    } catch (err) {
      if (asked !== file) return
      found.value = {
        ...NOTHING,
        state: 'error',
        query,
        error: 'failed',
        detail: err?.response?.data?.detail || '',
      }
    }
  }

  /** The dialog closed: a search nobody waits for any more ends. */
  function close() {
    clearTimeout(timer)
    if (file && searching.value) API.stopSoulseekSearch(file).catch(() => {})
    file = ''
    available.value = false
    found.value = NOTHING
  }

  onScopeDispose(close)

  return { available, found, searching, open, search, close }
}
