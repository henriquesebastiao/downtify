<template>
  <div
    class="mx-auto flex max-w-[1680px] flex-col gap-6 px-4 pt-6 sm:px-6 md:pt-8 lg:px-10"
  >
    <PageHeader :title="t('library.title')" :subtitle="summary">
      <ExternalPlaylistImport v-if="tab === 'playlists'" />
      <UiButton
        v-if="auth.isAdmin.value && library.trackCount.value"
        variant="ghost"
        icon="wand"
        :to="{ name: 'Maintenance', hash: '#library-upgrade' }"
      >
        <span class="max-sm:sr-only">{{ t('library.upgrade') }}</span>
      </UiButton>
      <UiButton
        v-if="auth.isAdmin.value"
        variant="ghost"
        icon="hard-drive"
        :to="{ name: 'Storage' }"
      >
        <span class="max-sm:sr-only">{{ t('library.storage') }}</span>
      </UiButton>
      <UiButton
        v-if="auth.isAdmin.value && trashCapability.canManage.value"
        variant="ghost"
        icon="trash"
        :to="{ name: 'Trash' }"
      >
        <span class="max-sm:sr-only">{{ t('trash.title') }}</span>
      </UiButton>
      <UiButton
        variant="ghost"
        icon="refresh"
        :loading="
          tab === 'videos' ? videoLibrary.loading.value : library.loading.value
        "
        @click="
          tab === 'videos'
            ? videoLibrary.load({ force: true })
            : library.load({ force: true })
        "
      >
        <span class="max-sm:sr-only">{{ t('common.refresh') }}</span>
      </UiButton>
    </PageHeader>

    <UiTabs :items="tabs" :model-value="tab" />

    <!-- Videos: a page of its own (posters, banner, theater) -->
    <VideoLibrary v-if="tab === 'videos'" />

    <template v-else>
      <div class="flex flex-wrap items-center gap-2">
        <label
          class="flex h-10 min-w-0 flex-1 basis-56 items-center gap-2.5 rounded-control border border-line-2 bg-surface px-3 focus-within:border-accent sm:max-w-xs"
        >
          <AppIcon name="filter" :size="16" class="text-faint" />
          <span class="sr-only">{{ t('library.filterPlaceholder') }}</span>
          <input
            v-model="filter"
            type="search"
            :placeholder="t('library.filterPlaceholder')"
            class="h-full min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-faint"
          />
        </label>
        <UiChips
          v-if="tab === 'tracks' && formatChips.length > 2"
          v-model="format"
          :items="formatChips"
          class="max-w-full"
        />
        <div class="ml-auto flex items-center gap-2">
          <UiButton
            v-if="tab === 'playlists'"
            variant="primary"
            icon="plus"
            @click="playlistActions.openCreate()"
          >
            {{ t('playlists.create') }}
          </UiButton>
          <UiSelect
            v-if="tab !== 'tracks'"
            v-model="sortKey"
            :options="sortOptions"
            :label="t('library.sortBy')"
            icon="sort"
          />
          <UiSegmented
            v-if="tab !== 'tracks'"
            v-model="view"
            :options="[
              { value: 'grid', icon: 'grid', label: t('library.viewGrid') },
              { value: 'list', icon: 'list', label: t('library.viewList') },
            ]"
          />
        </div>
      </div>

      <!-- Loading: rows for the song list and the list view, tiles else -->
      <div
        v-if="pageState === 'loading' && (tab === 'tracks' || view === 'list')"
        class="flex flex-col gap-4"
        aria-busy="true"
      >
        <div v-if="tab === 'tracks'" class="flex items-center gap-2">
          <UiSkeleton class="h-10 w-28" />
          <UiSkeleton class="h-10 w-28" />
        </div>
        <UiSkeletonRows
          :count="10"
          :cover="tab === 'tracks' ? 'size-10' : 'size-12'"
          :round="tab === 'artists'"
          :row-class="tab === 'tracks' ? 'h-14 px-3' : 'h-[72px] px-3'"
        />
      </div>
      <div
        v-else-if="pageState === 'loading'"
        class="grid grid-cols-2 gap-x-5 gap-y-7 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-6"
        aria-busy="true"
      >
        <div v-for="n in 12" :key="n" class="flex flex-col gap-2.5">
          <UiSkeleton
            class="aspect-square"
            :class="tab === 'artists' ? '!rounded-full' : '!rounded-cover'"
          />
          <UiSkeleton
            class="h-4 w-3/4"
            :class="tab === 'artists' ? 'mx-auto' : ''"
          />
          <UiSkeleton
            class="h-3 w-1/2"
            :class="tab === 'artists' ? 'mx-auto' : ''"
          />
        </div>
      </div>

      <UiEmpty
        v-else-if="pageState === 'failed'"
        icon="alert"
        :title="t('library.loadFailed')"
        :body="t('library.loadFailedHint')"
      >
        <UiButton icon="refresh" @click="library.load({ force: true })">
          {{ t('common.retry') }}
        </UiButton>
      </UiEmpty>

      <UiEmpty
        v-else-if="pageState === 'empty'"
        icon="library"
        :title="t('library.emptyTitle')"
        :body="t('library.emptyBody')"
      >
        <UiButton variant="primary" icon="search" @click="ui.focusSearch()">
          {{ t('library.emptyAction') }}
        </UiButton>
      </UiEmpty>

      <UiEmpty
        v-else-if="pageState === 'no-matches'"
        icon="filter"
        :title="t('library.noMatches')"
        :body="t('library.noMatchesHint')"
      >
        <UiButton variant="ghost" @click="clearFilters">{{
          t('library.clearFilters')
        }}</UiButton>
      </UiEmpty>

      <!-- Tracks -->
      <template v-else-if="tab === 'tracks'">
        <SelectionBar
          :count="selected.size"
          :total="items.length"
          :zipping="zipping"
          :can-hide="auth.isAdmin.value && selectionPlan.hide.length > 0"
          :can-show="auth.isAdmin.value && selectionPlan.show.length > 0"
          @select-all="selected = new Set(items.map((track) => track.file))"
          @clear="selected = new Set()"
          @play="actions.play(selectedTracks, 0, libraryContext)"
          @enqueue="actions.enqueue(selectedTracks)"
          @zip="zipSelected"
          @delete="deleteSelected"
          @hide-from-users="visibility.change('hide', selectionPlan.hide)"
          @show-to-users="visibility.change('show', selectionPlan.show)"
          @add-to-playlist="playlistActions.openCreate(selectedTracks)"
        />
        <div class="flex flex-wrap items-center gap-2">
          <UiButton
            variant="primary"
            icon="play"
            :loading="starting === 'play'"
            @click="playAll('play')"
          >
            {{ t('actions.playAll') }}
          </UiButton>
          <UiButton
            variant="secondary"
            icon="shuffle"
            :loading="starting === 'shuffle'"
            @click="playAll('shuffle')"
          >
            {{ t('actions.shuffle') }}
          </UiButton>
          <TrackSortSelect v-model="trackSort" class="ml-auto" />
          <span class="tabular text-[13px] text-muted">
            {{ t('common.tracks', { count: listedCount }) }}
          </span>
        </div>
        <TrackList
          v-model:selected="selected"
          v-model:sort="trackSort"
          :tracks="items"
          :context="libraryContext"
        />
      </template>

      <!-- Albums / artists / playlists: grid (only the rows on screen) -->
      <VirtualGrid
        v-else-if="view === 'grid'"
        :key="`grid-${tab}`"
        :items="items"
      >
        <template #default="{ item }">
          <MediaTile v-bind="tileProps(item)" @play="playItem(item)">
            <template v-if="adminMenu(item).length" #overlay>
              <UiMenu :items="adminMenu(item)" :label="t('common.more')">
                <template #trigger>
                  <button
                    type="button"
                    class="flex size-9 items-center justify-center rounded-full bg-black/55 text-white backdrop-blur transition-colors hover:bg-black/75"
                    :aria-label="t('common.more')"
                  >
                    <AppIcon name="more" :size="18" />
                  </button>
                </template>
              </UiMenu>
            </template>
            <template
              v-if="tab === 'playlists' && item.batch?.missing_count"
              #badge
            >
              <span
                class="absolute right-2.5 bottom-2.5 rounded-full bg-black/60 px-2 py-0.5 text-[11px] font-semibold text-warn backdrop-blur"
              >
                {{
                  t('playlists.missingShort', {
                    count: item.batch.missing_count,
                  })
                }}
              </span>
            </template>
          </MediaTile>
        </template>
      </VirtualGrid>

      <!-- Albums / artists / playlists: list (only the rows on screen) -->
      <div v-else class="-mx-3">
        <VirtualGrid
          :key="`list-${tab}`"
          :items="items"
          layout="list"
          :row-height="72"
        >
          <template #default="{ item }">
            <MediaRow
              v-bind="tileProps(item)"
              :aside="asideFor(item)"
              @play="playItem(item)"
            >
              <template v-if="tab === 'playlists'" #meta>
                <PlaylistStatus :playlist="item" class="w-56" />
              </template>
              <template
                v-if="tab === 'playlists' || adminMenu(item).length"
                #actions
              >
                <UiMenu
                  :items="
                    tab === 'playlists' ? playlistMenu(item) : adminMenu(item)
                  "
                  :label="t('common.more')"
                  size="sm"
                />
              </template>
            </MediaRow>
          </template>
        </VirtualGrid>
      </div>

      <!-- Links saved to stream, then other people's playlists: never
           mixed into the user's own -->
      <template v-if="tab === 'playlists' && library.loaded.value">
        <SavedLinks :filter="filter" />
        <SharedPlaylists
          :title="t('sharing.sharedWithMe')"
          :hint="t('sharing.sharedWithMeHint')"
          :items="sharedItems"
          @play="playItem"
        />
        <SharedPlaylists
          v-if="account.showPublicPlaylists.value || followedItems.length"
          :title="t('sharing.publicPlaylists')"
          :hint="t('sharing.publicPlaylistsHint')"
          :items="publicItems"
          collapsible
          storage-key="downtify-public-playlists-open"
          :searching="Boolean(filter.trim())"
          @play="playItem"
        />
      </template>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useLocalStorage } from '@vueuse/core'
