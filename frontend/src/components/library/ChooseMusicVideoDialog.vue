<template>
  <UiModal
    :open="Boolean(track)"
    :title="t('chooseVideo.title')"
    :description="t('chooseVideo.body')"
    width="sm:max-w-2xl"
    above
    @close="close"
  >
    <div v-if="track" class="flex flex-col gap-4">
      <!-- The song, and whether it has a video already -->
      <div
        class="flex items-center gap-3 rounded-control border border-line-2 bg-surface-2 px-3 py-2.5"
      >
        <CoverArt
          :src="track.hasCover ? track.cover : ''"
          :name="track.title"
          class="size-11 shrink-0"
          rounded="rounded-[7px]"
          :letter-size="16"
          :icon-size="18"
        />
        <span class="flex min-w-0 flex-1 flex-col">
          <span class="truncate text-sm font-semibold">{{ track.title }}</span>
          <span class="truncate text-[12px] text-muted">
            {{ songLine }}
          </span>
        </span>
        <UiBadge v-if="song" :tone="savedId ? 'accent' : 'neutral'">
          {{ savedId ? t('chooseVideo.hasVideo') : t('chooseVideo.noVideo') }}
        </UiBadge>
      </div>

      <!-- Where the chosen video goes: in place of the one the song plays
           (as before), of one of its other videos, or beside them. -->
      <div v-if="targets.length > 1" class="flex flex-col gap-1.5">
        <!-- UiSelect names itself for screen readers. -->
        <span class="text-[13px] font-medium text-fg-2" aria-hidden="true">
          {{ t('chooseVideo.target') }}
        </span>
        <UiSelect
          v-model="target"
          :options="targets"
          :label="t('chooseVideo.target')"
          block
        />
      </div>

      <form class="flex gap-2" @submit.prevent="search">
        <UiInput
          v-model="query"
          class="min-w-0 flex-1"
          :label="t('chooseVideo.search')"
          :hint="t('chooseVideo.searchHint')"
          :placeholder="defaultQuery"
          icon="search"
        />
        <UiButton
          type="submit"
          class="self-start sm:mt-[26px]"
          :loading="loading"
        >
          {{ t('chooseVideo.searchButton') }}
        </UiButton>
      </form>

      <p v-if="error" class="text-[13px] text-danger" role="alert">
        {{ error }}
      </p>

      <Transition name="reveal" mode="out-in">
        <UiSkeletonRows
          v-if="loading"
          key="loading"
          :count="4"
          cover="h-11 w-[4.5rem]"
          row-class="px-2.5 py-2"
          :label="t('chooseVideo.results')"
        />
        <p
          v-else-if="searched && !choices.length && !error"
          key="none"
          class="text-sm text-muted"
        >
          {{ t('chooseVideo.none') }}
        </p>
        <ul
          v-else-if="choices.length"
          key="choices"
          class="flex flex-col gap-1"
          role="radiogroup"
          :aria-label="t('chooseVideo.results')"
        >
          <li v-for="item in choices" :key="item.video_id">
            <div
              role="radio"
              tabindex="0"
              :aria-checked="chosen === item.video_id"
              class="flex cursor-pointer items-center gap-3 rounded-control border px-2.5 py-2 transition-colors duration-(--dur-fast) ease-out-soft"
              :class="
                chosen === item.video_id
                  ? 'border-accent bg-accent/8'
                  : 'border-transparent hover:bg-surface-2'
              "
              @click="pick(item.video_id)"
              @keydown.enter.prevent="pick(item.video_id)"
              @keydown.space.prevent="pick(item.video_id)"
            >
              <CoverArt
                :src="item.thumbnail_url"
                :name="item.title"
                icon="film"
                class="h-11 w-[4.5rem]"
                rounded="rounded-[6px]"
                :letter-size="16"
                :icon-size="18"
              />
              <span class="flex min-w-0 flex-1 flex-col">
                <span class="truncate text-sm font-medium">
                  {{ item.title || t('chooseVideo.untitled') }}
                </span>
                <span class="truncate text-[12px] text-muted">
                  {{ detailsOf(item) }}
                </span>
                <span
                  v-if="badgesOf(item).length"
                  class="mt-0.5 flex flex-wrap items-center gap-1.5"
                >
                  <UiBadge
                    v-for="badge in badgesOf(item)"
                    :key="badge.text"
                    :tone="badge.tone"
                  >
                    {{ badge.text }}
                  </UiBadge>
                </span>
              </span>
              <a
                :href="item.url"
                target="_blank"
                rel="noopener noreferrer"
                class="press grid size-9 shrink-0 place-items-center rounded-full text-muted transition-press hover:bg-surface-3 hover:text-fg"
                :title="t('chooseVideo.open')"
                :aria-label="t('chooseVideo.open')"
                @click.stop
              >
                <AppIcon name="youtube" :size="18" />
              </a>
            </div>
            <!-- Watching it first, right under its row -->
            <div
              v-if="previewing?.video_id === item.video_id"
              ref="previewBox"
              class="mt-1 animate-reveal"
            >
              <div
                class="aspect-video w-full overflow-hidden rounded-control bg-black"
              >
                <video
                  :key="item.video_id"
                  :src="previewSrc"
                  :poster="item.thumbnail_url"
                  class="size-full"
                  controls
                  autoplay
                  playsinline
                  preload="auto"
                  disablepictureinpicture
                  @error="previewError"
                />
              </div>
              <p
                v-if="previewFailed"
                class="mt-1 text-[13px] text-danger"
                role="alert"
              >
                {{ t('chooseVideo.previewFailed') }}
              </p>
            </div>
          </li>
        </ul>
      </Transition>

      <p
        v-if="replaceLocked && chosen"
        class="text-[13px] text-muted"
        role="status"
      >
        {{ t('chooseVideo.adminOnly') }}
      </p>
    </div>

    <template #footer>
      <UiButton variant="ghost" @click="close">
        {{ t('common.cancel') }}
      </UiButton>
      <UiButton
        variant="ghost"
        icon="play"
        :disabled="!chosen"
        @click="togglePreview"
      >
        {{
          previewing ? t('chooseVideo.hidePreview') : t('chooseVideo.preview')
        }}
      </UiButton>
      <UiButton
        variant="primary"
        icon="film"
        :loading="saving"
        :disabled="!chosen || chosenIsSaved || replaceLocked"
        @click="save"
      >
        {{ t('chooseVideo.confirm') }}
      </UiButton>
    </template>
  </UiModal>
