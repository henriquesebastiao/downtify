<template>
  <DoctorSection
    id="albums"
    :title="t('doctor.albums.title')"
    :description="t('doctor.albums.hint')"
    :status="badge.text"
    :status-tone="badge.tone"
    :stale="stale && Boolean(found)"
    :busy="busy"
    @recheck="scan"
  >
    <div class="flex flex-col gap-3 px-5 py-4">
      <div class="flex flex-wrap items-center gap-x-5 gap-y-3">
        <div class="flex items-center gap-2 text-[13px] text-fg">
          <span>{{ t('doctor.albums.scope') }}</span>
          <UiSelect
            v-model="minSongs"
            :options="scopes"
            :label="t('doctor.albums.scope')"
            size="sm"
          />
        </div>
        <label
          class="flex cursor-pointer items-center gap-2 text-[13px] text-fg"
        >
          <input
            v-model="compilations"
            type="checkbox"
            class="size-4 accent-[var(--color-accent)]"
            :disabled="busy"
          />
          {{ t('doctor.albums.compilations') }}
        </label>
      </div>
      <p class="text-[13px] text-pretty text-muted">
        {{ t('doctor.albums.scopeHint') }}
      </p>
      <div>
        <UiButton
          icon="search"
          :loading="runningKind === 'albums'"
          :disabled="busy"
          @click="scan"
        >
          {{ t('doctor.albums.check') }}
        </UiButton>
      </div>
    </div>

    <template v-if="found">
      <div class="flex flex-col gap-2 px-5 py-4 text-[13px]">
        <p class="text-fg">
          {{ t('doctor.albums.checked', { count: checked, when: checkedAt }) }}
        </p>
        <div v-if="counts.length" class="flex flex-wrap gap-2">
          <UiBadge
            v-for="[key, count] in counts"
            :key="key"
            :tone="key === 'incomplete' ? 'warn' : 'neutral'"
          >
            {{ t(`doctor.albums.count.${key}`, { count }) }}
          </UiBadge>
        </div>
        <p class="tabular text-muted">
          {{
            t('doctor.albums.lookups', {
              looked: found.lookups?.looked_up || 0,
              kept: found.lookups?.kept || 0,
            })
          }}
        </p>
        <p v-if="found.cancelled" class="text-muted">
          {{ t('doctor.albums.stopped', { count: found.counts?.left || 0 }) }}
        </p>
        <p v-if="failedNames" class="text-warn">
          {{ t('doctor.albums.failedHint', { names: failedNames }) }}
        </p>
        <p v-if="capped" class="text-muted">
          {{ t('doctor.albums.capped', { count: albums.length }) }}
        </p>
        <CheckLine
          v-if="!albums.length && !found.counts?.incomplete"
          :ok="true"
          :text="t('doctor.albums.none')"
        />
      </div>

      <template v-if="albums.length">
        <div
          class="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-[13px]"
        >
          <label class="flex cursor-pointer items-center gap-2 text-fg">
            <input
              type="checkbox"
              class="size-4 accent-[var(--color-accent)]"
              :checked="allPicked"
              :indeterminate="picked.size > 0 && !allPicked"
              :disabled="busy || !open.length"
              @change="pickAll($event.target.checked)"
            />
            {{ t('doctor.albums.selectAll', { count: open.length }) }}
          </label>
          <p class="text-muted">{{ t('doctor.albums.selectHint') }}</p>
        </div>
        <div
          class="flex flex-col divide-y divide-line"
          role="list"
          :aria-label="t('doctor.albums.listLabel')"
        >
          <IncompleteAlbumRow
            v-for="album in albums.slice(0, shown)"
            :key="album.key"
            role="listitem"
            :album="album"
            :selected="picked.has(album.key)"
            :busy="busy"
            @select="(on) => pick(album, on)"
            @review="review(album)"
            @ignore="ignore(album)"
          />
        </div>
        <div v-if="albums.length > shown" class="px-5 pb-4">
          <UiButton variant="plain" size="sm" @click="shown += PAGE">
            {{ t('doctor.showMore') }}
          </UiButton>
        </div>
      </template>

      <SettingRow
        v-if="found.counts?.ignored"
        :label="t('doctor.albums.ignored', { count: found.counts.ignored })"
      >
        <UiButton size="sm" variant="ghost" :disabled="busy" @click="listAgain">
          {{ t('doctor.albums.listAgain') }}
        </UiButton>
      </SettingRow>

      <!-- Floats above the phone's bottom bar and the mini player, like
           the duplicate songs' "Merge N groups" bar. -->
      <Transition name="float-bar">
        <div
          v-if="selection.albums"
          class="sticky z-20 mx-3 my-2 flex flex-wrap items-center justify-between gap-3 rounded-panel border border-line-3 bg-surface-2/95 py-3 pr-3 pl-5 shadow-float backdrop-blur-xl"
          :class="
            hasTrack
              ? 'bottom-[calc(10rem+env(safe-area-inset-bottom))] md:bottom-28'
              : 'bottom-[calc(5.75rem+env(safe-area-inset-bottom))] md:bottom-6'
          "
        >
          <p class="text-[13px] text-fg">
            {{
              t('doctor.albums.selected', {
                count: selection.albums,
                songs: selection.songs,
              })
            }}
          </p>
          <div class="flex flex-wrap justify-end gap-2">
            <UiButton variant="ghost" size="sm" @click="pickAll(false)">
              {{ t('doctor.dupeSelectNone') }}
            </UiButton>
            <UiButton
              variant="primary"
              size="sm"
              icon="download"
              :loading="downloading"
              :disabled="busy"
              @click="downloadPicked"
            >
              {{ t('doctor.albums.download', { count: selection.songs }) }}
            </UiButton>
          </div>
        </div>
      </Transition>
    </template>

    <CompleteAlbumDialog
      :open="Boolean(reviewing)"
      :album="reviewing"
      @close="reviewing = null"
      @queued="reviewed"
    />
  </DoctorSection>