import AppIcon from '/src/components/ui/AppIcon.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiChips from '/src/components/ui/UiChips.vue'
import UiEmpty from '/src/components/ui/UiEmpty.vue'
import UiMenu from '/src/components/ui/UiMenu.vue'
import UiSegmented from '/src/components/ui/UiSegmented.vue'
import UiSelect from '/src/components/ui/UiSelect.vue'
import UiSkeleton from '/src/components/ui/UiSkeleton.vue'
import UiSkeletonRows from '/src/components/ui/UiSkeletonRows.vue'
import UiTabs from '/src/components/ui/UiTabs.vue'
import MediaRow from '/src/components/library/MediaRow.vue'
import MediaTile from '/src/components/library/MediaTile.vue'
import VirtualGrid from '/src/components/library/VirtualGrid.vue'
import PageHeader from '/src/components/library/PageHeader.vue'
import ExternalPlaylistImport from '/src/components/library/ExternalPlaylistImport.vue'
import { lazyComponent } from '/src/components/ui/lazy'
import PlaylistStatus from '/src/components/library/PlaylistStatus.vue'
import SelectionBar from '/src/components/library/SelectionBar.vue'
import SavedLinks from '/src/components/library/SavedLinks.vue'
import SharedPlaylists from '/src/components/library/SharedPlaylists.vue'
import TrackList from '/src/components/library/TrackList.vue'
import TrackSortSelect from '/src/components/library/TrackSortSelect.vue'
import API from '/src/model/api'
import { useAccount } from '/src/model/account'
import { useAuth } from '/src/model/auth'
import { useVideoLibrary } from '/src/model/videoLibrary'
import { useLibrary } from '/src/model/library'
import { usePlayer } from '/src/model/player'
import { useTrackActions } from '/src/model/trackActions'
import { usePlaylistActions } from '/src/model/playlistActions'
import { openOnHold, useTrackDropTarget } from '/src/model/trackDrag'
import { useUi } from '/src/model/ui'
import { useVisibility } from '/src/model/visibility'
import {
  albumKey,
  artistKey,
  filterItems,
  itemTrackCount,
  sortItems,
} from '/src/lib/library'
import { artistPhotoSource } from '/src/lib/artistPhotoProxy'
import { libraryPageState, startsWithNewest } from '/src/lib/libraryPage'
import { selectionChanges } from '/src/lib/visibility'
import { formatBytes, splitLength } from '/src/lib/format'
import { useTrashCapability } from '/src/lib/trash'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const library = useLibrary()
const player = usePlayer()
const actions = useTrackActions()
const trashCapability = useTrashCapability()
const playlistActions = usePlaylistActions()
const drop = useTrackDropTarget()
const ui = useUi()
const auth = useAuth()
const account = useAccount()
const visibility = useVisibility()

