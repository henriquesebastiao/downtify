import { ref } from 'vue'
import API from '/src/model/api'

// The Wrong songs section's data: the runs, one list at a time, and the
// admin's decisions (downtify/web/routes/wrong_songs.py).
export const PAGE = 50

export function useWrongSongs() {
  const status = ref(null)
  const rows = ref([])
  const counts = ref({})
  const tab = ref('review')
  const loading = ref(false)

  async function load() {
    const res = await API.wrongSongsStatus()
    status.value = res.data
    if (res.data?.counts) counts.value = res.data.counts
    return res.data
  }

  async function loadRows(which = tab.value, offset = 0) {
    tab.value = which
    loading.value = true
    try {
      const res = await API.wrongSongsRows(which, offset, PAGE)
      rows.value =
        offset > 0 ? [...rows.value, ...res.data.rows] : res.data.rows
      counts.value = res.data.counts
    } finally {
      loading.value = false
    }
  }

  async function decide(file, decision) {
    const res = await API.wrongSongsDecide(file, decision)
    rows.value = rows.value.filter((row) => row.file !== file)
    counts.value = res.data.counts
    return res.data.row
  }

  async function run(call) {
    const res = await call()
    await load()
    return res
  }

  return {
    status,
    rows,
    counts,
    tab,
    loading,
    load,
    loadRows,
    decide,
    check: () => run(() => API.wrongSongsCheck()),
    listen: () => run(() => API.wrongSongsListen()),
    replace: (files = null) => run(() => API.wrongSongsReplace(files)),
    stop: (which) => run(() => API.wrongSongsStop(which)),
  }
}
