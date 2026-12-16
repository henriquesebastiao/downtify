<template>
  <aside
    class="sticky top-0 h-dvh shrink-0 flex-col gap-7 overflow-y-auto border-r border-line bg-side px-3 py-6 transition-[width] duration-300 ease-out-soft"
    :class="expanded ? 'w-[248px] px-4' : 'w-[72px]'"
  >
    <div class="flex items-center gap-2.5 px-2.5">
      <RouterLink
        :to="{ name: 'Home' }"
        class="flex items-center gap-2.5"
        :title="t('nav.home')"
      >
        <AppLogo :size="28" />
        <span class="text-display text-[19px] font-bold" :class="labelClass"
          >Downtify</span
        >
      </RouterLink>
    </div>

    <nav class="flex flex-col gap-0.5" :aria-label="t('nav.main')">
      <div v-for="item in visibleItems" :key="item.name" class="relative">
        <RouterLink
          :to="{ name: item.name }"
          class="group relative flex h-10 items-center gap-3 rounded-control px-3 text-sm transition-colors"
          :class="[
            isActive(item)
              ? 'bg-surface-2 font-semibold text-fg'
              : 'font-medium text-muted hover:bg-surface-2/60 hover:text-fg',
            showChevron(item) ? 'pr-10' : '',
          ]"
          :title="t(item.label)"
        >
          <AppIcon
            :name="item.icon"
            :size="18"
            :class="isActive(item) ? 'text-accent' : ''"
          />
          <span :class="labelClass">{{ t(item.label) }}</span>
          <span
            v-if="item.name === 'Queue' && pending"
            class="tabular flex h-5 min-w-5 items-center justify-center rounded-full px-1.5 text-[11px] font-bold"
            :class="[
              expanded
                ? 'static ml-auto'
                : 'absolute top-0.5 right-0.5 h-4 min-w-4 px-1 text-[10px]',
              queuePaused
                ? 'bg-surface-2 text-muted'
                : 'bg-accent text-on-accent',
            ]"
            :title="
              queueFocus
                ? t('queue.focusTitle')
                : queuePaused
                  ? t('queue.pausedTitle')
                  : undefined
            "
            >{{ pending }}</span
          >
          <span
            v-if="item.name === 'Maintenance' && maintenanceBadge"
            class="tabular flex h-5 min-w-5 items-center justify-center rounded-full bg-accent px-1.5 text-[11px] font-bold text-on-accent"
            :class="
              expanded
                ? 'static ml-auto'
                : 'absolute top-0.5 right-0.5 h-4 min-w-4 px-1 text-[10px]'
            "
            >{{ maintenanceBadge }}</span
          >
        </RouterLink>
        <button
          v-if="showChevron(item)"
          type="button"
          class="absolute top-1/2 right-2 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded-control text-muted hover:bg-surface-2 hover:text-fg"
          :aria-label="t('maintenance.sectionsNav')"
          :aria-expanded="showSubEntries"
          @click="maintenanceOpen = !maintenanceOpen"
        >
          <AppIcon
            :name="showSubEntries ? 'chevron-up' : 'chevron-down'"
            :size="14"
          />
        </button>
        <ul
          v-if="item.name === 'Maintenance' && showSubEntries"
          class="mt-0.5 ml-5 flex flex-col gap-0.5 border-l border-line pl-2"
          :aria-label="t('maintenance.sectionsNav')"
        >
          <li v-for="section in subEntries" :key="section.id">
            <RouterLink
              :to="{ name: 'Maintenance', hash: '#' + section.id }"
              :data-subentry="section.id"
              :aria-current="isSubActive(section.id) ? 'location' : undefined"
              class="flex h-8 items-center gap-2 rounded-control px-3 text-[13px] transition-colors"
              :class="
                isSubActive(section.id)
                  ? 'bg-surface-2 font-semibold text-fg'
                  : 'font-medium text-muted hover:bg-surface-2/60 hover:text-fg'
              "
            >
              <span class="min-w-0 flex-1 truncate">{{
                t(section.labelKey)
              }}</span>
              <span
                v-if="busySections.has(section.id)"
                data-dot
                class="h-1.5 w-1.5 shrink-0 rounded-full bg-accent"
                role="img"
                :aria-label="t('maintenance.sectionBusy')"
                :title="t('maintenance.sectionBusy')"
              ></span>
            </RouterLink>
          </li>
        </ul>
      </div>
    </nav>

    <div
      v-if="recentPlaylists.length"
      class="flex flex-col gap-1"
      :class="labelClass"
    >
      <div class="flex items-center justify-between px-3 pb-1.5">
        <span class="eyebrow">{{ t('nav.playlists') }}</span>
        <RouterLink
          :to="{ name: 'Library', params: { tab: 'playlists' } }"
          class="text-xs font-semibold text-faint hover:text-fg"
          v-bind="openPlaylists"
          >{{ t('common.seeAll') }}</RouterLink
        >
      </div>
      <RouterLink
        v-for="playlist in recentPlaylists"
        :key="playlist.key"
        :to="{ name: 'Playlist', query: { name: playlist.name } }"
        class="flex h-11 items-center gap-2.5 rounded-control px-3 transition-colors hover:bg-surface-2/60"
        v-bind="drop.target(playlist)"
      >
        <CoverArt
          :thumb="150"
          :src="playlist.cover"
          :covers="playlist.covers"
          :name="playlist.title"
          rounded="rounded-[7px]"
          :letter-size="13"
          :icon-size="14"
          :icon="playlist.liked ? 'heart' : 'playlist'"
          :symbol="playlist.liked"
          class="size-[30px]"
        />
        <span class="flex min-w-0 flex-col">
          <span class="truncate text-[13px] font-medium text-fg-2">{{
            playlist.title
          }}</span>
          <span class="tabular text-[11px] text-faint">{{
            t('common.tracks', { count: itemTrackCount(playlist) })
          }}</span>
        </span>
      </RouterLink>
    </div>

    <div
      v-if="sharedNav.length"
      class="flex flex-col gap-1"
      :class="labelClass"
    >
      <div class="flex items-center justify-between px-3 pb-1.5">
        <span class="eyebrow">{{ t('sharing.navTitle') }}</span>
        <RouterLink
          :to="{ name: 'Library', params: { tab: 'playlists' } }"
          class="text-xs font-semibold text-faint hover:text-fg"
          v-bind="openPlaylists"
          >{{ t('common.seeAll') }}</RouterLink
        >
      </div>
      <RouterLink
        v-for="playlist in sharedNav"
        :key="playlist.key"
        :to="{ name: 'Playlist', query: { name: playlist.name } }"
        class="flex h-11 items-center gap-2.5 rounded-control px-3 transition-colors hover:bg-surface-2/60"
        v-bind="drop.target(playlist)"
      >
        <CoverArt
          :thumb="150"
          :src="playlist.cover"
          :covers="playlist.covers"
          :name="playlist.title"
          rounded="rounded-[7px]"
          :letter-size="13"
          :icon-size="14"
          icon="playlist"
          class="size-[30px]"
        />
        <span class="flex min-w-0 flex-col">
          <span class="truncate text-[13px] font-medium text-fg-2">{{
            playlist.title
          }}</span>
          <span class="truncate text-[11px] text-faint">{{
            playlist.owner
          }}</span>
        </span>
        <span
          v-if="playlist.isNew"
          class="ml-auto size-2 shrink-0 rounded-full bg-accent"
          :title="t('sharing.new')"
        />
      </RouterLink>
    </div>

    <div class="mt-auto flex flex-col gap-0.5">
      <a
        v-if="update?.update_available"
        :href="update.release_url"
        target="_blank"
        rel="noopener"
        class="mb-2 flex items-center gap-2.5 rounded-control bg-accent/12 px-3 py-2 text-[13px] font-semibold text-accent"
        :title="t('nav.updateAvailable', { version: update.latest_version })"
      >
        <AppIcon name="sparkle" :size="17" />
        <span :class="labelClass">{{
          t('nav.updateAvailable', { version: update.latest_version })
        }}</span>
      </a>
      <button
        v-if="!wide"
        type="button"
        class="flex h-10 items-center gap-3 rounded-control px-3 text-left text-sm font-medium text-faint transition-colors hover:bg-surface-2/60 hover:text-fg"
        :title="expanded ? t('nav.collapse') : t('nav.expand')"
        :aria-expanded="expanded"
        @click="toggle"
      >
        <AppIcon name="panel-left" :size="18" />
        <span :class="labelClass">{{ t('nav.collapse') }}</span>
      </button>
      <RouterLink
        :to="{ name: 'Settings' }"
        class="flex h-10 items-center gap-3 rounded-control px-3 text-sm transition-colors"
        :class="
          route.name === 'Settings'
            ? 'bg-surface-2 font-semibold text-fg'
            : 'font-medium text-muted hover:bg-surface-2/60 hover:text-fg'
        "
        :title="t('nav.settings')"
      >
        <AppIcon
          name="settings"
          :size="18"
          :class="route.name === 'Settings' ? 'text-accent' : ''"
        />
        <span :class="labelClass">{{ t('nav.settings') }}</span>
      </RouterLink>
      <button
        v-if="auth.user.value && !auth.authDisabled.value"
        type="button"
        class="flex h-10 items-center gap-3 rounded-control px-3 text-left text-sm font-medium text-muted transition-colors hover:bg-surface-2/60 hover:text-fg"
        :title="t('nav.signOutAs', { name: auth.user.value.username })"
        @click="auth.signOut"
      >
        <AppIcon name="log-out" :size="18" />
        <span :class="labelClass">{{ t('nav.signOut') }}</span>
        <span
          class="truncate text-[12px] text-faint"
          :class="expanded ? 'inline' : 'hidden'"
          >{{ auth.user.value.username }}</span
        >
      </button>
      <button
        v-if="wide"
        type="button"
        class="flex h-10 items-center gap-3 rounded-control px-3 text-left text-sm font-medium text-faint transition-colors hover:bg-surface-2/60 hover:text-fg"
        :title="expanded ? t('nav.collapse') : t('nav.expand')"
        :aria-expanded="expanded"
        @click="toggle"
      >
        <AppIcon name="panel-left" :size="18" />
        <span :class="labelClass">{{ t('nav.collapse') }}</span>
      </button>
      <p
        v-if="version"
        class="tabular px-3 pt-2 text-[11px] text-faint"
        :class="labelClass"
      >
        Downtify {{ version }}
      </p>
    </div>
  </aside>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useLocalStorage, useMediaQuery } from '@vueuse/core'