const TABS = ['albums', 'artists', 'playlists', 'tracks', 'videos']
// Only visits to the Videos tab load it.
const VideoLibrary = lazyComponent(
  () => import('/src/components/library/videos/VideoLibrary.vue')
)
const videoLibrary = useVideoLibrary()
const lastTab = useLocalStorage('downtify-library-tab', 'albums')
const tab = computed(() => {
  const requested = String(route.params.tab || '')
  return TABS.includes(requested) ? requested : lastTab.value
})
watch(tab, (value) => (lastTab.value = value), { immediate: true })
if (!route.params.tab) {
  router.replace({ name: 'Library', params: { tab: tab.value } })
}

function loadTab(current) {
  if (current === 'tracks') {
    library.ensureTracks({ newestFirst: newestOnTop.value })
  } else if (current === 'albums') library.ensureAlbums()
  else if (current === 'artists') library.ensureArtists()
}

onMounted(() => loadTab(tab.value))
watch(tab, (value) => loadTab(value))

const catalogReady = computed(() => {
  if (tab.value === 'tracks') {
    return library.tracksComplete.value || showingNewest.value
  }
  if (tab.value === 'albums') {
    return library.albumsComplete.value || library.tracksComplete.value
  }
  if (tab.value === 'artists') {
    return library.artistsComplete.value || library.tracksComplete.value
  }
  return library.loaded.value
})

