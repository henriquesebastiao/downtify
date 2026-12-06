<template>
  <article class="group flex min-w-0 flex-col gap-2.5">
    <button
      type="button"
      class="press transition-press relative block w-full rounded-cover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
      :aria-label="t('search.videoPreview', { name: video.song_title })"
      @click="emit('preview', video)"
    >
      <CoverArt
        :src="video.thumbnail_url"
        :name="video.song_title"
        icon="film"
        shadow
        class="aspect-video w-full"
      >
        <span
          v-if="video.official"
          class="absolute top-2 left-2 rounded-full bg-black/55 px-2 py-0.5 text-[11px] font-semibold text-white backdrop-blur"
          >{{ t('search.videoOfficial') }}</span
        >
        <span
          v-if="video.duration"
          class="tabular absolute right-2 bottom-2 rounded-md bg-black/65 px-1.5 py-0.5 text-[11px] font-semibold text-white"
          >{{ video.duration }}</span
        >
        <span
          class="absolute inset-0 flex items-center justify-center opacity-0 transition-opacity duration-(--dur-fast) ease-out-soft group-hover:opacity-100 group-focus-within:opacity-100 [@media(hover:none)]:opacity-100"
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
    <div class="flex min-w-0 items-start gap-2">
      <div class="flex min-w-0 flex-1 flex-col gap-0.5">
        <span class="truncate text-sm font-semibold" :title="video.title">{{
          video.song_title || video.title
        }}</span>
        <span class="truncate text-[13px] text-muted">{{ subtitle }}</span>
        <span
          v-if="video.library"
          class="mt-0.5 flex min-w-0 items-center gap-1 text-[12px] font-medium"
          :class="video.library.saved ? 'text-accent' : 'text-faint'"
        >
          <AppIcon
            :name="video.library.saved ? 'check-circle' : 'library'"
            :size="13"
            class="shrink-0"
          />
          <span class="truncate">{{
            video.library.saved ? t('search.videoSaved') : t('search.inLibrary')
          }}</span>
        </span>
      </div>
      <MusicVideoSaveButton :video="video" compact class="-mr-1.5 shrink-0" />
    </div>
  </article>
</template>

<script setup>
// A music video in the search results (issue #680): its picture opens the
// preview, the button saves it (MusicVideoSaveButton).
import { computed } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import CoverArt from '../ui/CoverArt.vue'
import MusicVideoSaveButton from './MusicVideoSaveButton.vue'
import { useI18n } from '/src/i18n'

const props = defineProps({
  video: { type: Object, required: true },
})
const emit = defineEmits(['preview'])
const { t } = useI18n()

const subtitle = computed(() =>
  [
    (props.video.song_artists || props.video.artists || []).join(', '),
    props.video.views
      ? t('search.videoViews', { views: props.video.views })
      : '',
  ]
    .filter(Boolean)
    .join(' · ')
)
</script>