import AppIcon from '../ui/AppIcon.vue'
import AppLogo from '../ui/AppLogo.vue'
import CoverArt from '../ui/CoverArt.vue'
import { useI18n } from '/src/i18n'
import { itemTrackCount } from '/src/lib/library'
import { useAuth } from '/src/model/auth'
import { useLibrary } from '/src/model/library'
import { useMaintenance } from '/src/model/maintenance'
import { SECTIONS, busySectionIds } from '/src/model/maintenanceSections'
import { useQueuePause } from '/src/model/queuePause'
import { openOnHold, useTrackDropTarget } from '/src/model/trackDrag'
import { useUpdateCheck } from '/src/model/updateCheck'
import { usePendingCount } from './navState'

const { t } = useI18n()
const route = useRoute()
const library = useLibrary()
const auth = useAuth()
const pending = usePendingCount()
// The one shared copy of the page's state: it polls only while an admin is
// signed in, so reading it for the dots starts nothing new.
const { badge: maintenanceBadge, view: maintenanceView } = useMaintenance()
const { paused: queuePaused, focus: queueFocus } = useQueuePause()
const update = useUpdateCheck().status
// Songs dragged from a track list are dropped on these playlists, or
// held over See all to reach the rest.
const drop = useTrackDropTarget()
const router = useRouter()
const openPlaylists = openOnHold(() =>
  router.push({ name: 'Library', params: { tab: 'playlists' } })
)
const collapsed = useLocalStorage('downtify-sidebar-collapsed', false)
const maintenanceOpen = useLocalStorage(
  'downtify-sidebar-maintenance-open',
  false
)
// Below 1280px the sidebar starts as icons only. Its own button there
// opens it, and that choice is kept apart from the wide-window one.
const wide = useMediaQuery('(min-width: 1280px)')
const openNarrow = useLocalStorage('downtify-sidebar-open-narrow', false)
const expanded = computed(() =>
  wide.value ? !collapsed.value : openNarrow.value
)
function toggle() {
  if (wide.value) collapsed.value = !collapsed.value
  else openNarrow.value = !openNarrow.value
}
const version = computed(() => {
  const v = localStorage.getItem('version')
  return v && v !== '0.0.0' ? v : ''
})