// Artist photos saved via the artist page's picker (see artist_profile.py)
// - fetched once per visit to the artists tab so tiles use the real photo
// instead of a track's cover when one has been picked. Falls back to
// today's behaviour (a track cover) for any artist without one.
const artistPhotos = ref({})
// Whether the lookup above has answered - until it has, an artist might
// still turn out to have a saved photo, so no proxy request is made yet.
const artistPhotosLoaded = ref(false)
watch(
  // Re-fires when the tab switches to artists, and again once the
  // library finishes loading if it hadn't yet (e.g. a direct page load
  // on this tab, where artists.value starts out empty).
  () => [tab.value, library.artists.value.length],
  async ([currentTab]) => {
    if (currentTab !== 'artists') return
    const names = library.artists.value.map((artist) => artist.name)
    if (!names.length) return
    try {
      const res = await API.getArtistArtBulk(names)
      artistPhotos.value = res.data || {}
    } catch {
      artistPhotos.value = {}
    }
    artistPhotosLoaded.value = true
  },
  { immediate: true }
)

// An artist's picture on the artists tab: their saved photo when there is
// one; otherwise the display-only photo from the backend's proxy (see
// lib/artistPhotoProxy.js), with the track's own cover behind it for an
// artist the proxy has no photo for. Only this tab - the search page's
// artists come with their own picture and never go through here.
function artistCover(item) {
  return artistPhotoSource(
    item.name,
    artistPhotos.value[item.name],
    artistPhotosLoaded.value,
    item.cover
  )
}