</template>

<script setup>
// "Choose music video": pick the video a library song gets, from YouTube
// Music's results for it or a pasted link (GET /api/music-video/choices),
// and save it (POST /api/music-video/download). A video chosen here is
// kept as it is: the check never lists it and a lookup leaves it alone.
// Opened from a track's menu, a video tile's menu and the check's list
// (model/chooseMusicVideo.js).
import { computed, nextTick, ref, watch } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import CoverArt from '../ui/CoverArt.vue'
import UiBadge from '../ui/UiBadge.vue'
import UiButton from '../ui/UiButton.vue'
import UiInput from '../ui/UiInput.vue'
import UiModal from '../ui/UiModal.vue'
import UiSelect from '../ui/UiSelect.vue'
import UiSkeletonRows from '../ui/UiSkeletonRows.vue'
import API from '/src/model/api'
import { useAuth } from '/src/model/auth'
import { useChooseMusicVideo } from '/src/model/chooseMusicVideo'
import { forgetMusicVideos } from '/src/model/musicVideo'
import { usePlayer } from '/src/model/player'
import { useUi } from '/src/model/ui'
import { useVideoLibrary } from '/src/model/videoLibrary'
import { choiceBadges } from '/src/lib/musicVideo'
import { formatDuration } from '/src/lib/format'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const ui = useUi()
const player = usePlayer()
const { isAdmin } = useAuth()
const { track, close: closeDialog, saved } = useChooseMusicVideo()

const query = ref('')
const song = ref(null)
const choices = ref([])
// The song's videos (`{video, video_id, kind, label, playing}`), the one
// it plays first, and where the chosen one goes ('' = in place of that
// one, 'add', or another video's library path).
const videos = ref([])
const target = ref('')
const chosen = ref('')
const loading = ref(false)
const searched = ref(false)
const error = ref('')
const saving = ref(false)
const previewing = ref(null)
const previewFailed = ref(false)
// The preview's box (a ref in v-for: a list of at most one).
const previewBox = ref([])
let pausedPlayer = false

