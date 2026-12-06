<template>
  <button
    v-if="compact"
    type="button"
    class="press transition-press inline-flex size-10 shrink-0 items-center justify-center rounded-control disabled:opacity-40"
    :class="
      look.done ? 'text-accent' : 'text-muted hover:bg-surface-2 hover:text-fg'
    "
    :title="hint"
    :aria-label="look.label"
    :aria-busy="busy || undefined"
    :disabled="look.done || busy"
    @click="save"
  >
    <!-- The icon turns into the spinner and back, like UiButton's. -->
    <Transition name="swap" mode="out-in">
      <span
        v-if="busy"
        key="busy"
        class="size-4 animate-spin rounded-full border-2 border-current border-r-transparent"
      />
      <AppIcon v-else :key="look.icon" :name="look.icon" :size="18" />
    </Transition>
  </button>
  <UiButton
    v-else
    :variant="look.done ? 'secondary' : 'primary'"
    :icon="look.icon"
    :loading="busy"
    :disabled="look.done"
    @click="save"
    >{{ busy ? t('search.videoSaving') : look.label }}</UiButton
  >
</template>

<script setup>
// What a search page music video offers (lib/musicVideo.js →
// videoSaveAction): save it next to its library song, swap it in (admins),
// or download the song with it.
import { computed } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import UiButton from '../ui/UiButton.vue'
import { videoSaveAction } from '/src/lib/musicVideo'
import { useAuth } from '/src/model/auth'
import { useMusicVideoSearch } from '/src/model/musicVideoSearch'
import { useI18n } from '/src/i18n'

const props = defineProps({
  video: { type: Object, required: true },
  // Icon only (the search page's cards); the preview has the full button.
  compact: { type: Boolean, default: false },
})
const { t } = useI18n()
const auth = useAuth()
const videos = useMusicVideoSearch()

const action = computed(() => videoSaveAction(props.video, auth.isAdmin.value))
const busy = computed(() => videos.isBusy(props.video))
const title = computed(() => props.video.library?.title || '')

const look = computed(
  () =>
    ({
      save: { icon: 'download', label: t('search.videoSave'), done: false },
      replace: {
        icon: 'refresh',
        label: t('search.videoReplace'),
        done: false,
      },
      song: {
        icon: 'download',
        label: t('search.videoDownloadSong'),
        done: false,
      },
      saved: { icon: 'check', label: t('search.videoSaved'), done: true },
      taken: { icon: 'check', label: t('search.videoTaken'), done: true },
      queued: { icon: 'check', label: t('search.videoQueued'), done: true },
    })[action.value]
)

/** Why the button does what it does, for its tooltip and the preview. */
const hint = computed(() => {
  const keys = {
    save: 'search.videoSaveHint',
    replace: 'search.videoReplaceHint',
    song: 'search.videoDownloadSongHint',
    saved: 'search.videoSavedHint',
    taken: 'search.videoTakenHint',
    queued: 'search.videoQueuedHint',
  }
  return t(keys[action.value], { title: title.value })
})

defineExpose({ hint })

function save() {
  videos.save(props.video, auth.isAdmin.value)
}
</script>
