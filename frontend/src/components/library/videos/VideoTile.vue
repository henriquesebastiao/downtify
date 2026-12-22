<template>
  <article class="group flex min-w-0 flex-col gap-2.5">
    <button
      type="button"
      class="press transition-press relative block w-full rounded-cover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
      :aria-label="t('videos.watch', { name: title })"
      @click="emit('play', video)"
    >
      <CoverArt
        :src="video.poster"
        :fallback="songCover"
        :name="title"
        icon="film"
        shadow
        class="aspect-video w-full"
      >
        <!-- Filmed on stage: a check of the saved videos says so. -->
        <span
          v-if="video.kind === 'live'"
          class="absolute top-2 left-2 rounded-md bg-black/65 px-1.5 py-0.5 text-[11px] font-semibold text-white"
          >{{ t('videos.live') }}</span
        >
        <span
          v-if="video.duration"
          class="tabular absolute right-2 bottom-2 rounded-md bg-black/65 px-1.5 py-0.5 text-[11px] font-semibold text-white"
          >{{ formatTime(video.duration) }}</span
        >
        <!-- How far it was watched: a full-width bar slid back. -->
        <span
          v-if="share > 0"
          class="absolute inset-x-0 bottom-0 h-1 overflow-hidden bg-black/45"
          role="progressbar"
          :aria-label="t('videos.watchedShare')"
          aria-valuemin="0"
          aria-valuemax="100"
          :aria-valuenow="Math.round(share * 100)"
        >
          <span
            class="absolute inset-0 bg-accent"
            :style="{ transform: `translateX(${share * 100 - 100}%)` }"
          />
        </span>
        <span
          class="absolute inset-0 flex items-center justify-center bg-black/0 opacity-0 transition-[opacity,background-color] duration-(--dur-fast) ease-out-soft group-hover:bg-black/25 group-hover:opacity-100 group-focus-within:opacity-100"
          aria-hidden="true"
        >
          <span
            class="flex size-12 items-center justify-center rounded-full bg-black/55 text-white backdrop-blur"
          >
            <AppIcon name="play" :size="20" />
          </span>
        </span>
      </CoverArt>
    </button>
    <div class="flex min-w-0 items-start gap-1">
      <div class="flex min-w-0 flex-1 flex-col gap-0.5">
        <span class="truncate text-sm font-semibold" :title="title">{{
          title
        }}</span>
        <span class="truncate text-[13px] text-muted">{{ subtitle }}</span>
      </div>
      <UiMenu
        :items="menu"
        :label="t('common.more')"
        size="sm"
        class="-mt-1 -mr-1.5 shrink-0"
      />
    </div>
  </article>
</template>

<script setup>
// One saved music video on the Library's Videos tab: its poster (a frame
// of the video itself) opens the theater; the menu reaches its song.
import { computed } from 'vue'
import AppIcon from '../../ui/AppIcon.vue'
import CoverArt from '../../ui/CoverArt.vue'
import UiMenu from '../../ui/UiMenu.vue'
import { coverURL } from '/src/lib/paths'
import { videoArtist, videoTitle, watchedShare } from '/src/lib/videoLibrary'
import { formatTime } from '/src/model/player'
import { useVideoSongMenu } from '/src/model/videoSongMenu'
import { useI18n } from '/src/i18n'

const props = defineProps({
  video: { type: Object, required: true },
  // Where it was left off ({t, d}), when it was.
  place: { type: Object, default: null },
})
const emit = defineEmits(['play'])
const { t } = useI18n()
const songMenu = useVideoSongMenu()

const title = computed(() => videoTitle(props.video))
const songCover = computed(() => coverURL(props.video.file))
const share = computed(() => watchedShare(props.place))
const subtitle = computed(() =>
  [videoArtist(props.video), props.video.song?.year].filter(Boolean).join(' · ')
)
const menu = computed(() => songMenu.items(props.video))
</script>
