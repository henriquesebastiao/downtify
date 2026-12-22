// "Sounds like this": whether AudioMuse-AI is connected (Settings > Apps),
// so song menus only offer the mix when it can be made.
import { ref } from 'vue'
import API from '/src/model/api'

/** How long the answer is kept: menus open often, settings change rarely. */
const FRESH_MS = 30000

const ready = ref(false)
let checked = 0
let loading = null

async function refresh() {
  if (loading) return loading
  if (Date.now() - checked < FRESH_MS) return
  loading = (async () => {
    try {
      const { data } = await API.soundsLikeStatus()
      ready.value = data?.ready === true
    } catch {
      ready.value = false
    } finally {
      checked = Date.now()
      loading = null
    }
  })()
  return loading
}

export function useSoundsLike() {
  refresh()
  return { ready, refresh }
}

/** The settings were saved: ask again now, not when the answer is old. */
export function recheckSoundsLike() {
  checked = 0
  return refresh()
}

/** Why a mix couldn't be made, as a key under `soundsLike.error.`. */
const CODES = new Set([
  'not_set_up',
  'not_analysed',
  'not_ready',
  'setup_required',
  'bad_token',
  'timeout',
  'unreachable',
])

export function mixErrorKey(error) {
  const code = error?.response?.data?.detail?.code
  return `soundsLike.error.${CODES.has(code) ? code : 'failed'}`
}