const items = [
  { name: 'Home', icon: 'home', label: 'nav.home' },
  {
    name: 'Search',
    icon: 'search',
    label: 'nav.search',
    match: ['Link', 'TopSongs'],
  },
  {
    name: 'Library',
    icon: 'library',
    label: 'nav.library',
    match: ['Album', 'Artist', 'Playlist'],
  },
  { name: 'Queue', icon: 'download', label: 'nav.queue' },
  { name: 'Maintenance', icon: 'gauge', label: 'nav.maintenance', admin: true },
  {
    name: 'Discover',
    icon: 'sparkle',
    label: 'nav.discover',
    match: ['FinderBrowse'],
  },
  {
    name: 'Stats',
    icon: 'chart-column',
    label: 'nav.stats',
    match: ['StatsYear'],
  },
  {
    name: 'Monitor',
    icon: 'radar',
    label: 'nav.monitor',
    match: ['MonitorWatch'],
  },
  {
    name: 'Podcasts',
    icon: 'mic',
    label: 'nav.podcasts',
    match: ['PodcastShow'],
  },
  { name: 'Charts', icon: 'trending', label: 'nav.charts' },
  { name: 'Similar', icon: 'wand', label: 'nav.similar' },
]

// Maintenance is the admins' page.
const visibleItems = computed(() =>
  items.filter((item) => !item.admin || auth.isAdmin.value)
)

