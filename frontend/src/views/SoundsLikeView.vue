<template>
  <!-- A mix of the library's songs that sound like one of them, from the
       user's own AudioMuse-AI. GET /api/library/sounds-like -->
  <div>
    <CollectionHero
      :title="seed.title || t('soundsLike.menu')"
      :kicker="t('soundsLike.kicker')"
      :cover="seed.hasCover ? seed.cover : ''"
      :name="seed.album || seed.title"
      icon="equalizer"
    >
      <template #subtitle>
        <span class="tabular">
          {{
            [
              seed.artist,
              tracks.length > 1
                ? t('common.tracks', { count: tracks.length })
                : '',
            ]
              .filter(Boolean)
              .join(' · ')
          }}
        </span>
      </template>
      <template #actions>
        <template v-if="tracks.length > 1">
          <PlayButton
            :playing="isPlaying"
            :label="t('actions.playItem', { name: context.title })"
            @click="play"
          />
          <UiButton
            variant="secondary"
            icon="playlist"
            @click="
              playlistActions.openCreate(tracks, {
                name: context.title,
                description: t('common.tracks', { count: tracks.length }),
              })
            "
          >
            {{ t('soundsLike.save') }}
          </UiButton>
          <UiChips
            :model-value="String(size)"
            :items="sizes"
            :aria-label="t('soundsLike.size')"
            role="group"
            @update:model-value="setSize"
          />
        </template>
      </template>
    </CollectionHero>

    <div class="mx-auto max-w-[1680px] px-4 pt-4 sm:px-6 lg:px-10">
      <UiSkeletonRows v-if="loading" :count="8" />
      <UiEmpty
        v-else-if="error"
        icon="alert"
        :title="t('soundsLike.failed')"
        :body="error"
      >
        <UiButton icon="refresh" @click="load">{{
          t('common.retry')
        }}</UiButton>
      </UiEmpty>
      <UiEmpty
        v-else-if="tracks.length < 2"
        icon="music"
        :title="t('soundsLike.empty')"
        :body="t(missing ? 'soundsLike.noMatch' : 'soundsLike.emptyBody')"
      />
      <TrackList
        v-else
        :tracks="tracks"
        :context="context"
        :show-added="false"
      />
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import CollectionHero from '/src/components/library/CollectionHero.vue'
import PlayButton from '/src/components/library/PlayButton.vue'
import TrackList from '/src/components/library/TrackList.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiChips from '/src/components/ui/UiChips.vue'
import UiEmpty from '/src/components/ui/UiEmpty.vue'
import UiSkeletonRows from '/src/components/ui/UiSkeletonRows.vue'
import API from '/src/model/api'
import { usePlayer } from '/src/model/player'
import { usePlaylistActions } from '/src/model/playlistActions'
import { mixErrorKey } from '/src/model/soundsLike'
import { useTrackActions } from '/src/model/trackActions'
import { normalizeTrack } from '/src/lib/library'
import { useI18n } from '/src/i18n'

const SIZES = [25, 50, 100]

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const player = usePlayer()
const actions = useTrackActions()
const playlistActions = usePlaylistActions()

const loading = ref(true)
const error = ref('')
// Named after its file until the server has answered.
const seed = ref(normalizeTrack(String(route.query.file || '')))
// The song itself, then what sounds like it, closest first.
const tracks = ref([])
const missing = ref(0)
let serial = 0

const file = computed(() => String(route.query.file || ''))
const size = computed(() => {
  const asked = Number(route.query.size)
  return SIZES.includes(asked) ? asked : 50
})
const sizes = SIZES.map((id) => ({ id: String(id), label: String(id) }))

const context = computed(() => ({
  type: 'mix',
  title: t('soundsLike.playlistName', { title: seed.value.title || '' }),
  subtitle: seed.value.artist || '',
  cover: seed.value.hasCover ? seed.value.cover : '',
  route: { name: 'SoundsLike', query: { ...route.query } },
}))
const isPlaying = computed(
  () =>
    player.isPlaying.value &&
    player.context.value?.type === 'mix' &&
    player.context.value?.route?.query?.file === file.value
)

function play() {
  if (isPlaying.value) player.pause()
  else actions.play(tracks.value, 0, context.value)
}

function setSize(value) {
  router.replace({ query: { ...route.query, size: value } })
}

async function load() {
  if (route.name !== 'SoundsLike') return
  const mine = (serial += 1)
  loading.value = true
  error.value = ''
  try {
    // The song itself is one of them.
    const { data } = await API.soundsLike(file.value, size.value - 1)
    if (mine !== serial) return
    seed.value = normalizeTrack(data.seed)
    tracks.value = [seed.value, ...data.tracks.map(normalizeTrack)]
    missing.value = data.missing
  } catch (err) {
    if (mine !== serial) return
    tracks.value = []
    error.value = t(mixErrorKey(err))
  } finally {
    if (mine === serial) loading.value = false
  }
}

watch(file, () => {
  seed.value = normalizeTrack(file.value)
  tracks.value = []
})
watch([file, size], load, { immediate: true })
onBeforeUnmount(() => {
  serial += 1
})
</script>
