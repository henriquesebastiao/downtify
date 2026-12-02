// Shared "Still missing" list for the Queue view: the tab's count and
// the list itself read the same request.
import { ref } from 'vue'
import API from '/src/model/api'

const songs = ref([])
const loaded = ref(false)
const loading = ref(false)
let timer = null

async function refresh() {
  loading.value = true
  try {
    const { data } = await API.getStillMissing()
    songs.value = Array.isArray(data?.songs) ? data.songs : []
    loaded.value = true
  } catch {
    // Keep the last list: a failed read isn't "nothing missing".
  } finally {
    loading.value = false
  }
}

// Downloads finish in bursts: read once things settle.
function refreshSoon(ms = 2000) {
  clearTimeout(timer)
  timer = setTimeout(() => refresh().catch(() => {}), ms)
}

export function useStillMissing() {
  return { songs, loaded, loading, refresh, refreshSoon }
}