const savedId = computed(() => song.value?.video_id || '')
// A video the song has now: saving it again would only download it again.
const chosenIsSaved = computed(
  () =>
    Boolean(chosen.value) &&
    (chosen.value === savedId.value ||
      videos.value.some((video) => video.video_id === chosen.value))
)
const KIND_LABELS = {
  live: 'player.liveVideo',
  lyric: 'player.lyricVideo',
  video: 'player.officialVideo',
}
function videoName(video) {
  const name = t(KIND_LABELS[video.kind] || KIND_LABELS.video)
  return video.label ? `${name} · ${video.label}` : name
}
// Only an admin changes the videos of a song that has one.
const targets = computed(() => {
  const playing = videos.value.find((video) => video.playing)
  if (!playing || !isAdmin.value) return []
  return [
    {
      value: '',
      label: t('chooseVideo.playing', { video: videoName(playing) }),
    },
    ...videos.value
      .filter((video) => !video.playing)
      .map((video) => ({ value: video.video, label: videoName(video) })),
    { value: 'add', label: t('chooseVideo.addAnother') },
  ]
})
// Replacing a song's video is for admins; giving one a video isn't.
const replaceLocked = computed(
  () =>
    Boolean(savedId.value) && !isAdmin.value && chosen.value !== savedId.value
)
const defaultQuery = computed(() =>
  [track.value?.artist, track.value?.title].filter(Boolean).join(' ')
)
const songLine = computed(() =>
  [
    song.value?.artist || track.value?.artist,
    song.value?.album || track.value?.album,
  ]
    .filter(Boolean)
    .join(' · ')
)
const previewSrc = computed(() =>
  previewing.value
    ? API.musicVideoPreviewURL(
        previewing.value.video_id,
        previewing.value.duration_seconds
      )
    : ''
)

function errorOf(err) {
  return err?.response?.data?.detail || t('toast.actionFailed')
}

function detailsOf(item) {
  return [
    (item.artists || []).join(', '),
    item.duration_seconds ? formatDuration(item.duration_seconds) : '',
  ]
    .filter(Boolean)
    .join(' · ')
}

function badgesOf(item) {
  return choiceBadges(item, song.value?.duration).map(
    ({ key, params, tone }) => ({ text: t(key, params), tone })
  )
}

async function load(text = '') {
  const file = track.value?.file
  if (!file) return
  loading.value = true
  error.value = ''
  chosen.value = ''
  stopPreview()
  try {
    const { data } = await API.musicVideoChoices(file, text)
    if (track.value?.file !== file) return
    song.value = data.song
    choices.value = data.choices || []
    videos.value = data.videos || []
    if (!targets.value.some((option) => option.value === target.value)) {
      target.value = ''
    }
  } catch (err) {
    choices.value = []
    error.value = errorOf(err)
  } finally {
    loading.value = false
    searched.value = true
  }
}

function search() {
  load(query.value.trim())
}

function pick(videoId) {
  if (chosen.value === videoId) return
  chosen.value = videoId
  stopPreview()
}

function togglePreview() {
  if (previewing.value) {
    stopPreview()
    return
  }
  const item = choices.value.find((c) => c.video_id === chosen.value)
  if (!item) return
  previewFailed.value = false
  previewing.value = item
  if (player.isPlaying.value) {
    player.pause()
    pausedPlayer = true
  }
  nextTick(showPreview)
}

// Under a row far down the list it would open out of sight.
function showPreview() {
  previewBox.value?.[0]?.scrollIntoView?.({ block: 'nearest' })
}

function previewError() {
  previewFailed.value = true
  nextTick(showPreview)
}

function stopPreview() {
  previewing.value = null
  previewFailed.value = false
  if (pausedPlayer) {
    pausedPlayer = false
    player.play()
  }
}

async function save() {
  const file = track.value?.file
  if (!file || !chosen.value || chosenIsSaved.value || replaceLocked.value)
    return
  saving.value = true
  error.value = ''
  try {
    await API.downloadMusicVideo(chosen.value, file, target.value)
    forgetMusicVideos(file)
    useVideoLibrary().invalidate()
    saved(file)
    ui.toast(t('toast.musicVideoSaved', { title: track.value.title }), {
      kind: 'success',
    })
    close()
  } catch (err) {
    error.value = errorOf(err)
  } finally {
    saving.value = false
  }
}

function close() {
  stopPreview()
  closeDialog()
}

watch(
  () => track.value?.file,
  (file) => {
    query.value = ''
    song.value = null
    choices.value = []
    videos.value = []
    target.value = ''
    searched.value = false
    error.value = ''
    if (file) load()
  },
  { immediate: true }
)
</script>
