<template>
  <div class="flex flex-col gap-8">
    <Transition name="reveal" mode="out-in">
      <!-- Loading: a banner and a grid shaped like what is coming -->
      <div
        v-if="!videoLibrary.loaded.value && !videoLibrary.error.value"
        key="loading"
        class="flex flex-col gap-8"
        aria-busy="true"
        :aria-label="t('videos.loading')"
      >
        <UiSkeleton class="min-h-[260px] !rounded-panel sm:min-h-[340px]" />
        <div :class="GRID">
          <div v-for="n in 8" :key="n" class="flex flex-col gap-2.5">
            <UiSkeleton class="aspect-video !rounded-cover" />
            <UiSkeleton class="h-4 w-3/4" />
            <UiSkeleton class="h-3 w-1/2" />
          </div>
        </div>
      </div>

      <UiEmpty
        v-else-if="videoLibrary.error.value && !videos.length"
        key="error"
        icon="alert"
        :title="t('videos.loadFailed')"
        :body="videoLibrary.error.value"
      >
        <UiButton icon="refresh" @click="videoLibrary.load({ force: true })">{{
          t('common.retry')
        }}</UiButton>
      </UiEmpty>

      <UiEmpty
        v-else-if="!videos.length"
        key="empty"
        icon="film"
        :title="t('videos.emptyTitle')"
        :body="t('videos.emptyBody')"
      >
        <UiButton variant="primary" icon="search" @click="ui.focusSearch()">{{
          t('videos.emptySearch')
        }}</UiButton>
        <UiButton
          v-if="auth.isAdmin.value"
          variant="ghost"
          icon="settings"
          :to="{ name: 'Settings', params: { section: 'files' } }"
          >{{ t('videos.emptySettings') }}</UiButton
        >
      </UiEmpty>

      <div v-else key="content" class="flex flex-col gap-8">
        <VideoHero
          v-if="!filter && featured"
          :video="featured"
          :place="places[featured.file]"
          :eyebrow="t('videos.latest')"
          @play="open(featured, sorted)"
          @shuffle="playShuffled"
        />

        <VideoShelf
          v-if="!filter && carryOn.length"
          :title="t('videos.continueWatching')"
          :videos="carryOn"
          :places="places"
          @play="open($event, carryOn)"
        />

        <section class="flex flex-col gap-4">
          <div class="flex flex-wrap items-center gap-2">
            <h2 class="text-display mr-auto text-xl font-semibold">
              {{ t('videos.all') }}
              <span class="tabular ml-1 text-base font-medium text-muted">{{
                visible.length
              }}</span>
            </h2>
            <label
              class="flex h-10 min-w-0 flex-1 basis-56 items-center gap-2.5 rounded-control border border-line-2 bg-surface px-3 focus-within:border-accent sm:max-w-xs"
            >
              <AppIcon name="filter" :size="16" class="text-faint" />
              <span class="sr-only">{{ t('videos.filter') }}</span>
              <input
                v-model="filter"
                type="search"
                :placeholder="t('videos.filter')"
                class="h-full min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-faint"
              />
            </label>
            <UiSelect
              v-model="sortKey"
              :options="sortOptions"
              :label="t('library.sortBy')"
              icon="sort"
            />
          </div>

          <UiEmpty
            v-if="!visible.length"
            icon="filter"
            :title="t('library.noMatches')"
            :body="t('library.noMatchesHint')"
          >
            <UiButton variant="ghost" @click="filter = ''">{{
              t('library.clearFilters')
            }}</UiButton>
          </UiEmpty>

          <!-- By artist: one heading each, Jellyfin-style -->
          <template v-else-if="sortKey === 'artist'">
            <section
              v-for="group in groups"
              :key="group.artist"
              class="flex flex-col gap-3"
            >
              <h3 class="flex items-baseline gap-2 text-base font-semibold">
                <RouterLink
                  v-if="group.artist"
                  :to="{ name: 'Artist', query: { name: group.artist } }"
                  class="hover:underline"
                  >{{ group.artist }}</RouterLink
                >
                <span v-else>{{ t('videos.unknownArtist') }}</span>
                <span class="tabular text-[13px] font-medium text-muted">{{
                  group.videos.length
                }}</span>
              </h3>
              <div :class="GRID">
                <VideoTile
                  v-for="video in group.videos"
                  :key="video.file"
                  :video="video"
                  :place="places[video.file]"
                  @play="open(video, visible)"
                />
              </div>
            </section>
          </template>

          <div v-else :class="GRID">
            <VideoTile
              v-for="video in visible"
              :key="video.file"
              :video="video"
              :place="places[video.file]"
              @play="open(video, visible)"
            />
          </div>
        </section>
      </div>
    </Transition>

    <VideoTheater
      :video="watching"
      :queue="theaterQueue"
      @select="switchTo"
      @close="closeTheater"
    />
  </div>
