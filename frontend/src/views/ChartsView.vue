<template>
  <div
    class="mx-auto flex max-w-[1680px] flex-col gap-6 px-4 pt-6 sm:px-6 md:pt-8 lg:px-10"
  >
    <PageHeader :title="t('charts.title')" :subtitle="subtitle" />

    <UiTabs v-if="hasData" :items="tabs" :model-value="tab" />
    <div
      v-else-if="chart.loading.value"
      class="flex gap-7 border-b border-line pb-3"
      aria-hidden="true"
    >
      <UiSkeleton v-for="n in 4" :key="n" class="h-3 w-16" />
    </div>

    <Transition name="reveal">
      <div
        v-if="chart.loading.value && !hasData"
        class="flex flex-col gap-8"
        aria-busy="true"
      >
        <UiSkeletonRows :count="6" action />
        <div
          class="grid grid-cols-2 gap-x-5 gap-y-7 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 2xl:grid-cols-6"
        >
          <div v-for="n in 6" :key="n" class="flex flex-col gap-2.5">
            <UiSkeleton class="aspect-square w-full !rounded-cover" />
            <UiSkeleton class="h-3.5 w-2/3" />
            <UiSkeleton class="h-3 w-1/3" />
          </div>
        </div>
      </div>

      <UiEmpty
        v-else-if="chart.error.value && !hasData"
        icon="alert"
        :title="t('charts.failed')"
        :body="chart.error.value"
      >
        <UiButton icon="refresh" @click="chart.load({ force: true })">{{
          t('common.retry')
        }}</UiButton>
      </UiEmpty>

      <UiEmpty
        v-else-if="!hasData"
        icon="trending"
        :title="t('charts.empty')"
      />

      <div v-else-if="tab === 'tracks'">
        <UiEmpty
          v-if="!chart.tracks.value.length"
          icon="music"
          :title="t('charts.empty')"
        />
        <TrackDownPlayList
          v-else
          :songs="chart.tracks.value"
          :queue="trackQueue"
          :collection-name="t('charts.title')"
          selectable
          :toolbar-mode="TOOLBAR_LAZY"
        />
      </div>

      <div v-else>
        <UiEmpty
          v-if="!activeReleases.length"
          icon="trending"
          :title="t('charts.empty')"
        />
        <div
          v-else
          class="grid grid-cols-2 gap-x-5 gap-y-7 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 2xl:grid-cols-6"
        >
          <ChartTile
            v-for="(item, i) in activeReleases"
            :key="`${tab}:${item.album_id || item.artist_id || item.playlist_id}`"
            :item="item"
            :kind="RELEASE_KIND[tab]"
            :rank="i + 1"
          />
        </div>
      </div>
    </Transition>
  </div>
</template>

<script setup>
import { computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useLocalStorage } from '@vueuse/core'
import ChartTile from '/src/components/charts/ChartTile.vue'
import PageHeader from '/src/components/library/PageHeader.vue'
import TrackDownPlayList, {
  TOOLBAR_LAZY,
} from '/src/components/library/TrackDownPlayList.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiEmpty from '/src/components/ui/UiEmpty.vue'
import UiSkeleton from '/src/components/ui/UiSkeleton.vue'
import UiTabs from '/src/components/ui/UiTabs.vue'
import UiSkeletonRows from '/src/components/ui/UiSkeletonRows.vue'
import { useCharts } from '/src/model/charts'
import { useLibrary } from '/src/model/library'
import { countryName } from '/src/lib/country'
import { playableQueue } from '/src/lib/topSongs'
import { useI18n } from '/src/i18n'

const { t, locale } = useI18n()
const route = useRoute()
const router = useRouter()
const chart = useCharts()
const library = useLibrary()

// Deezer's chart, or Apple Music's for one country since Deezer closed its
// public API.
const subtitle = computed(() =>
  chart.country.value
    ? t('charts.subtitleApple', {
        country: countryName(chart.country.value, locale.value),
      })
    : t('charts.subtitle')
)

const TABS = ['tracks', 'albums', 'artists', 'playlists']
const RELEASE_KIND = {
  albums: 'album',
  artists: 'artist',
  playlists: 'playlist',
}
const lastTab = useLocalStorage('downtify-charts-tab', 'tracks')
const tab = computed(() => {
  const requested = String(route.params.tab || '')
  return TABS.includes(requested) ? requested : lastTab.value
})
watch(tab, (value) => (lastTab.value = value), { immediate: true })
if (!route.params.tab) {
  router.replace({ name: 'Charts', params: { tab: tab.value } })
}

const hasData = computed(
  () =>
    chart.tracks.value.length ||
    chart.albums.value.length ||
    chart.artists.value.length ||
    chart.playlists.value.length
)

const tabs = computed(() => [
  {
    id: 'tracks',
    label: t('library.tracks'),
    count: chart.tracks.value.length,
    to: { name: 'Charts', params: { tab: 'tracks' } },
  },
  {
    id: 'albums',
    label: t('library.albums'),
    count: chart.albums.value.length,
    to: { name: 'Charts', params: { tab: 'albums' } },
  },
  {
    id: 'artists',
    label: t('library.artists'),
    count: chart.artists.value.length,
    to: { name: 'Charts', params: { tab: 'artists' } },
  },
  {
    id: 'playlists',
    label: t('library.playlists'),
    count: chart.playlists.value.length,
    to: { name: 'Charts', params: { tab: 'playlists' } },
  },
])

// The library tracks a chart track's play button queues once it has
// been downloaded - the chart's own order, downloaded songs only.
const trackQueue = computed(() =>
  playableQueue(chart.tracks.value, library.findTrack)
)

const activeReleases = computed(() => {
  if (tab.value === 'albums') return chart.albums.value
  if (tab.value === 'artists') return chart.artists.value
  if (tab.value === 'playlists') return chart.playlists.value
  return []
})

chart.load()
</script>
