<template>
  <section
    class="relative isolate flex min-h-[260px] overflow-hidden rounded-panel border border-line-2 bg-black sm:min-h-[340px] lg:min-h-[400px]"
  >
    <CoverArt
      :src="video.poster"
      :fallback="songCover"
      :name="title"
      icon="film"
      rounded="rounded-none"
      class="!absolute inset-0 -z-20 size-full"
    />
    <!-- Readable text over any picture: dark from the left and the bottom. -->
    <div
      class="absolute inset-0 -z-10 bg-[linear-gradient(90deg,rgba(0,0,0,0.82)_0%,rgba(0,0,0,0.55)_45%,rgba(0,0,0,0.05)_100%),linear-gradient(0deg,rgba(0,0,0,0.7)_0%,transparent_55%)]"
      aria-hidden="true"
    />
    <div
      class="mt-auto flex max-w-2xl min-w-0 flex-col gap-3 p-5 text-white sm:p-8 lg:p-10"
    >
      <span class="eyebrow !text-white/70">{{ eyebrow }}</span>
      <h2
        class="text-display line-clamp-2 text-3xl font-bold text-balance sm:text-4xl lg:text-5xl"
      >
        {{ title }}
      </h2>
      <p class="truncate text-sm text-white/75 sm:text-[15px]">{{ meta }}</p>
      <div class="mt-2 flex flex-wrap items-center gap-2">
        <UiButton variant="primary" icon="play" @click="emit('play')">{{
          resumeLabel || t('videos.play')
        }}</UiButton>
        <UiButton variant="photo" icon="shuffle" @click="emit('shuffle')">{{
          t('videos.shuffleAll')
        }}</UiButton>
      </div>
    </div>
  </section>
</template>

<script setup>
// The Videos tab's banner: the latest video, full width, Plex-style.
import { computed } from 'vue'
import CoverArt from '../../ui/CoverArt.vue'
import UiButton from '../../ui/UiButton.vue'
import { coverURL } from '/src/lib/paths'
import { resumeAt, videoArtist, videoTitle } from '/src/lib/videoLibrary'
import { formatTime } from '/src/model/player'
import { useI18n } from '/src/i18n'

const props = defineProps({
  video: { type: Object, required: true },
  place: { type: Object, default: null },
  eyebrow: { type: String, default: '' },
})
const emit = defineEmits(['play', 'shuffle'])
const { t } = useI18n()

const title = computed(() => videoTitle(props.video))
const songCover = computed(() => coverURL(props.video.file))
const meta = computed(() =>
  [
    videoArtist(props.video),
    props.video.song?.album,
    props.video.song?.year,
    props.video.duration ? formatTime(props.video.duration) : '',
  ]
    .filter(Boolean)
    .join(' · ')
)
const resumeLabel = computed(() => {
  const at = resumeAt(props.place, props.video.duration)
  return at ? t('videos.resumeFrom', { time: formatTime(at) }) : ''
})
</script>
