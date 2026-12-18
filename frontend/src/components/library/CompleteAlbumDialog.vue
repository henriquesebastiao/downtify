<template>
  <UiModal
    :open="open"
    :title="t('completeAlbum.title')"
    :description="t('completeAlbum.body')"
    width="sm:max-w-xl"
    @close="emit('close')"
  >
    <Transition name="reveal" mode="out-in">
      <!-- Looking the album up: an edition and its track list. -->
      <div v-if="state === 'loading'" key="loading" class="flex flex-col gap-5">
        <div class="flex items-center gap-4">
          <UiSkeleton class="size-20 shrink-0 !rounded-[12px]" />
          <div class="flex min-w-0 flex-1 flex-col gap-2">
            <UiSkeleton class="h-4 w-1/2" />
            <UiSkeleton class="h-3 w-1/3" />
            <UiSkeleton class="h-3 w-2/5" />
          </div>
        </div>
        <UiSkeletonRows
          :count="6"
          cover=""
          row-class="h-12 px-2"
          :label="t('completeAlbum.loading')"
        />
      </div>

      <div
        v-else-if="state === 'error'"
        key="error"
        class="flex items-center justify-between gap-3"
        role="alert"
      >
        <div class="min-w-0">
          <p class="text-[13px] font-semibold text-danger">
            {{ t('completeAlbum.failed') }}
          </p>
          <p v-if="errorDetail" class="text-[12px] text-pretty text-muted">
            {{ errorDetail }}
          </p>
        </div>
        <UiButton variant="ghost" size="sm" icon="refresh" @click="load">
          {{ t('common.retry') }}
        </UiButton>
      </div>

      <UiEmpty
        v-else-if="state === 'notFound'"
        key="not-found"
        icon="search"
        :title="t('completeAlbum.notFound')"
        :body="
          t('completeAlbum.notFoundBody', {
            album: album?.title || '',
            artist: album?.artist || '',
          })
        "
      >
        <UiButton icon="search" @click="searchYouTube">
          {{ t('album.searchMore') }}
        </UiButton>
      </UiEmpty>

      <div v-else key="found" class="flex flex-col gap-4">
        <div class="flex items-center gap-4">
          <CoverArt
            :src="candidate.cover_url"
            :name="candidate.title"
            rounded="rounded-[12px]"
            :letter-size="28"
            class="size-20"
          />
          <div class="min-w-0 flex-1">
            <p class="truncate text-base font-semibold text-fg">
              {{ candidate.title }}
            </p>
            <p class="truncate text-[13px] text-muted">
              {{
                [candidate.artist, candidate.year, sourceName]
                  .filter(Boolean)
                  .join(' · ')
              }}
            </p>
            <p
              class="tabular mt-1 text-[13px] font-semibold"
              :class="state === 'complete' ? 'text-accent' : 'text-fg-3'"
            >
              {{
                t('completeAlbum.owned', {
                  owned: counts.owned,
                  total: counts.total,
                })
              }}
              <template v-if="counts.otherVersion">
                ·
                {{
                  t('completeAlbum.otherVersionCount', {
                    count: counts.otherVersion,
                  })
                }}
              </template>
            </p>
          </div>
        </div>

        <UiSelect
          v-if="options.length > 1"
          v-model="pick"
          :options="options"
          :label="t('completeAlbum.edition')"
          icon="disc"
          block
        />

        <p
          v-if="state === 'complete'"
          class="flex items-center gap-2 rounded-[12px] bg-accent/12 px-4 py-3 text-[13px] font-semibold text-accent"
        >
          <AppIcon name="check-circle" :size="18" class="shrink-0" />
          {{ t('completeAlbum.complete') }}
        </p>
        <p v-if="result.partial" class="text-[12px] text-pretty text-faint">
          {{ t('completeAlbum.partial') }}
        </p>
        <!-- Songs the album has at their place, in another length. -->
        <p
          v-if="counts.otherVersion"
          class="text-[12px] text-pretty text-muted"
        >
          {{ t('completeAlbum.otherVersionHint') }}
        </p>

        <ol class="-mx-2 flex flex-col" :aria-label="candidate.title">
          <li
            v-for="row in rows"
            :key="row.key"
            class="rounded-[10px] transition-colors duration-(--dur-fast) ease-out-soft"
            :class="{
              'bg-accent/8': row.checked,
              'bg-surface-2/40': comparing === row.key,
            }"
          >
            <div class="flex h-12 items-center gap-3 px-2">
              <span
                v-if="row.track.owned"
                class="flex size-[18px] shrink-0 items-center justify-center text-accent"
                :title="t('completeAlbum.inLibrary')"
              >
                <AppIcon name="check" :size="15" stroke-width="2.5" />
                <span class="sr-only">{{ t('completeAlbum.inLibrary') }}</span>
              </span>
              <button
                v-else
                type="button"
                role="checkbox"
                :aria-checked="row.checked"
                :aria-label="
                  t('library.selectTrack', { title: row.track.name })
                "
                class="flex size-[18px] shrink-0 items-center justify-center rounded-[5px] border-[1.5px] transition-colors duration-(--dur-fast) ease-out-soft"
                :class="
                  row.checked
                    ? 'border-accent bg-accent text-on-accent'
                    : 'border-line-3 hover:border-fg-3'
                "
                @click="toggle(row.key)"
              >
                <AppIcon
                  v-if="row.checked"
                  name="check"
                  :size="13"
                  stroke-width="3"
                />
              </button>
              <span
                class="tabular w-6 shrink-0 text-right text-[13px]"
                :class="row.track.owned ? 'text-faint' : 'text-muted'"
                >{{ row.track.track_number || row.index + 1 }}</span
              >
              <div class="min-w-0 flex-1">
                <p
                  class="truncate text-sm"
                  :class="
                    row.track.owned ? 'text-faint' : 'font-semibold text-fg'
                  "
                >
                  {{ row.track.name }}
                </p>
                <p
                  v-if="row.note"
                  class="truncate text-[12px] text-warn"
                  :title="row.note"
                >
                  {{ row.note }}
                </p>
                <!-- Kept in the library's own version after comparing. -->
                <p
                  v-else-if="row.track.kept_version"
                  class="flex min-w-0 items-center gap-1.5 text-[12px] text-faint"
                >
                  <span class="truncate">{{
                    t('completeAlbum.compare.kept')
                  }}</span>
                  <template v-if="isAdmin">
                    ·
                    <button
                      type="button"
                      class="press transition-press shrink-0 font-semibold text-fg-3 hover:text-fg"
                      :disabled="Boolean(forgetting)"
                      @click="compareAgain(row)"
                    >
                      {{ t('completeAlbum.compare.compareAgain') }}
                    </button>
                  </template>
                </p>
                <!-- Why a missing song isn't ticked: a second copy. -->
                <p
                  v-else-if="row.held"
                  class="truncate text-[12px] text-faint"
                  :title="row.held"
                >
                  {{ row.held }}
                </p>
                <p v-else class="truncate text-[12px] text-faint">
                  {{ (row.track.artists || []).join(', ') }}
                </p>
              </div>
              <!-- Both versions side by side, then keep or replace. -->
              <UiButton
                v-if="row.other"
                variant="ghost"
                size="sm"
                icon="equalizer"
                :aria-expanded="comparing === row.key"
                @click="toggleCompare(row)"
              >
                <span class="hidden sm:inline">{{
                  t('completeAlbum.compare.open')
                }}</span>
                <span class="sr-only sm:hidden">{{
                  t('completeAlbum.compare.open')
                }}</span>
              </UiButton>
              <span
                class="tabular hidden w-12 shrink-0 text-right text-[13px] sm:block"
                :class="row.track.owned ? 'text-faint' : 'text-muted'"
              >
                {{
                  row.track.duration ? formatDuration(row.track.duration) : ''
                }}
              </span>
            </div>
            <Transition name="collapse">
              <VersionCompare
                v-if="comparing === row.key && row.other"
                :track="row.track"
                :source="candidate.source"
                :can-keep="isAdmin"
                :can-replace="row.replaceable"
                :keeping="keeping"
                @keep="keep(row)"
                @replace="replace(row)"
              />
            </Transition>
          </li>
        </ol>
      </div>
    </Transition>

    <template #footer>
      <template v-if="state === 'missing' && (counts.missing || songs.length)">
        <UiButton variant="ghost" @click="emit('close')">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton
          variant="primary"
          icon="download"
          :disabled="!songs.length"
          :loading="submitting"
          @click="download"
        >
          {{ t('completeAlbum.download', { count: songs.length }) }}
        </UiButton>
      </template>
      <UiButton v-else variant="ghost" @click="emit('close')">
        {{ t('common.close') }}
      </UiButton>
    </template>
  </UiModal>