const views = useLocalStorage('downtify-library-views', {
  albums: 'grid',
  artists: 'grid',
  playlists: 'grid',
})
const view = computed({
  get: () => views.value[tab.value] || 'grid',
  set: (value) => (views.value = { ...views.value, [tab.value]: value }),
})

const sorts = useLocalStorage('downtify-library-sorts', {
  albums: 'added',
  artists: 'title',
  playlists: 'added',
})
const sortKey = computed({
  get: () => sorts.value[tab.value] || 'added',
  set: (value) => (sorts.value = { ...sorts.value, [tab.value]: value }),
})
const trackSort = useLocalStorage('downtify-library-track-sort', {
  key: 'added',
  dir: 'asc',
})

const filter = ref('')
const format = ref('all')
const selected = ref(new Set())
const zipping = ref(false)

// The Tracks tab starts with the newest songs while the whole list is on
// its way: only where they are what that list starts with too.
const newestOnTop = computed(() =>
  startsWithNewest({
    sort: trackSort.value,
    filter: filter.value,
    format: format.value,
  })
)
const showingNewest = computed(
  () =>
    newestOnTop.value &&
    !library.tracksComplete.value &&
    library.newestTracks.value.length > 0
)

watch(tab, () => {
  filter.value = ''
  format.value = 'all'
  selected.value = new Set()
})

// No "0" on a tab before the counts are here.
function knownCount(count) {
  return count || (library.summaryLoaded.value ? 0 : undefined)
}

const tabs = computed(() => [
  {
    id: 'albums',
    label: t('library.albums'),
    count: knownCount(library.albumCount.value),
    to: { name: 'Library', params: { tab: 'albums' } },
  },
  {
    id: 'artists',
    label: t('library.artists'),
    count: knownCount(library.artistCount.value),
    to: { name: 'Library', params: { tab: 'artists' } },
  },
  {
    id: 'playlists',
    label: t('library.playlists'),
    count: library.loaded.value ? library.ownPlaylists.value.length : undefined,
    to: { name: 'Library', params: { tab: 'playlists' } },
    // Songs dragged from the Tracks tab and held here open the playlists.
    attrs:
      tab.value === 'playlists'
        ? undefined
        : openOnHold(() =>
            router.push({ name: 'Library', params: { tab: 'playlists' } })
          ),
  },
  {
    id: 'tracks',
    label: t('library.tracks'),
    count: knownCount(library.trackCount.value),
    to: { name: 'Library', params: { tab: 'tracks' } },
  },
  {
    id: 'videos',
    label: t('library.videos'),
    // Known once the tab has been opened.
    count: videoLibrary.loaded.value
      ? videoLibrary.videos.value.length
      : undefined,
    to: { name: 'Library', params: { tab: 'videos' } },
  },
])

const summary = computed(() => {
  if (!library.summaryLoaded.value) return ''
  return [
    t('common.tracks', { count: library.trackCount.value }),
    t('common.albums', { count: library.albumCount.value }),
    t('common.artists', { count: library.artistCount.value }),
    formatBytes(library.totalSize.value),
  ].join(' · ')
})

const sortOptions = computed(() => {
  const base = [
    { value: 'added', label: t('library.sortRecent') },
    { value: 'title', label: t('library.sortName') },
  ]
  if (tab.value === 'albums') {
    base.push(
      { value: 'artist', label: t('library.sortArtist') },
      { value: 'year', label: t('library.sortYear') }
    )
  }
  base.push({ value: 'count', label: t('library.sortTrackCount') })
  return base
})

