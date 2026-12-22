<template>
  <UiModal
    :open="open"
    :title="t('upgrade.videoFlaggedTitle')"
    :description="t('upgrade.videoFlaggedHint')"
    width="sm:max-w-2xl"
    @close="$emit('close')"
  >
    <Transition name="reveal" mode="out-in">
      <!-- Asking for the list: rows shaped like the ones coming. -->
      <UiSkeletonRows
        v-if="!loaded && !error"
        key="skeleton"
        :count="4"
        cover="size-4"
        :label="t('upgrade.videoFlaggedTitle')"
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
        <label
          v-if="flagged.length"
          class="flex items-center gap-3 px-1 text-[13px] text-muted"
        >
          <input
            type="checkbox"
            class="size-4 shrink-0 accent-accent"
            :checked="allPicked"
            :indeterminate.prop="picked.length > 0 && !allPicked"
            @change="pickAll($event.target.checked)"
          />
          <span class="min-w-0 flex-1">
            {{ t('upgrade.videoSelectAll', { count: flagged.length }) }}
          </span>
          <span class="font-semibold text-fg" aria-live="polite">
            {{ t('upgrade.videoSelected', { count: picked.length }) }}
          </span>
        </label>
        <p v-else class="py-6 text-center text-sm text-muted" role="status">
          {{ t('upgrade.videoFlaggedNone') }}
        </p>
        <ul class="flex flex-col divide-y divide-line-2">
          <li
            v-for="row in visible"
            :key="row.file"
            class="flex items-center gap-3 px-1 py-2.5"
          >
            <input
              :id="`flagged-${row.file}`"
              v-model="picked"
              type="checkbox"
              :value="row.file"
              class="size-4 shrink-0 accent-accent"
            />
            <label
              :for="`flagged-${row.file}`"
              class="min-w-0 flex-1 cursor-pointer"
            >
              <span class="block truncate text-sm font-semibold text-fg">
                {{ row.song_title || row.file }}
                <span class="font-normal text-muted">
                  {{ songDetails(row) }}
                </span>
              </span>
              <span class="block truncate text-[13px] text-muted">
                {{ row.video_title || row.video_id }}
              </span>
            </label>
            <UiBadge v-if="flaggedReason(row.kind)" tone="warn">
              {{ t(flaggedReason(row.kind)) }}
            </UiBadge>
            <UiIconButton
              icon="film"
              :label="
                t('upgrade.videoChoose', { name: row.song_title || row.file })
              "
              :disabled="!!busy"
              @click="choose(row)"
            />
            <a
              v-if="row.video_id"
              :href="`https://www.youtube.com/watch?v=${row.video_id}`"
              target="_blank"
              rel="noopener noreferrer"
              class="press transition-press grid size-9 shrink-0 place-items-center rounded-full text-muted hover:bg-surface-2 hover:text-fg"
              :aria-label="
                t('upgrade.videoWatch', { name: row.video_title || row.file })
              "
              :title="
                t('upgrade.videoWatch', { name: row.video_title || row.file })
              "
            >
              <AppIcon name="youtube" :size="18" />
            </a>
          </li>
        </ul>
        <UiButton
          v-if="hidden"
          variant="ghost"
          class="self-center"
          @click="limit += PAGE"
        >
          {{ t('upgrade.videoShowMore', { count: hidden }) }}
        </UiButton>
      </div>
    </Transition>
    <template #footer>
      <UiButton
        variant="ghost"
        icon="check"
        :disabled="!picked.length || !!busy"
        :loading="busy === 'keep'"
        @click="keep"
      >
        {{ t('upgrade.videoKeep') }}
      </UiButton>
      <UiButton
        variant="ghost"
        icon="trash"
        :disabled="!picked.length || !!busy"
        :loading="busy === 'remove'"
        @click="remove(false)"
      >
        {{ t('upgrade.videoRemove') }}
      </UiButton>
      <UiButton
        variant="primary"
        icon="search"
        :disabled="!picked.length || !!busy"
        :loading="busy === 'lookup'"
        @click="remove(true)"
      >
        {{ t('upgrade.videoLookAgain', { count: picked.length }) }}
      </UiButton>
    </template>
  </UiModal>
</template>

<script setup>
// The saved music videos a check found are not their song's (Maintenance
// → Upgrade library): a playthrough, or the song's audio with a picture.
// The admin removes them, removes them to look for another, or keeps
// them as they are.
import { computed, ref, watch } from 'vue'

import AppIcon from '/src/components/ui/AppIcon.vue'
import UiBadge from '/src/components/ui/UiBadge.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiIconButton from '/src/components/ui/UiIconButton.vue'
import UiModal from '/src/components/ui/UiModal.vue'
import UiSkeletonRows from '/src/components/ui/UiSkeletonRows.vue'
import { flaggedReason, pickFiles } from '/src/lib/upgrade'
import { normalizeTrack } from '/src/lib/library'
import API from '/src/model/api'
import { useChooseMusicVideo } from '/src/model/chooseMusicVideo'
import { useI18n } from '/src/i18n'

const props = defineProps({ open: { type: Boolean, default: false } })
// `lookup`: the songs whose video was just removed, to look for another.
// `changed`: the list got shorter here.
const emit = defineEmits(['close', 'lookup', 'changed'])

const { t } = useI18n()

const PAGE = 100

const flagged = ref([])
const loaded = ref(false)
const error = ref('')
const picked = ref([])
const limit = ref(PAGE)
// The action under way: 'keep', 'remove' or 'lookup'.
const busy = ref('')
const actionError = ref('')

const visible = computed(() => flagged.value.slice(0, limit.value))
const hidden = computed(() => Math.max(0, flagged.value.length - limit.value))
const allPicked = computed(
  () => flagged.value.length > 0 && picked.value.length === flagged.value.length
)

function songDetails(row) {
  const parts = [row.song_artist, row.album].filter(Boolean)
  return parts.length ? `· ${parts.join(' · ')}` : ''
}

function pickAll(on) {
  picked.value = pickFiles(
    picked.value,
    flagged.value.map((row) => row.file),
    on
  )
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
    const { data } = await API.getFlaggedMusicVideos()
    if (request !== asked) return
    flagged.value = data?.flagged || []
    loaded.value = true
  } catch (err) {
    if (request === asked) error.value = failure(err)
  }
}

function drop(files) {
  const gone = new Set(files)
  flagged.value = flagged.value.filter((row) => !gone.has(row.file))
  picked.value = []
  emit('changed')
}

async function act(name, call) {
  const files = [...picked.value]
  if (!files.length) return
  busy.value = name
  actionError.value = ''
  try {
    await call({ files })
    drop(files)
    return files
  } catch (err) {
    actionError.value = failure(err)
    return null
  } finally {
    busy.value = ''
  }
}

const keep = () => act('keep', API.keepFlaggedMusicVideos)

// The right video, picked by hand: a chosen video is kept, so the row goes.
const chooser = useChooseMusicVideo()
function choose(row) {
  chooser.open(
    normalizeTrack({
      file: row.file,
      title: row.song_title,
      artist: row.song_artist,
      album: row.album,
    }),
    { onSaved: (file) => drop([file]) }
  )
}

async function remove(lookAgain) {
  const files = await act(
    lookAgain ? 'lookup' : 'remove',
    API.removeFlaggedMusicVideos
  )
  if (files && lookAgain) emit('lookup', files)
}

watch(
  () => props.open,
  (open) => {
    if (!open) return
    picked.value = []
    limit.value = PAGE
    actionError.value = ''
    load()
  },
  { immediate: true }
)
</script>
