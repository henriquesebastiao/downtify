// Deezer's global "what's trending" chart, for the Charts page - or, since
// Deezer closed its public API, Apple Music's for the browser's country.
import { ref, watch } from 'vue'
import { libraryOnly } from '/src/model/musicPolicy'

import API from '/src/model/api'
import { browserCountry } from '/src/lib/country'

const tracks = ref([])
const albums = ref([])
const artists = ref([])
const playlists = ref([])
// The country of Apple Music's chart ('US'); '' for Deezer's global one.
const country = ref('')
const loading = ref(false)
const error = ref('')
let loaded = false
let serial = 0
watch(libraryOnly, () => {
  serial += 1
  loaded = false
  tracks.value = []
  albums.value = []
  artists.value = []
  playlists.value = []
  loading.value = false
  error.value = ''
})

async function load({ force = false } = {}) {
  if (loaded && !force) return
  const mine = ++serial
  loading.value = true
  error.value = ''
  try {
    const res = await API.getChart(browserCountry())
    if (mine !== serial) return
    tracks.value = res.data?.tracks || []
    albums.value = res.data?.albums || []
    artists.value = res.data?.artists || []
    playlists.value = res.data?.playlists || []
    country.value =
      res.data?.source === 'applemusic' ? res.data.country || '' : ''
    loaded = true
  } catch (err) {
    if (mine !== serial) return
    error.value = err?.response?.data?.detail || err?.message || ''
  } finally {
    if (mine === serial) loading.value = false
  }
}

export function useCharts() {
  return { tracks, albums, artists, playlists, country, loading, error, load }
}