const formatChips = computed(() => {
  const counts = new Map()
  for (const track of library.tracks.value) {
    counts.set(track.format, (counts.get(track.format) || 0) + 1)
  }
  return [
    { id: 'all', label: t('library.allFormats') },
    ...[...counts.entries()]
      .sort((a, b) => b[1] - a[1])
      .map(([id, count]) => ({ id, label: id, count })),
  ]
})

const items = computed(() => {
  if (tab.value === 'tracks') {
    if (showingNewest.value) return library.newestTracks.value
    let list = library.tracks.value
    if (format.value !== 'all') {
      list = list.filter((track) => track.format === format.value)
    }
    list = filterItems(list, filter.value, ['title', 'artist', 'album', 'file'])
    return sortItems(list, trackSort.value.key, trackSort.value.dir)
  }
  if (tab.value === 'albums') {
    return sortItems(
      filterItems(library.albums.value, filter.value, [
        'title',
        'artist',
        'year',
      ]),
      sortKey.value
    )
  }
  if (tab.value === 'artists') {
    return sortItems(
      filterItems(library.artists.value, filter.value, ['name']),
      sortKey.value
    )
  }
  return sortItems(
    filterItems(library.ownPlaylists.value, filter.value, ['title', 'name']),
    sortKey.value
  )
})

// What the Tracks tab counts: the library's songs, not the first few.
const listedCount = computed(() =>
  showingNewest.value
    ? Math.max(library.trackCount.value, items.value.length)
    : items.value.length
)

const pageState = computed(() =>
  libraryPageState({
    tab: tab.value,
    loading: library.loading.value,
    loaded: library.loaded.value,
    ready: catalogReady.value,
    failed: Boolean(library.error.value),
    trackCount: library.trackCount.value,
    playlistCount: library.playlists.value.length,
    itemCount: items.value.length,
    filtered: Boolean(filter.value),
  })
)

// Other people's playlists, searched by name and owner. The public ones
// shown are those the user follows, plus all of them unless they turned
// "Show public playlists" off (the server applies that too).
const sharedItems = computed(() =>
  filterItems(library.sharedPlaylists.value, filter.value, [
    'title',
    'name',
    'owner',
  ])
)
const publicItems = computed(() =>
  filterItems(library.publicPlaylists.value, filter.value, [
    'title',
    'name',
    'owner',
  ])
)
const followedItems = computed(() =>
  library.publicPlaylists.value.filter((playlist) => playlist.followed)
)

const selectedTracks = computed(() =>
  items.value.filter((track) => selected.value.has(track.file))
)

// What the selection's hide / show buttons would change (admins).
const selectionPlan = computed(() => selectionChanges(selectedTracks.value))

// Admins: hide an album or artist from users, or show it again.
function adminMenu(item) {
  if (tab.value === 'albums') return visibility.albumMenu(item)
  if (tab.value === 'artists') return visibility.artistMenu(item)
  return []
}

const libraryContext = computed(() => ({
  type: 'library',
  title: t('library.allTracks'),
  route: { name: 'Library', params: { tab: 'tracks' } },
}))

const current = computed(() => player.currentTrack.value)

