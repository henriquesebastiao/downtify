<template>
  <UiModal
    :open="!!video"
    :title="video?.song_title || video?.title || ''"
    :description="description"
    width="sm:max-w-3xl"
    @close="emit('close')"
  >
    <div
      v-if="video"
      class="relative aspect-video w-full overflow-hidden rounded-[12px] bg-black"
    >
      <!-- The server fetches a small copy first (a few seconds the first
           time); its picture stands in meanwhile. -->
      <video
        :key="`${video.video_id}-${attempt}`"
        :src="src"
        :poster="video.thumbnail_url"
        class="size-full"
        :controls="ready"
        autoplay
        playsinline
        preload="auto"
        disablepictureinpicture
        @canplay="ready = true"
        @playing="ready = true"
        @error="failed = true"
      />
      <Transition name="reveal">
        <div
          v-if="failed"
          class="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-black/70 p-6 text-center text-white"
        >
          <AppIcon name="alert" :size="24" class="text-white/80" />
          <p class="text-sm font-semibold">
            {{ t('search.videoPreviewFailed') }}
          </p>
          <UiButton size="sm" icon="refresh" @click="retry">{{
            t('common.retry')
          }}</UiButton>
        </div>
        <div
          v-else-if="!ready"
          class="pointer-events-none absolute inset-x-0 bottom-0 flex flex-col gap-2 bg-gradient-to-t from-black/75 to-transparent px-4 pt-10 pb-4"
          role="status"
        >
          <span class="text-[13px] font-medium text-white/85">{{
            t('search.videoPreviewLoading')
          }}</span>
          <UiProgress indeterminate :height="3" track="bg-white/20" />
        </div>
      </Transition>
    </div>
    <p v-if="video" class="mt-4 text-[13px] text-pretty text-muted">
      {{ saveButton?.hint }}
    </p>
    <template #footer>
      <MusicVideoSaveButton v-if="video" ref="saveButton" :video="video" />
    </template>
  </UiModal>
</template>

<script setup>
// Watching a search page music video before saving it (issue #680): the
// server fetches a small MP4 once (GET /api/music-video/preview), so the
// browser never has to reach YouTube. The player pauses while it is open
// and carries on after.
import { computed, ref, watch } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import UiButton from '../ui/UiButton.vue'
import UiModal from '../ui/UiModal.vue'
import UiProgress from '../ui/UiProgress.vue'
import MusicVideoSaveButton from './MusicVideoSaveButton.vue'
import API from '/src/model/api'
import { usePlayer } from '/src/model/player'
import { useI18n } from '/src/i18n'

const props = defineProps({
  video: { type: Object, default: null },
})
const emit = defineEmits(['close'])
const { t } = useI18n()
const player = usePlayer()
const ready = ref(false)
const failed = ref(false)
const attempt = ref(0)
const saveButton = ref(null)
let pausedPlayer = false

const src = computed(() =>
  props.video
    ? API.musicVideoPreviewURL(
        props.video.video_id,
        props.video.duration_seconds
      )
    : ''
)

const description = computed(() =>
  (props.video?.song_artists || props.video?.artists || []).join(', ')
)

function retry() {
  failed.value = false
  ready.value = false
  attempt.value += 1
}

watch(
  () => props.video?.video_id,
  (id, before) => {
    ready.value = false
    failed.value = false
    if (id && !before && player.isPlaying.value) {
      player.pause()
      pausedPlayer = true
    } else if (!id && pausedPlayer) {
      pausedPlayer = false
      player.play()
    }
  }
)
</script>
