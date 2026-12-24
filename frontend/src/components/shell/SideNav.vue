<template>
  <!-- Three parts: the logo and the bottom block (settings, sign out,
       collapse, version) stay put; only the middle - the pages and the
       playlists - scrolls. Open, its right edge is dragged to resize it. -->
  <aside
    class="sticky top-0 h-dvh shrink-0 flex-col border-r border-line bg-side pb-6"
    :class="[
      expanded ? 'px-4' : 'w-[72px] px-3',
      resizing
        ? 'cursor-col-resize select-none'
        : 'transition-[width] duration-(--dur-slow) ease-out-soft',
    ]"
    :style="expanded ? { width: `${width}px` } : undefined"
  >
    <div
      class="flex h-[73px] shrink-0 items-center gap-2.5 border-b transition-colors duration-(--dur-fast) ease-out-soft"
      :class="[
        // Edge to edge, so its line meets the top bar's.
        expanded ? '-mx-4 px-6.5' : '-mx-3 px-5.5',
        scrolledFromTop ? 'border-line' : 'border-transparent',
      ]"
    >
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

    <div
      ref="scrollEl"
      data-sidebar-scroll
      class="-mx-2 min-h-0 flex-1 overflow-y-auto overscroll-contain px-2"
      :class="expanded ? '' : '[scrollbar-width:none]'"
      @scroll.passive="measureScroll"
    >
      <div ref="scrollContent" class="flex flex-col gap-7 pt-5 pb-1">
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
                  :aria-current="
                    isSubActive(section.id) ? 'location' : undefined
                  "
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
      </div>
    </div>

    <div
      data-sidebar-footer
      class="flex shrink-0 flex-col gap-0.5 border-t pt-4 transition-colors duration-(--dur-fast) ease-out-soft"
      :class="moreBelow ? 'border-line' : 'border-transparent'"
    >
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

    <!-- The right edge: dragged (or moved with the arrow keys) to resize
         the open sidebar; a double click puts the default width back, and
         dragging it most of the way in folds the sidebar to icons. -->
    <div
      v-if="expanded"
      role="separator"
      aria-orientation="vertical"
      tabindex="0"
      :aria-label="t('nav.resize')"
      :aria-valuenow="width"
      :aria-valuemin="SIDEBAR_MIN"
      :aria-valuemax="maxWidth"
      :title="t('nav.resizeHint')"
      data-sidebar-grip
      class="group absolute inset-y-0 -right-px z-30 flex w-2 cursor-col-resize touch-none justify-end outline-none"
      @pointerdown="startResize"
      @dblclick="storedWidth = SIDEBAR_DEFAULT"
      @keydown.left.prevent="nudge(-SIDEBAR_STEP)"
      @keydown.right.prevent="nudge(SIDEBAR_STEP)"
      @keydown.home.prevent="storedWidth = SIDEBAR_MIN"
      @keydown.end.prevent="storedWidth = maxWidth"
    >
      <span
        class="h-full w-0.5 transition-colors duration-(--dur-fast) ease-out-soft group-hover:bg-accent/60 group-focus-visible:bg-accent"
        :class="resizing ? 'bg-accent' : ''"
      />
    </div>
  </aside>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  useLocalStorage,
  useMediaQuery,
  useResizeObserver,
  useWindowSize,
} from '@vueuse/core'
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
import {
  SIDEBAR_COLLAPSE_AT,
  SIDEBAR_DEFAULT,
  SIDEBAR_MIN,
  SIDEBAR_STEP,
  clampSidebarWidth,
  sidebarMax,
} from './sidebarWidth'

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

// The open sidebar's width, dragged from its right edge and kept in this
// browser. The window decides how wide it may get.
const storedWidth = useLocalStorage('downtify-sidebar-width', SIDEBAR_DEFAULT)
const { width: viewport } = useWindowSize()
const maxWidth = computed(() => sidebarMax(viewport.value))
const width = computed(() =>
  clampSidebarWidth(storedWidth.value, viewport.value)
)
const resizing = ref(false)

function setWidth(next) {
  storedWidth.value = clampSidebarWidth(next, viewport.value)
}

function nudge(delta) {
  setWidth(width.value + delta)
}

function startResize(event) {
  if (event.button !== 0) return
  // No text selection on the page while the edge moves.
  event.preventDefault()
  const grip = event.currentTarget
  const startX = event.clientX
  const from = width.value
  resizing.value = true
  grip.setPointerCapture?.(event.pointerId)
  const stop = () => {
    resizing.value = false
    grip.removeEventListener('pointermove', move)
    grip.removeEventListener('pointerup', stop)
    grip.removeEventListener('pointercancel', stop)
  }
  function move(e) {
    const next = from + e.clientX - startX
    if (next < SIDEBAR_COLLAPSE_AT) {
      // Dragged most of the way in: fold it to icons, and keep the width
      // it had for when it opens again.
      stop()
      storedWidth.value = from
      toggle()
      return
    }
    setWidth(next)
  }
  grip.addEventListener('pointermove', move)
  grip.addEventListener('pointerup', stop)
  grip.addEventListener('pointercancel', stop)
}

// A line under the logo while the list has scrolled under it, and one
// above the bottom block while more of it waits below.
const scrollEl = ref(null)
const scrollContent = ref(null)
const scrolledFromTop = ref(false)
const moreBelow = ref(false)
function measureScroll() {
  const el = scrollEl.value
  if (!el) return
  scrolledFromTop.value = el.scrollTop > 1
  moreBelow.value = el.scrollTop + el.clientHeight < el.scrollHeight - 1
}
useResizeObserver(scrollEl, measureScroll)
useResizeObserver(scrollContent, measureScroll)
onMounted(measureScroll)
watch(expanded, () => nextTick(measureScroll))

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
    name: 'Reports',
    icon: 'flag',
    label: 'nav.reports',
    admin: true,
    match: [],
  },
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
