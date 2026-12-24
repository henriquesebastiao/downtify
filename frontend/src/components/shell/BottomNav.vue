<template>
  <nav
    class="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-side/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-xl"
    :aria-label="t('nav.main')"
  >
    <div class="flex h-[4.75rem] items-stretch px-1 pt-1.5">
      <RouterLink
        v-for="item in items"
        :key="item.name"
        :to="{ name: item.name }"
        class="relative flex flex-1 flex-col items-center gap-1 pt-1.5"
        :class="isActive(item) ? 'text-fg' : 'text-faint'"
      >
        <AppIcon
          :name="item.icon"
          :size="22"
          :class="isActive(item) ? 'text-accent' : ''"
        />
        <span
          class="text-[10px]"
          :class="isActive(item) ? 'font-semibold' : 'font-medium'"
        >
          {{ t(item.label) }}
        </span>
        <span
          v-if="item.name === 'Queue' && pending"
          class="tabular absolute top-0 left-[calc(50%+4px)] flex h-4 min-w-4 items-center justify-center rounded-full px-1 text-[10px] font-bold"
          :class="
            queuePaused ? 'bg-surface-2 text-muted' : 'bg-accent text-on-accent'
          "
          :title="
            queueFocus
              ? t('queue.focusTitle')
              : queuePaused
                ? t('queue.pausedTitle')
                : undefined
          "
          >{{ pending }}</span
        >
      </RouterLink>
      <button
        type="button"
        class="relative flex flex-1 flex-col items-center gap-1 pt-1.5"
        :class="moreActive ? 'text-fg' : 'text-faint'"
        @click="sheet = true"
      >
        <AppIcon
          name="more"
          :size="22"
          :class="moreActive ? 'text-accent' : ''"
        />
        <span
          class="text-[10px]"
          :class="moreActive ? 'font-semibold' : 'font-medium'"
        >
          {{ t('nav.more') }}
        </span>
        <span
          v-if="hasUpdate"
          class="absolute top-1 left-[calc(50%+6px)] size-2 rounded-full bg-accent"
        />
      </button>
    </div>

    <Teleport to="body">
      <Transition name="modal" :duration="sheetDuration">
        <div v-if="sheet" class="fixed inset-0 z-[70] flex items-end md:hidden">
          <div
            class="modal-backdrop absolute inset-0 bg-black/50"
            aria-hidden="true"
            @click="sheet = false"
          />
          <div
            class="modal-panel modal-edge relative w-full rounded-t-[22px] border-t border-line-3 bg-surface px-4 pt-3 pb-[calc(1rem+env(safe-area-inset-bottom))]"
          >
            <div class="mx-auto mb-3 h-1 w-10 rounded-full bg-line-3" />
            <a
              v-if="hasUpdate"
              :href="update.release_url"
              target="_blank"
              rel="noopener"
              class="mb-1 flex h-14 items-center gap-4 rounded-control px-2 text-[15px] font-semibold text-accent"
            >
              <span
                class="flex size-9 items-center justify-center rounded-[10px] bg-accent/12"
              >
                <AppIcon name="sparkle" :size="18" />
              </span>
              {{ t('nav.updateAvailable', { version: update.latest_version }) }}
              <AppIcon name="arrow-up-right" :size="16" class="ml-auto" />
            </a>
            <RouterLink
              v-for="link in visibleMoreLinks"
              :key="link.name"
              :to="{ name: link.name }"
              class="flex h-14 items-center gap-4 rounded-control px-2 text-[15px] font-medium"
              @click="sheet = false"
            >
              <span
                class="flex size-9 items-center justify-center rounded-[10px] bg-surface-2 text-fg-3"
              >
                <AppIcon :name="link.icon" :size="18" />
              </span>
              {{ t(link.label) }}
              <span
                v-if="link.name === 'Maintenance' && maintenanceBadge"
                class="tabular flex h-4 min-w-4 items-center justify-center rounded-full bg-accent px-1 text-[10px] font-bold text-on-accent"
                >{{ maintenanceBadge }}</span
              >
              <AppIcon
                name="chevron-right"
                :size="18"
                class="ml-auto text-faint"
              />
            </RouterLink>
            <button
              type="button"
              class="flex h-14 w-full items-center gap-4 rounded-control px-2 text-[15px] font-medium"
              @click="theme.toggle()"
            >
              <span
                class="flex size-9 items-center justify-center rounded-[10px] bg-surface-2 text-fg-3"
              >
                <AppIcon
                  :name="theme.isLight.value ? theme.toggleIcon.value : 'sun'"
                  :size="18"
                />
              </span>
              {{
                theme.isLight.value
                  ? t(theme.toggleLabel.value)
                  : t('settings.themeLight')
              }}
            </button>
            <button
              v-if="auth.user.value && !auth.authDisabled.value"
              type="button"
              class="flex h-14 w-full items-center gap-4 rounded-control px-2 text-[15px] font-medium"
              @click="auth.signOut"
            >
              <span
                class="flex size-9 items-center justify-center rounded-[10px] bg-surface-2 text-fg-3"
              >
                <AppIcon name="log-out" :size="18" />
              </span>
              {{ t('nav.signOut') }}
              <span class="ml-auto truncate text-[13px] text-faint">{{
                auth.user.value.username
              }}</span>
            </button>
          </div>
        </div>
      </Transition>
    </Teleport>
  </nav>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import AppIcon from '../ui/AppIcon.vue'
import { useI18n } from '/src/i18n'
import { useAuth } from '/src/model/auth'
import { useMaintenance } from '/src/model/maintenance'
import { useQueuePause } from '/src/model/queuePause'
import { useTheme } from '/src/model/theme'
import { useUpdateCheck } from '/src/model/updateCheck'
import { usePendingCount } from './navState'
import { useMotionDuration } from '/src/lib/motion'

const { t } = useI18n()
const route = useRoute()
const theme = useTheme()
const auth = useAuth()
const pending = usePendingCount()
const maintenanceBadge = useMaintenance().badge
const { paused: queuePaused, focus: queueFocus } = useQueuePause()
const sheet = ref(false)
const sheetDuration = useMotionDuration(420, 300)
const update = useUpdateCheck().status
const hasUpdate = computed(() => Boolean(update.value?.update_available))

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
]
const moreLinks = [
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
  { name: 'Podcasts', icon: 'mic', label: 'nav.podcasts' },
  { name: 'Charts', icon: 'trending', label: 'nav.charts' },
  { name: 'Similar', icon: 'wand', label: 'nav.similar' },
  { name: 'Maintenance', icon: 'gauge', label: 'nav.maintenance', admin: true },
  { name: 'Reports', icon: 'flag', label: 'nav.reports', admin: true },
  { name: 'Settings', icon: 'settings', label: 'nav.settings' },
]

// Maintenance is the admins' page.
const visibleMoreLinks = computed(() =>
  moreLinks.filter((link) => !link.admin || auth.isAdmin.value)
)

function isActive(item) {
  return route.name === item.name || (item.match || []).includes(route.name)
}

const moreActive = computed(() => moreLinks.some(isActive))

watch(
  () => route.fullPath,
  () => (sheet.value = false)
)
</script>