</template>

<script setup>
// Library → Videos (issue #680): every saved music video, to watch like
// in Plex or Jellyfin — the latest as a banner, the ones left halfway,
// then all of them. The video playing is in the address (`?watch=`), so
// Back closes the theater and a link opens it again.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useLocalStorage } from '@vueuse/core'
import AppIcon from '../../ui/AppIcon.vue'
import UiButton from '../../ui/UiButton.vue'
import UiEmpty from '../../ui/UiEmpty.vue'
import UiSelect from '../../ui/UiSelect.vue'
import UiSkeleton from '../../ui/UiSkeleton.vue'
import VideoHero from './VideoHero.vue'
import VideoShelf from './VideoShelf.vue'
import VideoTheater from './VideoTheater.vue'
import VideoTile from './VideoTile.vue'
import {
  filterVideos,
  groupByArtist,
  shuffled,
  sortVideos,
} from '/src/lib/videoLibrary'
import { useAuth } from '/src/model/auth'
import { useUi } from '/src/model/ui'
import { useVideoLibrary } from '/src/model/videoLibrary'
import { useI18n } from '/src/i18n'

const GRID =
  'grid grid-cols-1 gap-x-5 gap-y-7 min-[480px]:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const auth = useAuth()
const ui = useUi()
const videoLibrary = useVideoLibrary()

const filter = ref('')
const sortKey = useLocalStorage('downtify-videos-sort', 'added')
const sortOptions = computed(() => [
  { value: 'added', label: t('library.sortRecent') },
  { value: 'title', label: t('library.sortName') },
  { value: 'artist', label: t('library.sortArtist') },
])

const videos = computed(() => videoLibrary.videos.value)
const places = computed(() => videoLibrary.places.value)
const sorted = computed(() => sortVideos(videos.value, sortKey.value))
const visible = computed(() => filterVideos(sorted.value, filter.value))
const groups = computed(() => groupByArtist(visible.value))
const featured = computed(() => videoLibrary.recent.value[0] || null)
const carryOn = computed(() => videoLibrary.continueWatching.value)

// ── The theater ─────────────────────────────────────────────────────

const theaterQueue = ref([])
const watching = computed(() => {
  const file = String(route.query.watch || '')
  return file ? videoLibrary.byFile.value.get(file) || null : null
})
// Opened from this page (so Back returns here) or straight from a link.
let pushed = false

function withWatch(file) {
  const query = { ...route.query }
  if (file) query.watch = file
  else delete query.watch
  return { ...route, query }
}

function open(video, list) {
  theaterQueue.value = list?.length ? [...list] : [...sorted.value]
  if (watching.value) {
    router.replace(withWatch(video.file))
    return
  }
  pushed = true
  router.push(withWatch(video.file))
}

function playShuffled() {
  const list = shuffled(videos.value)
  if (list.length) open(list[0], list)
}

function switchTo(video) {
  router.replace(withWatch(video.file))
}

function closeTheater() {
  if (pushed) {
    pushed = false
    router.back()
  } else {
    router.replace(withWatch(''))
  }
}

// A link straight to a video plays through the whole list.
watch(watching, (video) => {
  if (!video) pushed = false
  else if (!theaterQueue.value.some((item) => item.file === video.file)) {
    theaterQueue.value = [...sorted.value]
  }
})

onMounted(() => {
  // What is known shows at once; a fresh list follows.
  videoLibrary.load({ force: videoLibrary.loaded.value })
})
</script>
