<template>
  <UiModal
    :open="open"
    :title="t('upgrade.videoDialogTitle')"
    :description="
      t(
        shared === 'download'
          ? 'upgrade.videoDialogHintEach'
          : 'upgrade.videoDialogHint'
      )
    "
    width="sm:max-w-2xl"
    @close="$emit('close')"
  >
    <Transition name="reveal" mode="out-in">
      <!-- Asking for the list: rows shaped like the ones coming. -->
      <UiSkeletonRows
        v-if="!loaded && !error"
        key="skeleton"
        :count="6"
        cover="size-4"
        :label="t('upgrade.videoDialogTitle')"
      />
      <p
        v-else-if="error"
        key="error"
        class="text-[13px] text-danger"
        role="alert"
      >
        {{ error }}
      </p>
      <div v-else key="list" class="flex flex-col gap-3">
        <p v-if="actionError" class="text-[13px] text-danger" role="alert">
          {{ actionError }}
        </p>
        <UiInput
          v-model="query"
          icon="search"
          :label="t('upgrade.videoFilter')"
        />
        <label class="flex items-center gap-3 px-1 text-[13px] text-muted">
          <input
            type="checkbox"
            class="size-4 shrink-0 accent-accent"
            :checked="allPicked"
            :indeterminate.prop="somePicked"
            :disabled="!matches.length"
            @change="pickAll($event.target.checked)"
          />
          <span class="min-w-0 flex-1">
            {{ t('upgrade.videoSelectAll', { count: matches.length }) }}
          </span>
          <span class="font-semibold text-fg" aria-live="polite">
            {{ t('upgrade.videoSelected', { count: picked.length }) }}
            <!-- Songs sharing a video: fewer downloads than songs. -->
            <template v-if="pickedDownloads !== picked.length">
              · {{ t('upgrade.videoDownloads', { count: pickedDownloads }) }}
            </template>
          </span>
        </label>
        <p
          v-if="!matches.length"
          class="py-6 text-center text-sm text-muted"
          role="status"
        >
          {{ t(finds.length ? 'upgrade.videoNoMatches' : 'upgrade.videoNone') }}
        </p>
        <ul v-else class="flex flex-col divide-y divide-line-2">
          <!-- One row per video; a video found for several songs (an
               album's and a single's) lists them under it. -->
          <li
            v-for="group in visible"
            :key="group.videoId || group.files[0]"
            class="px-1 py-2.5"
          >
            <div class="flex items-center gap-3">
              <input
                v-if="group.files.length > 1"
                :id="rowId(group)"
                type="checkbox"
                class="size-4 shrink-0 accent-accent"
                :checked="pickedState(picked, group.files) === 'all'"
                :indeterminate.prop="
                  pickedState(picked, group.files) === 'some'
                "
                :aria-label="
                  t('upgrade.videoPickGroup', { name: group.video.video_title })
                "
                @change="pickGroup(group, $event.target.checked)"
              />
              <input
                v-else
                :id="rowId(group)"
                v-model="picked"
                type="checkbox"
                :value="group.files[0]"
                class="size-4 shrink-0 accent-accent"
              />
              <label :for="rowId(group)" class="min-w-0 flex-1 cursor-pointer">
                <template v-if="group.files.length > 1">
                  <span class="block truncate text-sm font-semibold text-fg">
                    {{ group.video.video_title }}
                  </span>
                  <span class="block truncate text-[13px] text-muted">
                    {{ groupLine(group) }}
                  </span>
                </template>
                <template v-else>
                  <span class="block truncate text-sm font-semibold text-fg">
                    {{ group.video.song_title || group.video.file }}
                    <span class="font-normal text-muted">
                      {{ songDetails(group.video) }}
                    </span>
                  </span>
                  <span class="block truncate text-[13px] text-muted">
                    {{ videoLine(group.video) }}
                  </span>
                </template>
              </label>
              <UiBadge v-if="group.video.kind === 'live'" tone="neutral">
                {{ t('upgrade.videoLive') }}
              </UiBadge>
              <UiBadge v-if="group.video.kind === 'lyric'" tone="neutral">
                {{ t('upgrade.videoLyric') }}
              </UiBadge>
              <UiBadge v-if="group.video.official" tone="accent">
                {{ t('search.videoOfficial') }}
              </UiBadge>
              <UiBadge v-if="besideLive(group)" tone="neutral">
                {{ t('upgrade.videoBesideLive') }}
              </UiBadge>
              <a
                :href="`https://www.youtube.com/watch?v=${group.video.video_id}`"
                target="_blank"
                rel="noopener noreferrer"
                class="press transition-press grid size-9 shrink-0 place-items-center rounded-full text-muted hover:bg-surface-2 hover:text-fg"
                :aria-label="
                  t('upgrade.videoWatch', { name: group.video.video_title })
                "
                :title="
                  t('upgrade.videoWatch', { name: group.video.video_title })
                "
              >
                <AppIcon name="youtube" :size="18" />
              </a>
            </div>
            <ul
              v-if="group.files.length > 1"
              class="mt-1.5 flex flex-col gap-0.5 pl-7"
            >
              <li
                v-for="find in group.finds"
                :key="find.file"
                class="flex items-center gap-3 py-1"
              >
                <input
                  :id="`video-${find.file}`"
                  v-model="picked"
                  type="checkbox"
                  :value="find.file"
                  class="size-4 shrink-0 accent-accent"
                />
                <label
                  :for="`video-${find.file}`"
                  class="min-w-0 flex-1 cursor-pointer truncate text-[13px] text-fg"
                >
                  {{ find.song_title || find.file }}
                  <span class="text-muted">{{ songDetails(find) }}</span>
                </label>
              </li>
            </ul>
          </li>
        </ul>
        <UiButton
          v-if="hiddenSongs"
          variant="ghost"
          class="self-center"
          @click="limit += PAGE"
        >
          {{ t('upgrade.videoShowMore', { count: hiddenSongs }) }}
        </UiButton>
      </div>
    </Transition>
    <template #footer>
      <p
        v-if="tooMany"
        class="text-[13px] text-pretty text-muted sm:mr-auto sm:self-center"
        role="status"
      >
        {{ t('upgrade.videoTooMany', { max: MAX_PICKED_VIDEOS }) }}
      </p>
      <UiButton
        variant="ghost"
        icon="trash"
        :disabled="!picked.length || discarding"
        :loading="discarding"
        @click="discard"
      >
        {{ t('upgrade.videoDiscard') }}
      </UiButton>
      <UiButton
        variant="primary"
        icon="download"
        :disabled="!picked.length || tooMany || discarding"
        @click="$emit('download', [...picked])"
      >
        {{ t('upgrade.videoDownloadSelected', { count: picked.length }) }}
      </UiButton>
    </template>
  </UiModal>