function isActive(item) {
  return route.name === item.name || (item.match || []).includes(route.name)
}

// The Maintenance sections, folder-style under its item: for admins, where
// labels show, and on the page itself or once the user unfolds them.
const subEntries = SECTIONS.filter((section) => section.subEntry)
const showSubEntries = computed(
  () =>
    auth.isAdmin.value &&
    expanded.value &&
    (route.name === 'Maintenance' || maintenanceOpen.value)
)
// The chevron only matters elsewhere: on the page the list is always open.
const showChevron = (item) =>
  item.name === 'Maintenance' && expanded.value && route.name !== 'Maintenance'
const busySections = computed(() => busySectionIds(maintenanceView.value))
const isSubActive = (id) =>
  route.name === 'Maintenance' && route.hash === '#' + id

const labelClass = computed(() =>
  expanded.value ? 'inline flex-1 truncate' : 'hidden'
)

const recentPlaylists = computed(() =>
  [...library.ownPlaylists.value]
    .filter((playlist) => itemTrackCount(playlist))
    // The liked songs stay at the top; the rest are the newest.
    .sort((a, b) => Number(b.liked) - Number(a.liked) || b.added - a.added)
    .slice(0, 6)
)

// Other people's: what was shared with the user (new ones first) and the
// public playlists they follow.
const sharedNav = computed(() =>
  [
    ...library.sharedPlaylists.value,
    ...library.publicPlaylists.value.filter((playlist) => playlist.followed),
  ]
    .sort((a, b) => Number(b.isNew) - Number(a.isNew))
    .slice(0, 4)
)
</script>
