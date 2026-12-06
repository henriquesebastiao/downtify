<template>
  <section class="flex min-w-0 flex-col gap-3">
    <div class="flex items-center justify-between gap-3">
      <h2 class="text-display text-xl font-semibold">{{ title }}</h2>
      <div class="flex items-center gap-1 max-sm:hidden">
        <UiIconButton
          icon="chevron-left"
          size="sm"
          :label="t('videos.scrollBack')"
          :disabled="atStart"
          @click="scrollBy(-1)"
        />
        <UiIconButton
          icon="chevron-right"
          size="sm"
          :label="t('videos.scrollOn')"
          :disabled="atEnd"
          @click="scrollBy(1)"
        />
      </div>
    </div>
    <div
      ref="row"
      class="-mx-4 flex snap-x snap-mandatory gap-5 overflow-x-auto scroll-smooth px-4 pb-2 [scrollbar-width:none] sm:-mx-6 sm:px-6 lg:-mx-10 lg:px-10 motion-reduce:scroll-auto"
      @scroll.passive="measure"
    >
      <div
        v-for="video in videos"
        :key="video.file"
        class="w-[72vw] shrink-0 snap-start sm:w-[300px] xl:w-[340px]"
      >
        <VideoTile
          :video="video"
          :place="places[video.file]"
          @play="emit('play', video)"
        />
      </div>
    </div>
  </section>
</template>

<script setup>
// A row of videos that scrolls sideways ("Continue watching").
import { nextTick, onMounted, ref, watch } from 'vue'
import { useResizeObserver } from '@vueuse/core'
import UiIconButton from '../../ui/UiIconButton.vue'
import VideoTile from './VideoTile.vue'
import { useI18n } from '/src/i18n'

const props = defineProps({
  title: { type: String, required: true },
  videos: { type: Array, required: true },
  places: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['play'])
const { t } = useI18n()
const row = ref(null)
const atStart = ref(true)
const atEnd = ref(true)

function measure() {
  const el = row.value
  if (!el) return
  atStart.value = el.scrollLeft <= 4
  atEnd.value = el.scrollLeft + el.clientWidth >= el.scrollWidth - 4
}

function scrollBy(direction) {
  const el = row.value
  if (el) el.scrollBy({ left: direction * el.clientWidth * 0.85 })
}

onMounted(measure)
useResizeObserver(row, measure)
watch(
  () => props.videos.length,
  () => nextTick(measure)
)
</script>
