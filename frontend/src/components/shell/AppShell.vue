<template>
  <SignIn v-if="auth.mustSignIn.value" />
  <div v-else class="flex min-h-dvh bg-bg text-fg">
    <RouteProgress />
    <SideNav class="hidden md:flex" />
    <div class="flex min-w-0 flex-1 flex-col">
      <TopBar />
      <DeezerClosedNotice v-if="!auth.mustSignIn.value" />
      <main class="flex-1 pb-8">
        <RouterView v-slot="{ Component, route: viewRoute }">
          <Transition name="page" mode="out-in">
            <component
              v-if="policyLoaded && Component"
              :is="Component"
              :key="viewKey(viewRoute) + ':' + libraryOnly"
            />
            <!-- What the app may show is still being asked, or the first
                 page's code is still on its way: the shape of a page
                 instead of a blank one. -->
            <PageSkeleton v-else />
          </Transition>
        </RouterView>
      </main>
      <!-- Sticky at the end of the content column, so it floats over the
           page yet lines up with the content next to the sidebar. -->
      <MiniPlayer
        class="sticky bottom-[calc(5.25rem+env(safe-area-inset-bottom))] z-40 mx-2 mb-2 md:bottom-5 md:mx-6 md:mb-5"
      />
      <div class="h-[calc(4.75rem+env(safe-area-inset-bottom))] md:hidden" />
    </div>
    <BottomNav class="md:hidden" />
    <!-- Loaded the first time it opens (or fetched ahead while idle). -->
    <NowPlaying v-if="nowPlayingWanted" />
    <ShortcutsDialog v-model:open="shortcutsOpen" />
    <UiToasts />
    <UiDialog />
    <CreatePlaylistModal />
    <RenamePlaylistModal />
    <PlaylistShareModal />
    <AddTracksToPlaylistModal />
    <PlaylistDestinationModal />
    <DefaultPasswordPrompt />
    <WhatsNewDialog />
    <ReplaceAudioDialog v-if="auth.isAdmin.value" />
    <BuyLinksDialog />
    <TrackOriginDialog />
    <SongDetailsDialog v-if="auth.isAdmin.value" />
  </div>
</template>

<script setup>
import { defineAsyncComponent, ref, watch, onMounted, onUnmounted } from 'vue'
import {
  libraryOnly,
  policyLoaded,
  startMusicPolicy,
} from '/src/model/musicPolicy'
import { useRoute, useRouter } from 'vue-router'
import SideNav from './SideNav.vue'
import TopBar from './TopBar.vue'
import DeezerClosedNotice from './DeezerClosedNotice.vue'
import BottomNav from './BottomNav.vue'
import MiniPlayer from './MiniPlayer.vue'
import ShortcutsDialog from './ShortcutsDialog.vue'
import RouteProgress from './RouteProgress.vue'
import PageSkeleton from '../ui/PageSkeleton.vue'
import UiToasts from '../ui/UiToasts.vue'
import UiDialog from '../ui/UiDialog.vue'
import CreatePlaylistModal from '../library/CreatePlaylistModal.vue'
import PlaylistShareModal from '../library/PlaylistShareModal.vue'
import RenamePlaylistModal from '../library/RenamePlaylistModal.vue'
import PlaylistDestinationModal from '../library/PlaylistDestinationModal.vue'
import AddTracksToPlaylistModal from '../library/AddTracksToPlaylistModal.vue'
import SignIn from './SignIn.vue'
import DefaultPasswordPrompt from './DefaultPasswordPrompt.vue'
import WhatsNewDialog from './WhatsNewDialog.vue'
import ReplaceAudioDialog from '../library/ReplaceAudioDialog.vue'
import BuyLinksDialog from '../library/BuyLinksDialog.vue'
import TrackOriginDialog from '../monitor/TrackOriginDialog.vue'
import SongDetailsDialog from '../library/SongDetailsDialog.vue'
import API from '/src/model/api'
import { useAccount } from '/src/model/account'
import { useHandoff } from '/src/model/handoff'
import { useSync } from '/src/model/sync'
import { useAuth } from '/src/model/auth'
import { useI18n } from '/src/i18n'
import { usePlayer } from '/src/model/player'
import { usePlayerPrefs } from '/src/model/playerPrefs'
import { useLibrary } from '/src/model/library'
import { useDiscover } from '/src/model/discover'
import { useKaraokeStage } from '/src/model/karaokeStage'
import { useNowPlaying, useUi } from '/src/model/ui'
import { useShortcuts } from './shortcuts'
import { prefetchRoutes } from '/src/lib/prefetch'

const auth = useAuth()
const account = useAccount()
const handoff = useHandoff()
const sync = useSync()
const { t } = useI18n()
const player = usePlayer()
const { showLyrics } = usePlayerPrefs()
const route = useRoute()
const router = useRouter()
const ui = useUi()
const nowPlaying = useNowPlaying()
const shortcutsOpen = ref(false)
const PREFETCHED_ROUTES = [
  'Library',
  'Queue',
  'Search',
  'Album',
  'Artist',
  'Playlist',
  'Discover',
  'Monitor',
  'Settings',
]
// Now playing is a page of its own in all but name: its code (lyrics,
// up next, equalizer, karaoke) waits until it is first opened.
const loadNowPlaying = () => import('./NowPlaying.vue')
const NowPlaying = defineAsyncComponent(loadNowPlaying)
const nowPlayingWanted = ref(false)
let stopPolicy
onMounted(() => {
  stopPolicy = startMusicPolicy()
  // The pages people open most, fetched ahead while nothing else happens.
  prefetchRoutes(router, PREFETCHED_ROUTES, { extra: [loadNowPlaying] })
})
onUnmounted(() => stopPolicy?.())

// The Now playing overlay lives in the query string (?np=1); it must not
// remount the page underneath it.
function viewKey(viewRoute) {
  return viewRoute.meta.viewKey || viewRoute.path
}

watch(
  () => nowPlaying.isOpen.value,
  (open) => {
    if (open) nowPlayingWanted.value = true
  },
  { immediate: true }
)

useLibrary().load()
// The account's own preferences (theme, language...), telling the
// server what plays here and following the account's other players
// ("Continue here"), once someone is signed in.
watch(
  () => auth.user.value?.id,
  (id) => {
    if (!id) return
    account.start()
    account.startPlaybackReports()
    handoff.start()
    sync.start()
  },
  { immediate: true }
)
API.onForbidden(() => {
  ui.toast(t('account.needsAdmin'), { kind: 'error' })
})
// Count listens for Discover, whichever page the music is playing on.
useDiscover().startListenTracking()
useKaraokeStage().resume()

useShortcuts({
  player,
  nowPlaying,
  // "L" opens the lyrics panel, which isn't there when they're hidden.
  lyricsEnabled: () => showLyrics.value,
  focusSearch: ui.focusSearch,
  openHelp: () => (shortcutsOpen.value = true),
  goTo: (name) => router.push({ name }),
  // A modal on top swallows every shortcut; Escape closes it.
  closeModal: () => {
    if (ui.closeTopModal()) return true
    if (ui.dialog.value) {
      ui.closeDialog(false)
      return true
    }
    if (shortcutsOpen.value) {
      shortcutsOpen.value = false
      return true
    }
    return false
  },
  hasModal: () =>
    Boolean(ui.dialog.value) ||
    shortcutsOpen.value ||
    ui.modals.value.length > 0,
})
</script>
