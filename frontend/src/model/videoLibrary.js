// The Library's Videos tab (issue #680): the saved music videos, where
// each was left off, and what the theater plays.
import { computed, ref } from 'vue'
import { useLocalStorage } from '@vueuse/core'
import API from '/src/model/api'
import {
  continueWatching,
  rememberPlace,
  sortVideos,
} from '/src/lib/videoLibrary'

const videos = ref([])
const loaded = ref(false)
const loading = ref(false)
const error = ref('')
let stale = true
let pending = null

/** Where each video was left: {file: {t, d, at}} (this browser only). */
const places = useLocalStorage('downtify-video-places', {})

/** What the theater plays: files in order, and the one playing. */
const queue = ref([])

async function load({ force = false } = {}) {
  if (pending) return pending
  if (!force && !stale && loaded.value) return videos.value
  loading.value = true
  error.value = ''
  pending = API.getMusicVideos()
    .then(({ data }) => {
      videos.value = data?.videos || []
      loaded.value = true
      stale = false
      return videos.value
    })
    .catch((err) => {
      error.value = err?.response?.data?.detail || err?.message || 'error'
      return videos.value
    })
    .finally(() => {
      loading.value = false
      pending = null
    })
  return pending
}

/** A video was saved or deleted: the next visit asks again. */
function invalidate() {
  stale = true
}

function remember(file, time, length) {
  places.value = rememberPlace(places.value, file, time, length)
}

const byFile = computed(
  () => new Map(videos.value.map((video) => [video.file, video]))
)

export function useVideoLibrary() {
  return {
    videos,
    loaded,
    loading,
    error,
    places,
    queue,
    byFile,
    recent: computed(() => sortVideos(videos.value, 'added')),
    continueWatching: computed(() =>
      continueWatching(videos.value, places.value)
    ),
    load,
    invalidate,
    remember,
  }
}