function tileProps(item) {
  if (tab.value === 'albums') {
    return {
      to: { name: 'Album', query: { artist: item.artist, title: item.title } },
      title: item.title,
      subtitle: [item.artist, item.year].filter(Boolean).join(' · '),
      cover: item.cover,
      name: item.title,
      icon: 'disc',
      hiddenBy: auth.isAdmin.value ? item.hiddenBy || '' : '',
      playing:
        !!current.value &&
        albumKey(current.value.albumArtist, current.value.album) === item.key,
    }
  }
  if (tab.value === 'artists') {
    return {
      to: { name: 'Artist', query: { name: item.name } },
      title: item.name,
      subtitle: [
        item.albums.length
          ? t('common.albums', { count: item.albums.length })
          : item.albumCount
            ? t('common.albums', { count: item.albumCount })
            : '',
        t('common.tracks', {
          count: itemTrackCount(item),
        }),
      ]
        .filter(Boolean)
        .join(' · '),
      ...artistCover(item),
      name: item.name,
      icon: 'user',
      round: true,
      hiddenBy: auth.isAdmin.value ? item.hiddenBy || '' : '',
      playing:
        !!current.value && artistKey(current.value.albumArtist) === item.key,
    }
  }
  return {
    to: { name: 'Playlist', query: { name: item.name } },
    title: item.title,
    subtitle: playlistSubtitle(item),
    cover: item.cover,
    covers: item.covers,
    name: item.title,
    icon: item.liked ? 'heart' : 'playlist',
    symbol: item.liked,
    playable: itemTrackCount(item) > 0,
    playing:
      player.context.value?.type === 'playlist' &&
      player.context.value?.title === item.title,
    // Songs dragged from a track list are dropped here.
    ...drop.target(item),
  }
}

function playlistSubtitle(item) {
  const batch = item.batch
  if (batch?.expected_count) {
    return t('playlists.progress', {
      have: batch.downloaded_count,
      total: batch.expected_count,
    })
  }
  return t('common.tracks', { count: itemTrackCount(item) })
}

function asideFor(item) {
  const { hours, minutes } = splitLength(item.duration)
  if (!hours && !minutes) return ''
  return hours
    ? t('common.lengthHours', { hours, minutes })
    : t('common.lengthMinutes', { minutes })
}

// "Play all" and "Shuffle" mean every song, not the ones shown while the
// whole list is on its way: they wait for it.
const starting = ref('')
async function playAll(how) {
  if (starting.value) return
  if (showingNewest.value) {
    starting.value = how
    try {
      await library.ensureTracks()
    } catch {
      // Plays the songs on screen instead.
    } finally {
      starting.value = ''
    }
    if (tab.value !== 'tracks') return
  }
  actions.play(items.value, 0, libraryContext.value, {
    shuffled: how === 'shuffle',
  })
}

async function playItem(item) {
  if (tab.value === 'albums') {
    await library.loadArtistTracks(item.artist)
    const album = library.findAlbum(item.artist, item.title)
    const list = album?.tracks || []
    if (!list.length) return
    actions.play(list, 0, {
      type: 'album',
      title: item.title,
      subtitle: item.artist,
      cover: item.cover,
      route: {
        name: 'Album',
        query: { artist: item.artist, title: item.title },
      },
    })
  } else if (tab.value === 'artists') {
    await library.loadArtistTracks(item.name)
    const artist = library.findArtist(item.name)
    const list = artist?.tracks || []
    if (!list.length) return
    actions.play(
      list,
      0,
      {
        type: 'artist',
        title: item.name,
        cover: item.cover,
        route: { name: 'Artist', query: { name: item.name } },
      },
      { shuffled: true }
    )
  } else {
    await library.loadPlaylistTracks(item.name)
    const live = library.findPlaylist(item.name)
    const list = live?.tracks || []
    if (!list.length) return
    actions.play(list, 0, playlistActions.contextFor(live || item))
  }
}

function playlistMenu(item) {
  return playlistActions.menuFor(item)
}

function clearFilters() {
  filter.value = ''
  format.value = 'all'
}

async function zipSelected() {
  zipping.value = true
  await actions.downloadZip(selectedTracks.value)
  zipping.value = false
}

async function deleteSelected() {
  const deleted = await actions.remove(selectedTracks.value)
  if (deleted.length) {
    const gone = new Set(deleted)
    selected.value = new Set(
      [...selected.value].filter((file) => !gone.has(file))
    )
  }
}
</script>
