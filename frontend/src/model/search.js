// Free-text search across YouTube Music songs, albums, artists and music
// videos.
import { ref, watch } from 'vue'
import { libraryOnly } from '/src/model/musicPolicy'

import API from '/src/model/api'
import { useAccount } from '/src/model/account'

const query = ref('')
const songs = ref([])
const albums = ref([])
const artists = ref([])
const videos = ref([])
const loading = ref(false)
const error = ref('')
let serial = 0
watch(libraryOnly, () => {
  serial += 1
  query.value = ''
  songs.value = []
  albums.value = []
  artists.value = []
  videos.value = []
  loading.value = false
  error.value = ''
})

async function searchFor(text) {
  const term = String(text || '').trim()
  query.value = term
  if (!term) {
    songs.value = []
    albums.value = []
    artists.value = []
    videos.value = []
    return
  }
  const mine = ++serial
  loading.value = true
  error.value = ''
  // The signed-in user's own choice (Settings > General).
  const withAlbums = useAccount().searchAlbums.value !== false
  // Albums, artists and videos are extras: their failure never hides
  // songs. Library-only mode has no music videos to offer.
  const [songRes, albumRes, artistRes, videoRes] = await Promise.allSettled([
    API.search(term),
    withAlbums ? API.searchAlbums(term) : Promise.resolve({ data: [] }),
    API.searchArtists(term),
    libraryOnly.value
      ? Promise.resolve({ data: [] })
      : API.searchMusicVideos(term),
  ])
  if (mine !== serial) return
  if (songRes.status === 'fulfilled') {
    songs.value = songRes.value.data || []
  } else {
    songs.value = []
    error.value =
      songRes.reason?.response?.data?.detail || songRes.reason?.message || ''
  }
  albums.value =
    albumRes.status === 'fulfilled' ? albumRes.value.data || [] : []
  artists.value =
    artistRes.status === 'fulfilled' ? artistRes.value.data || [] : []
  videos.value =
    videoRes.status === 'fulfilled' ? videoRes.value.data || [] : []
  loading.value = false
}

export function useSearch() {
  return { query, songs, albums, artists, videos, loading, error, searchFor }
}