</template>

<script setup>
// Incomplete albums (issue #724): every library album missing songs, from
// the Doctor's `albums` check - see lib/incompleteAlbums.js and
// downtify/doctor/incomplete_albums.py. Review opens an album's Complete
// album dialog; the albums ticked here download what they lack in one go.
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import API from '/src/model/api'
import { useI18n } from '/src/i18n'
import { useUi } from '/src/model/ui'
import { usePlayer } from '/src/model/player'
import {
  albumsBadge,
  checkedCount,
  downloadPayload,
  downloadToast,
  markQueued,
  pickable,
  scopeOptions,
  selectionCounts,
  stillPicked,
  summaryCounts,
  withoutAlbums,
} from '/src/lib/incompleteAlbums'
import UiBadge from '/src/components/ui/UiBadge.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiSelect from '/src/components/ui/UiSelect.vue'
import SettingRow from '/src/components/settings/SettingRow.vue'
import CheckLine from '/src/components/maintenance/doctor/CheckLine.vue'
import DoctorSection from '/src/components/maintenance/doctor/DoctorSection.vue'
import IncompleteAlbumRow from '/src/components/maintenance/doctor/IncompleteAlbumRow.vue'
import CompleteAlbumDialog from '/src/components/library/CompleteAlbumDialog.vue'

const props = defineProps({
  // The last check (doctor_routes._albums_found), or null.
  found: { type: Object, default: null },
  busy: { type: Boolean, default: false },
  runningKind: { type: String, default: '' },
  stale: { type: Boolean, default: false },
})
const emit = defineEmits(['scan', 'update:found'])
const { t, locale } = useI18n()
const ui = useUi()
const router = useRouter()
const player = usePlayer()
// The mini player is showing: the floating bar goes above it.
const hasTrack = computed(() => !!player.currentTrack.value)

const PAGE = 25
const shown = ref(PAGE)
const minSongs = ref(1)
const compilations = ref(false)
const picked = ref(new Set())
const reviewing = ref(null)
const downloading = ref(false)

