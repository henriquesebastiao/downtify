<template>
  <UiPanel
    v-if="left"
    :title="t('watchStats.leftTitle')"
    :description="t('watchStats.leftHint')"
  >
    <fieldset class="flex flex-col gap-1" :disabled="saving">
      <legend class="sr-only">{{ t('watchStats.leftTitle') }}</legend>
      <label
        v-for="mode in MODES"
        :key="mode"
        class="flex cursor-pointer items-start gap-2.5 rounded-control px-2 py-1.5 hover:bg-surface-2"
      >
        <input
          type="radio"
          class="mt-1 accent-accent"
          :name="`left-mode-${watchId}`"
          :value="mode"
          :checked="left.mode === mode"
          @change="choose(mode, $event)"
        />
        <span class="flex flex-col">
          <span class="text-sm text-fg">{{
            t(`listenbrainz.discovery.modes.${mode}`)
          }}</span>
          <span class="text-[12px] text-pretty text-muted">{{
            t(`listenbrainz.discovery.modeHints.${mode}`, {
              weeks: left.weeks,
              plays: KEEP_PLAYS,
            })
          }}</span>
        </span>
      </label>
    </fieldset>

    <div
      v-if="left.mode !== 'keep'"
      class="mt-3 flex flex-col gap-3 text-[12px]"
    >
      <UiInput
        class="w-48"
        type="number"
        min="1"
        max="52"
        inputmode="numeric"
        :label="t('listenbrainz.discovery.weeks')"
        :model-value="left.weeks"
        :disabled="saving"
        @change="setWeeks"
      />
      <p
        v-for="note in notes"
        :key="note"
        class="flex items-start gap-2 text-pretty text-warn"
        role="note"
      >
        <AppIcon name="alert" :size="14" class="mt-0.5 shrink-0" />
        <span>{{ t(`listenbrainz.discovery.notes.${note}`) }}</span>
      </p>
    </div>

    <p class="mt-3 text-[13px] text-muted">
      {{
        t('listenbrainz.discovery.counts', {
          out: left.out,
          kept: left.kept,
          trashed: left.trashed,
        })
      }}
    </p>
    <p v-if="error" class="mt-2 text-[13px] text-danger" role="alert">
      {{ error }}
    </p>

    <template v-if="left.out">
      <UiButton
        class="mt-3"
        size="sm"
        variant="secondary"
        icon="search"
        :loading="previewing"
        @click="loadPreview"
      >
        {{ t('watchStats.leftPreview') }}
      </UiButton>
      <div v-if="preview" class="mt-3" aria-live="polite">
        <p class="text-[12px] text-pretty text-muted">
          {{
            t('watchStats.leftPreviewHint', {
              mode: t(`listenbrainz.discovery.modes.${preview.mode}`),
            })
          }}
        </p>
        <ul class="mt-2 flex flex-col divide-y divide-line-2">
          <li
            v-for="song in preview.songs"
            :key="song.track_id"
            class="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2"
          >
            <span class="min-w-0 basis-full truncate text-sm sm:flex-1">
              {{ song.title }}
              <span v-if="song.artist" class="text-muted">
                · {{ song.artist }}</span
              >
            </span>
            <span class="flex items-center gap-2 text-[12px] text-muted">
              {{ t(`watchStats.leftReason.${song.reason}`) }}
              <UiBadge :tone="TONES[song.verdict]">{{
                t(`watchStats.leftVerdict.${song.verdict}`)
              }}</UiBadge>
            </span>
          </li>
        </ul>
        <p v-if="preview.more" class="mt-2 text-[12px] text-muted">
          {{ t('watchStats.leftMore', { count: preview.more }) }}
        </p>
      </div>
    </template>
  </UiPanel>
</template>

<script setup>
// A watch's page: what happens to songs that leave the watched playlist
// (GET/PATCH /api/monitor/playlists/{id}/left), and a preview of it. The
// choices are the ones of the ListenBrainz weekly playlists.
import { computed, ref, watch } from 'vue'
import AppIcon from '/src/components/ui/AppIcon.vue'
import UiBadge from '/src/components/ui/UiBadge.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiInput from '/src/components/ui/UiInput.vue'
import UiPanel from '/src/components/ui/UiPanel.vue'
import monitorAPI from '/src/model/monitor'
import { useUi } from '/src/model/ui'
import { useI18n } from '/src/i18n'

const props = defineProps({ watchId: { type: Number, required: true } })

const MODES = ['keep', 'unless_kept', 'unless_played']
const KEEP_PLAYS = 3
const TONES = { keep: 'neutral', trash: 'danger', wait: 'warn' }

const { t } = useI18n()
const ui = useUi()
const left = ref(null)
const saving = ref(false)
const error = ref('')
const preview = ref(null)
const previewing = ref(false)

// Why nothing would be removed yet.
const notes = computed(() => {
  const out = []
  if (!left.value.admin) out.push('notAdmin')
  else if (!left.value.trash_on) out.push('trashOff')
  if (!left.value.navidrome_on) out.push('noNavidrome')
  return out
})

watch(
  () => props.watchId,
  async (id) => {
    left.value = null
    preview.value = null
    error.value = ''
    try {
      const data = (await monitorAPI.getLeftSongs(id)).data
      if (id === props.watchId) left.value = data
    } catch {
      // The panel stays away; the rest of the page works without it.
    }
  },
  { immediate: true }
)

async function save(values) {
  saving.value = true
  error.value = ''
  try {
    left.value = (await monitorAPI.setLeftSongs(props.watchId, values)).data
    preview.value = null
  } catch (err) {
    error.value = err?.response?.data?.detail || t('toast.actionFailed')
  } finally {
    saving.value = false
  }
}

async function choose(mode, event) {
  if (left.value.mode === 'keep') {
    // From here on files are removed: asked for once.
    const ok = await ui.confirm({
      title: t('watchStats.leftConfirmTitle'),
      body: t('watchStats.leftConfirmBody', { count: left.value.out }),
      confirmLabel: t('watchStats.leftConfirm'),
      danger: true,
    })
    if (!ok) {
      const radios = event.target.closest('fieldset').querySelectorAll('input')
      for (const radio of radios) radio.checked = radio.value === 'keep'
      return
    }
  }
  await save({ mode })
}

function setWeeks(event) {
  const weeks = Number(event?.target?.value ?? event)
  if (!Number.isInteger(weeks) || weeks < 1 || weeks > 52) return
  if (weeks !== left.value.weeks) save({ weeks })
}

async function loadPreview() {
  // Before anything is chosen, show what the careful choice would do.
  const mode = left.value.mode === 'keep' ? 'unless_kept' : left.value.mode
  previewing.value = true
  error.value = ''
  try {
    const res = await monitorAPI.previewLeftSongs(props.watchId, mode)
    preview.value = { ...res.data, mode }
  } catch (err) {
    error.value = err?.response?.data?.detail || t('toast.actionFailed')
  } finally {
    previewing.value = false
  }
}
</script>