</template>

<script setup>
// Complete album (issue #724): the songs a library album is missing, from
// the edition that holds most of what the library has on it. Nothing is
// downloaded until "Download N songs" - see lib/albumCompletion.js. A song
// the album has in another version is not ticked: it says so, and Compare
// (VersionCompare.vue) plays both versions; then admins keep the library's
// or replace the file's audio.
import { computed, nextTick, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '../ui/AppIcon.vue'
import CoverArt from '../ui/CoverArt.vue'
import UiButton from '../ui/UiButton.vue'
import UiEmpty from '../ui/UiEmpty.vue'
import UiModal from '../ui/UiModal.vue'
import UiSelect from '../ui/UiSelect.vue'
import UiSkeleton from '../ui/UiSkeleton.vue'
import UiSkeletonRows from '../ui/UiSkeletonRows.vue'
import VersionCompare from './VersionCompare.vue'
import API from '/src/model/api'
import { useAuth } from '/src/model/auth'
import { useDownloadManager } from '/src/model/download'
import { useReplaceAudio } from '/src/model/replaceAudio'
import { useUi } from '/src/model/ui'
import {
  completionSongs,
  completionState,
  editionCounts,
  editionOptions,
  heldLabel,
  missingKeys,
  otherVersionNote,
  otherVersionTrack,
  trackKey,
  withKeptTrack,
} from '/src/lib/albumCompletion'
import { formatDuration } from '/src/lib/format'
import { canReplace } from '/src/lib/replaceAudio'
import { useI18n } from '/src/i18n'

const props = defineProps({
  open: { type: Boolean, default: false },
  // The library album: { artist, title } as the Library groups it.
  album: { type: Object, default: null },
  // `other`: open the first song in another version's comparison (the
  // Doctor's Other versions list).
  focus: { type: String, default: '' },
})
// `queued` (how many songs) after "Download N songs", before `close`;
// `kept` / `forgot` (the library file) after Keep mine and its undo.
const emit = defineEmits(['close', 'queued', 'kept', 'forgot'])

const { t } = useI18n()
const router = useRouter()
const auth = useAuth()
const dm = useDownloadManager()
const replaceAudio = useReplaceAudio()
const ui = useUi()

const result = ref(null)
const loading = ref(false)
const failed = ref(false)
// The server's own words for a failure (English), under the translated one.
const errorDetail = ref('')
const pick = ref(0)
const selected = ref(new Set())
const submitting = ref(false)
// The track whose comparison is open (its key), one at a time.
const comparing = ref('')
const keeping = ref(false)
const forgetting = ref('')
let request = 0

const candidate = computed(() => result.value?.candidates?.[pick.value])
const state = computed(() =>
  completionState({
    loading: loading.value,
    error: failed.value,
    result: result.value,
    candidate: candidate.value,
  })
)
const counts = computed(() => editionCounts(candidate.value))
const options = computed(() =>
  editionOptions(result.value?.candidates || [], t)
)
const sourceName = computed(() =>
  candidate.value?.source === 'youtube' ? 'YouTube Music' : 'Deezer'
)
const rows = computed(() =>
  (candidate.value?.tracks || []).map((track, index) => {
    const key = trackKey(track, index)
    // The library file that is this song in another version, if any.
    const other = otherVersionTrack(track)
    return {
      key,
      index,
      track,
      other,
      note: otherVersionNote(track, t),
      replaceable: auth.isAdmin.value && canReplace(other),
      checked: !track.owned && selected.value.has(key),
      held: heldLabel(track, t),
    }
  })
)
const songs = computed(() => completionSongs(candidate.value, selected.value))
const isAdmin = computed(() => auth.isAdmin.value)

// `open`: the key of the track whose comparison opens once loaded; by
// default the first in another version when the dialog came to compare.
async function load({ open = '' } = {}) {
  const album = props.album
  if (!album) return
  const mine = ++request
  loading.value = true
  failed.value = false
  errorDetail.value = ''
  result.value = null
  comparing.value = ''
  try {
    const { data } = await API.getAlbumCompletion(album.artist, album.title)
    if (mine !== request) return
    result.value = data
    pick.value = 0
    selected.value = missingKeys(data?.candidates?.[0])
    await nextTick()
    const first = rows.value.find((row) => row.other)
    comparing.value =
      open || (props.focus === 'other' && first ? first.key : '')
  } catch (err) {
    if (mine !== request) return
    failed.value = true
    errorDetail.value = String(err?.response?.data?.detail || '')
  } finally {
    if (mine === request) loading.value = false
  }
}

watch(
  () => props.open,
  (open) => {
    if (open) load()
    else request += 1
  },
  { immediate: true }
)

// Another edition: tick what that one is missing.
watch(pick, () => {
  selected.value = missingKeys(candidate.value)
  comparing.value = ''
})

function toggleCompare(row) {
  comparing.value = comparing.value === row.key ? '' : row.key
}

function failure(err) {
  ui.toast(err?.response?.data?.detail || t('toast.actionFailed'), {
    kind: 'error',
  })
}

// Keep mine: the file counts as the album's song from now on (until
// compared again), here and in the Doctor's check.
async function keep(row) {
  const file = row.other?.file
  if (!file || keeping.value) return
  keeping.value = true
  try {
    await API.keepAlbumVersion(file, {
      artist: props.album?.artist,
      album: props.album?.title,
      title: row.track.name,
    })
  } catch (err) {
    failure(err)
    return
  } finally {
    keeping.value = false
  }
  result.value = withKeptTrack(result.value, pick.value, row.index)
  comparing.value = ''
  emit('kept', file)
  ui.toast(t('completeAlbum.compare.keptToast', { title: row.track.name }), {
    kind: 'success',
    action: { label: t('common.undo'), run: () => forget(file, row.key) },
  })
}

// Offer the file for comparing again: the dialog asks the server anew
// (the album's editions are kept there, so no catalogue is asked).
async function forget(file, reopen = '') {
  if (!file || forgetting.value) return
  forgetting.value = file
  try {
    await API.forgetAlbumVersions({ files: [file] })
  } catch (err) {
    failure(err)
    return
  } finally {
    forgetting.value = ''
  }
  emit('forgot', file)
  if (props.open) await load({ open: reopen })
}

function compareAgain(row) {
  forget(row.track.library_file, row.key)
}

function toggle(key) {
  const next = new Set(selected.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  selected.value = next
}

// Replace audio works on the library file; this dialog steps aside for it
// first, so the two never hold the page (and the focus) at once.
async function replace(row) {
  emit('close')
  await nextTick()
  replaceAudio.open(row.other)
}

function searchYouTube() {
  const album = props.album
  emit('close')
  router.push({
    name: 'Search',
    params: { query: `${album.artist} ${album.title}` },
  })
}

async function download() {
  const list = songs.value
  if (!list.length || submitting.value) return
  submitting.value = true
  try {
    const count = await dm.fromSongs(list)
    emit('queued', count)
    const name = count === 1 ? list[0].name : props.album.title
    ui.toast(t('toast.queuedTracks', { count, name }), {
      kind: 'success',
      action: {
        label: t('nav.queue'),
        run: () => router.push({ name: 'Queue' }),
      },
    })
    emit('close')
  } catch (err) {
    ui.toast(err?.response?.data?.detail || t('toast.actionFailed'), {
      kind: 'error',
    })
  } finally {
    submitting.value = false
  }
}
</script>