const scopes = computed(() => scopeOptions(t))
const albums = computed(() => props.found?.albums || [])
const open = computed(() => pickable(albums.value))
const selection = computed(() => selectionCounts(albums.value, picked.value))
const allPicked = computed(
  () => open.value.length > 0 && selection.value.albums === open.value.length
)
const badge = computed(() => albumsBadge(props.found, t))
// More incomplete albums than the check lists (the closest to complete).
const capped = computed(
  () => (props.found?.counts?.incomplete || 0) > albums.value.length
)
const counts = computed(() => summaryCounts(props.found))
const checked = computed(() => checkedCount(props.found))
const checkedAt = computed(() => {
  try {
    return new Date(props.found?.scanned_at).toLocaleString(locale.value)
  } catch {
    return props.found?.scanned_at || ''
  }
})
const failedNames = computed(() =>
  (props.found?.failed || [])
    .slice(0, 10)
    .map((album) => `${album.artist} — ${album.title}`)
    .join(', ')
)

// A new check: start from its scope, at the top of its list.
watch(
  () => props.found?.scanned_at,
  () => {
    shown.value = PAGE
    const scope = props.found?.scope
    if (scope) {
      minSongs.value = scope.min_songs || 1
      compilations.value = Boolean(scope.compilations)
    }
  },
  { immediate: true }
)
// Albums queued or set aside leave the selection.
watch(albums, (list) => {
  picked.value = stillPicked(picked.value, list)
})

function scan() {
  emit('scan', {
    min_songs: Number(minSongs.value) || 1,
    compilations: compilations.value,
  })
}

function pick(album, on) {
  const next = new Set(picked.value)
  if (on) next.add(album.key)
  else next.delete(album.key)
  picked.value = next
}

// Every album the check listed, not only those shown so far.
function pickAll(on) {
  picked.value = on ? new Set(open.value.map((a) => a.key)) : new Set()
}

function review(album) {
  reviewing.value = { artist: album.artist, title: album.title }
}

// Songs queued from the Complete album dialog: the row says so until the
// next check.
function reviewed(count) {
  const album = reviewing.value
  const row = albums.value.find(
    (a) => a.artist === album?.artist && a.title === album?.title
  )
  if (row && count)
    emit('update:found', markQueued(props.found, { [row.key]: count }))
}

function errorOf(err) {
  const detail = err?.response?.data?.detail
  const code = typeof detail === 'object' ? detail?.code : ''
  if (code) return t(`doctor.error.${code}`)
  return typeof detail === 'string' ? detail : t('toast.actionFailed')
}

async function ignore(album) {
  try {
    await API.doctorAlbumsIgnore([{ artist: album.artist, album: album.title }])
  } catch (err) {
    ui.toast(errorOf(err), { kind: 'error' })
    return
  }
  emit('update:found', withoutAlbums(props.found, [album.key]))
  ui.toast(t('doctor.albums.ignoredToast', { album: album.title }))
}

async function listAgain() {
  try {
    await API.doctorAlbumsIgnoreReset()
  } catch (err) {
    ui.toast(errorOf(err), { kind: 'error' })
    return
  }
  scan()
}

async function downloadPicked() {
  const { albums: count, songs } = selection.value
  if (!count || downloading.value) return
  const ok = await ui.confirm({
    title: t('doctor.albums.downloadTitle'),
    body: t('doctor.albums.downloadBody', { count, songs }),
    confirmLabel: t('doctor.albums.downloadConfirm'),
  })
  if (!ok) return
  const payload = downloadPayload(albums.value, picked.value)
  downloading.value = true
  try {
    const { data } = await API.doctorAlbumsDownload(payload)
    if (data.queued) {
      emit('update:found', markQueued(props.found, data.album_songs || {}))
    }
    picked.value = new Set()
    const { text, kind } = downloadToast(data, t)
    ui.toast(text, {
      kind,
      action: data.queued
        ? { label: t('nav.queue'), run: () => router.push({ name: 'Queue' }) }
        : null,
    })
  } catch (err) {
    ui.toast(errorOf(err), { kind: 'error' })
  } finally {
    downloading.value = false
  }
}
</script>