</template>

<script setup>
// The music videos a lookup found for songs without one (Maintenance →
// Upgrade library): nothing here is downloaded yet. The admin ticks the
// ones to save, or takes some off the list.
import { computed, ref, watch } from 'vue'

import AppIcon from '/src/components/ui/AppIcon.vue'
import UiBadge from '/src/components/ui/UiBadge.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiInput from '/src/components/ui/UiInput.vue'
import UiModal from '/src/components/ui/UiModal.vue'
import UiSkeletonRows from '/src/components/ui/UiSkeletonRows.vue'
import { formatDuration } from '/src/lib/format'
import {
  MAX_PICKED_VIDEOS,
  besideLive,
  downloadsFor,
  filterVideoFinds,
  groupVideoFinds,
  pickFiles,
  pickedState,
} from '/src/lib/upgrade'
import API from '/src/model/api'
import { useI18n } from '/src/i18n'

const props = defineProps({ open: { type: Boolean, default: false } })
// `download`: the song paths whose found videos to save. `changed`: the
// list got shorter here (some were taken off it).
const emit = defineEmits(['close', 'download', 'changed'])

const { t } = useI18n()

// Videos drawn at once: a big library's list runs to thousands.
const PAGE = 100

const finds = ref([])
// How a video several songs share is saved (`music_video_shared`).
const shared = ref('link')
const loaded = ref(false)
const error = ref('')
const query = ref('')
const picked = ref([])
const limit = ref(PAGE)
const discarding = ref(false)
// Taking songs off the list failed: said above the list, which stays.
const actionError = ref('')

