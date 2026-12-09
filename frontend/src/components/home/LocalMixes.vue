<template>
  <section v-if="mixes.length" class="flex flex-col gap-4">
    <h2 class="text-display text-xl font-semibold">{{ t('mixes.title') }}</h2>
    <div class="grid grid-cols-2 gap-3 md:grid-cols-3">
      <button
        v-for="mix in mixes"
        :key="mix.kind + (mix.genre || '')"
        type="button"
        class="flex min-w-0 items-center gap-3 rounded-panel border border-line-2 bg-surface p-3 text-left hover:border-accent"
        :aria-expanded="selected === mix"
        @click="selected = selected === mix ? null : mix"
      >
        <CoverArt
          :src="mix.tracks[0].has_cover ? coverURL(mix.tracks[0].file) : ''"
          :name="title(mix)"
          class="size-12 shrink-0"
        />
        <span class="min-w-0 break-words font-semibold">{{ title(mix) }}</span>
      </button>
    </div>
    <div v-if="selected" class="rounded-panel border border-line-2 p-4">
      <UiButton icon="play" @click="play(selected, 0)">{{
        t('mixes.play')
      }}</UiButton>
      <ul class="mt-3 max-h-80 overflow-y-auto">
        <li v-for="(track, index) in selected.tracks" :key="track.file">
          <button
            type="button"
            class="block w-full rounded-md px-2 py-2 text-left hover:bg-surface"
            @click="play(selected, index)"
          >
            {{ track.title }}
            <span class="block text-sm text-muted">{{ track.artist }}</span>
          </button>
        </li>
      </ul>
    </div>
  </section>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import CoverArt from '/src/components/ui/CoverArt.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import { useI18n } from '/src/i18n'
import { normalizeTrack } from '/src/lib/library'
import { coverURL } from '/src/lib/paths'
import API from '/src/model/api'
import { useTrackActions } from '/src/model/trackActions'

const { t } = useI18n()
const actions = useTrackActions()
const mixes = ref([])
const selected = ref(null)
const request = new AbortController()

function title(mix) {
  return mix.genre || t(`mixes.${mix.kind}`)
}

function play(mix, index) {
  actions.play(mix.tracks.map(normalizeTrack), index)
}

onMounted(async () => {
  try {
    const { data } = await API.get('/api/mixes', { signal: request.signal })
    if (!request.signal.aborted && Array.isArray(data)) mixes.value = data
  } catch {
    // Mixes are an optional shelf. The rest of Home remains usable.
  }
})

onUnmounted(() => request.abort())
</script>