const matches = computed(() => filterVideoFinds(finds.value, query.value))
const groups = computed(() => groupVideoFinds(matches.value))
const visible = computed(() => groups.value.slice(0, limit.value))
// The songs of the videos not drawn yet.
const hiddenSongs = computed(() =>
  groups.value
    .slice(limit.value)
    .reduce((count, group) => count + group.files.length, 0)
)
const matchFiles = computed(() => matches.value.map((find) => find.file))
const pickedShown = computed(() => {
  const set = new Set(picked.value)
  return matchFiles.value.filter((file) => set.has(file)).length
})
const allPicked = computed(
  () => matches.value.length > 0 && pickedShown.value === matches.value.length
)
const somePicked = computed(() => pickedShown.value > 0 && !allPicked.value)
const tooMany = computed(() => picked.value.length > MAX_PICKED_VIDEOS)
// What the ticked songs cost: a video several of them share is one,
// unless Settings give each song a download of its own.
const pickedDownloads = computed(() =>
  downloadsFor(finds.value, picked.value, shared.value)
)

function rowId(group) {
  return group.files.length > 1
    ? `video-group-${group.videoId}`
    : `video-${group.files[0]}`
}

function songDetails(find) {
  const parts = [find.song_artist, find.album].filter(Boolean)
  return parts.length ? `· ${parts.join(' · ')}` : ''
}

// How many songs first: on a phone the end of the line is cut off.
function groupLine(group) {
  const video = group.video
  return [
    t('upgrade.videoForSongs', { count: group.files.length }),
    video.video_artist,
    video.seconds ? formatDuration(video.seconds) : '',
  ]
    .filter(Boolean)
    .join(' · ')
}

function pickGroup(group, on) {
  picked.value = pickFiles(picked.value, group.files, on)
}

function videoLine(find) {
  return [
    find.video_title,
    find.video_artist,
    find.seconds ? formatDuration(find.seconds) : '',
  ]
    .filter(Boolean)
    .join(' · ')
}

function pickAll(on) {
  picked.value = pickFiles(picked.value, matchFiles.value, on)
}

function failure(err) {
  return err?.response?.data?.detail || err?.message || 'failed'
}

let asked = 0
async function load() {
  const request = ++asked
  loaded.value = false
  error.value = ''
  try {
    const { data } = await API.getUpgradeMusicVideos()
    if (request !== asked) return
    finds.value = data?.found || []
    shared.value = data?.shared === 'download' ? 'download' : 'link'
    loaded.value = true
  } catch (err) {
    if (request === asked) error.value = failure(err)
  }
}

async function discard() {
  const files = [...picked.value]
  if (!files.length) return
  discarding.value = true
  actionError.value = ''
  try {
    await API.discardUpgradeMusicVideos({ files })
    const gone = new Set(files)
    finds.value = finds.value.filter((find) => !gone.has(find.file))
    picked.value = []
    emit('changed')
  } catch (err) {
    actionError.value = failure(err)
  } finally {
    discarding.value = false
  }
}

watch(query, () => {
  limit.value = PAGE
})

watch(
  () => props.open,
  (open) => {
    if (!open) return
    query.value = ''
    picked.value = []
    limit.value = PAGE
    actionError.value = ''
    load()
  },
  { immediate: true }
)
</script>
