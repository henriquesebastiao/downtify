<template>
  <div class="flex flex-col divide-y divide-line">
    <p
      v-if="allAvoided"
      data-all-avoided
      class="flex items-start gap-2 px-5 py-3 text-[13px] text-pretty text-warn"
      role="alert"
    >
      <AppIcon name="alert" :size="15" class="mt-0.5 shrink-0" />
      {{ t('settings.slskdLadderAllAvoided') }}
    </p>
    <SettingRow
      :label="t('settings.slskdLadderPreset')"
      :description="t('settings.slskdLadderPresetHint')"
    >
      <div class="flex flex-wrap gap-1.5">
        <button
          v-for="preset in presets"
          :key="preset.id"
          type="button"
          :data-preset="preset.id"
          class="h-9 rounded-control border px-3 text-[13px] font-semibold transition-colors duration-(--dur-fast) ease-out-soft disabled:cursor-default"
          :class="
            preset.id === currentPreset
              ? 'border-accent/50 bg-accent/12 text-accent'
              : preset.id === 'custom'
                ? 'border-dashed border-line-2 text-faint'
                : 'border-line-2 text-fg-3 hover:border-line-3 hover:bg-surface-2'
          "
          :aria-pressed="preset.id === currentPreset"
          :disabled="preset.id === 'custom'"
          @click="applyPreset(preset.id)"
        >
          {{ preset.label }}
        </button>
      </div>
    </SettingRow>

    <SettingRow
      :label="t('settings.slskdLadderBands')"
      :description="t('settings.slskdLadderBandsHint')"
      stacked
    >
      <ol class="flex w-full flex-col gap-1.5">
        <template v-for="band in LADDER_BANDS" :key="band">
          <li
            :data-band="band"
            class="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-[12px] border bg-bg px-3 py-2"
            :class="
              modelValue.bands[band]
                ? 'border-line-3'
                : 'border-line-2 opacity-60'
            "
          >
            <label class="flex min-w-0 flex-1 basis-40 items-center gap-2.5">
              <input
                type="checkbox"
                class="size-4 accent-[var(--color-accent)]"
                :checked="modelValue.bands[band]"
                :disabled="modelValue.bands[band] && tickedBands === 1"
                :title="
                  modelValue.bands[band] && tickedBands === 1
                    ? t('settings.slskdLadderKeepOne')
                    : undefined
                "
                @change="
                  update(toggleBand(modelValue, band, $event.target.checked))
                "
              />
              <span class="text-sm font-semibold text-fg">
                {{ bandLabel(band) }}
              </span>
              <span
                v-if="modelValue.bands[band]"
                class="rounded-full bg-surface-2 px-2 py-0.5 text-[11px] font-medium text-muted"
              >
                {{ stepLabel(stepOfBand(modelValue, band)) }}
              </span>
            </label>
            <span
              v-if="band === 'lossless' || band === 'unknown'"
              class="text-[13px] text-muted"
            >
              {{
                t(
                  band === 'lossless'
                    ? 'settings.slskdBandRangeLossless'
                    : 'settings.slskdBandRangeUnknown'
                )
              }}
            </span>
            <span
              v-else-if="band === 'trash'"
              class="tabular text-[13px] text-muted"
            >
              {{
                t('settings.slskdBandBelow', {
                  kbps: modelValue.band_floors.poor,
                })
              }}
            </span>
            <span
              v-else
              class="flex items-center gap-1.5 text-[13px] text-muted"
            >
              <span>MP3</span>
              <input
                type="number"
                inputmode="numeric"
                min="0"
                max="10000"
                :value="modelValue.band_floors[band]"
                :aria-label="
                  t('settings.slskdBandFromLabel', {
                    band: bandLabel(band),
                  })
                "
                class="tabular h-8 w-16 rounded-control border border-line-3 bg-bg px-2 text-[13px] text-fg outline-none focus:border-accent"
                @change="onFloorChange(band, $event)"
              />
              <span class="tabular">
                {{
                  bandRange(modelValue, band).to === null
                    ? t('settings.slskdBandAndUp')
                    : t('settings.slskdBandUpTo', {
                        kbps: bandRange(modelValue, band).to,
                      })
                }}
              </span>
            </span>
          </li>

          <li
            v-for="line in linesAfter(band)"
            :key="`line-${line}`"
            :data-line="line"
            class="flex items-center gap-2 px-1"
          >
            <span
              class="h-px flex-1"
              :class="line === 'youtube' ? 'bg-danger/50' : 'bg-accent/50'"
              aria-hidden="true"
            />
            <span
              class="flex items-center gap-1.5 text-[12px] font-semibold"
              :class="line === 'youtube' ? 'text-danger' : 'text-accent'"
            >
              <AppIcon v-if="line === 'youtube'" name="youtube" :size="14" />
              {{ lineLabel(line) }}
            </span>
            <span
              class="h-px flex-1"
              :class="line === 'youtube' ? 'bg-danger/50' : 'bg-accent/50'"
              aria-hidden="true"
            />
            <button
              type="button"
              data-move="up"
              class="inline-flex size-8 items-center justify-center rounded-control text-muted transition-colors duration-(--dur-fast) ease-out-soft hover:bg-surface-2 hover:text-fg disabled:opacity-40"
              :aria-label="t('settings.slskdLineUp', { line: lineLabel(line) })"
              :title="t('settings.slskdLineUp', { line: lineLabel(line) })"
              :disabled="lineAt(line) === 0"
              @click="update(moveLine(modelValue, line, -1))"
            >
              <AppIcon name="chevron-up" :size="16" />
            </button>
            <button
              type="button"
              data-move="down"
              class="inline-flex size-8 items-center justify-center rounded-control text-muted transition-colors duration-(--dur-fast) ease-out-soft hover:bg-surface-2 hover:text-fg disabled:opacity-40"
              :aria-label="
                t('settings.slskdLineDown', { line: lineLabel(line) })
              "
              :title="t('settings.slskdLineDown', { line: lineLabel(line) })"
              :disabled="lineAt(line) === LADDER_BANDS.length - 1"
              @click="update(moveLine(modelValue, line, 1))"
            >
              <AppIcon name="chevron-down" :size="16" />
            </button>
          </li>

          <li
            v-if="band === 'mid'"
            data-youtube-marker
            class="rounded-[12px] border border-dashed border-line-3 px-3 py-2 text-[13px] text-muted"
          >
            <details>
              <summary
                class="flex cursor-pointer list-none items-center gap-2 font-semibold text-fg-3 [&::-webkit-details-marker]:hidden"
              >
                <AppIcon name="info" :size="14" class="text-faint" />
                {{ t('settings.slskdYoutubeMarker') }}
              </summary>
              <ul class="mt-2 flex list-disc flex-col gap-1 pl-5 text-pretty">
                <li>{{ t('settings.slskdYoutubeWhat') }}</li>
                <li>{{ t('settings.slskdYoutubeAfter') }}</li>
                <li>{{ t('settings.slskdYoutubeSo') }}</li>
              </ul>
            </details>
          </li>
        </template>
      </ol>
      <p
        v-if="modelValue.order === 'format'"
        class="text-[13px] text-pretty text-muted"
      >
        {{ t('settings.slskdLadderFormatFirst') }}
      </p>
    </SettingRow>

    <SettingRow
      :label="t('settings.slskdLadderFormats')"
      :description="t('settings.slskdLadderFormatsHint')"
      stacked
    >
      <ol class="flex w-full flex-col gap-1.5">
        <li
          v-for="(row, i) in rows"
          :key="row.format"
          :data-format="row.format"
          class="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-[12px] border bg-bg px-3 py-2"
          :class="row.on ? 'border-line-3' : 'border-line-2 opacity-60'"
        >
          <label class="flex min-w-0 flex-1 basis-40 items-center gap-2.5">
            <input
              type="checkbox"
              class="size-4 accent-[var(--color-accent)]"
              :checked="row.on"
              :disabled="row.on && modelValue.formats.length === 1"
              :title="
                row.on && modelValue.formats.length === 1
                  ? t('settings.slskdLadderKeepOne')
                  : undefined
              "
              @change="
                update(
                  toggleFormat(modelValue, row.format, $event.target.checked)
                )
              "
            />
            <span
              class="text-display tabular flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold"
              :class="
                row.on ? 'bg-accent/12 text-accent' : 'bg-surface-2 text-faint'
              "
              >{{ row.on ? i + 1 : '–' }}</span
            >
            <span class="text-sm font-semibold text-fg">
              {{ ladderFormatLabel(row.format) }}
            </span>
          </label>
          <div class="ml-auto flex items-center">
            <button
              type="button"
              data-move="up"
              class="inline-flex size-8 items-center justify-center rounded-control text-muted transition-colors duration-(--dur-fast) ease-out-soft hover:bg-surface-2 hover:text-fg disabled:opacity-40"
              :aria-label="
                t('settings.slskdFormatUp', {
                  format: ladderFormatLabel(row.format),
                })
              "
              :title="
                t('settings.slskdFormatUp', {
                  format: ladderFormatLabel(row.format),
                })
              "
              :disabled="!row.on || i === 0"
              @click="update(moveFormat(modelValue, row.format, -1))"
            >
              <AppIcon name="chevron-up" :size="16" />
            </button>
            <button
              type="button"
              data-move="down"
              class="inline-flex size-8 items-center justify-center rounded-control text-muted transition-colors duration-(--dur-fast) ease-out-soft hover:bg-surface-2 hover:text-fg disabled:opacity-40"
              :aria-label="
                t('settings.slskdFormatDown', {
                  format: ladderFormatLabel(row.format),
                })
              "
              :title="
                t('settings.slskdFormatDown', {
                  format: ladderFormatLabel(row.format),
                })
              "
              :disabled="!row.on || i === modelValue.formats.length - 1"
              @click="update(moveFormat(modelValue, row.format, 1))"
            >
              <AppIcon name="chevron-down" :size="16" />
            </button>
          </div>
          <p
            v-if="row.on && avoided.includes(row.format)"
            class="flex w-full items-center gap-1.5 text-[12px] text-warn"
            role="status"
          >
            <AppIcon name="alert" :size="13" />
            {{ t('settings.slskdLadderAvoidedWarning') }}
          </p>
          <p v-if="row.format === 'opus'" class="w-full text-[12px] text-muted">
            {{ t('settings.slskdLadderOpusNote') }}
          </p>
        </li>
      </ol>
      <p class="text-[13px] text-pretty text-muted">
        {{ t('settings.slskdLadderAvoidNote') }}
        <button
          type="button"
          class="font-semibold text-accent hover:underline"
          @click="$emit('show-avoid')"
        >
          {{ t('settings.slskdLadderAvoidLink') }}
        </button>
      </p>
    </SettingRow>

    <SettingRow
      :label="t('settings.slskdLadderPerFormat')"
      :description="t('settings.slskdLadderPerFormatHint')"
      stacked
    >
      <button
        type="button"
        data-action="per-format"
        class="inline-flex h-9 items-center gap-1.5 self-start rounded-control border border-line-2 px-3 text-[13px] font-semibold text-fg-3 transition-colors duration-(--dur-fast) ease-out-soft hover:border-line-3 hover:bg-surface-2"
        :aria-expanded="perFormat ? 'true' : 'false'"
        @click="perFormat = !perFormat"
      >
        <AppIcon :name="perFormat ? 'chevron-up' : 'chevron-down'" :size="15" />
        {{
          perFormat
            ? t('settings.slskdLadderPerFormatHide')
            : t('settings.slskdLadderPerFormat')
        }}
      </button>
      <div v-if="perFormat" data-format-table class="w-full overflow-x-auto">
        <table class="w-full text-[13px]">
          <thead>
            <tr class="text-left text-muted">
              <th class="py-1.5 pr-3 font-semibold">
                {{ t('settings.slskdLadderFormatCol') }}
              </th>
              <th
                v-for="band in EDITABLE_FLOOR_BANDS"
                :key="band"
                class="px-1.5 py-1.5 font-semibold"
              >
                {{ bandLabel(band) }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="format in LOSSY_FORMATS" :key="format">
              <th class="py-1 pr-3 text-left font-semibold text-fg">
                {{ ladderFormatLabel(format) }}
              </th>
              <td
                v-for="band in EDITABLE_FLOOR_BANDS"
                :key="band"
                class="px-1.5 py-1"
              >
                <input
                  type="number"
                  inputmode="numeric"
                  min="0"
                  max="10000"
                  :data-cell="`${format}:${band}`"
                  :value="overrideOf(modelValue, format, band)"
                  :placeholder="String(naturalFloor(modelValue, format, band))"
                  :aria-label="
                    t('settings.slskdLadderCellLabel', {
                      format: ladderFormatLabel(format),
                      band: bandLabel(band),
                    })
                  "
                  class="tabular h-8 w-20 rounded-control border border-line-3 bg-bg px-2 text-fg outline-none placeholder:text-faint focus:border-accent"
                  @change="
                    update(
                      setOverride(modelValue, format, band, $event.target.value)
                    )
                  "
                />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </SettingRow>
  </div>
</template>

<script setup>
// The slskd quality ladder: bands best to worst with a tick each, the
// "search harder" and "YouTube" lines between them, the format order and
// the per-format table. Every number in the band list means "sounds like
// MP3 at this bitrate" (downtify/sources/quality_ladder.py).
import { computed, ref } from 'vue'
import AppIcon from '/src/components/ui/AppIcon.vue'
import SettingRow from './SettingRow.vue'
import { useI18n } from '/src/i18n'
import { DEFAULT_SLSKD_LADDER } from '/src/model/settings'
import {
  EDITABLE_FLOOR_BANDS,
  LADDER_BANDS,
  LOSSY_FORMATS,
  avoidedFormats,
  bandRange,
  formatRows,
  ladderFormatLabel,
  matchingPreset,
  moveFormat,
  moveLine,
  naturalFloor,
  overrideOf,
  presetLadder,
  setFloor,
  setOverride,
  stepOfBand,
  toggleBand,
  toggleFormat,
} from '/src/lib/slskdLadder'

const props = defineProps({
  modelValue: { type: Object, required: true },
  // The global "Formats to avoid" (settings.avoid_formats).
  avoidFormats: { type: Array, default: () => [] },
})
const emit = defineEmits(['update:modelValue', 'show-avoid'])
const { t } = useI18n()
const perFormat = ref(false)

const presets = computed(() => [
  { id: 'lossy', label: t('settings.slskdLadderPresetLossy') },
  { id: 'lossless', label: t('settings.slskdLadderPresetLossless') },
  { id: 'custom', label: t('settings.slskdLadderPresetCustom') },
])
const currentPreset = computed(() =>
  matchingPreset(props.modelValue, DEFAULT_SLSKD_LADDER)
)
const tickedBands = computed(
  () => Object.values(props.modelValue.bands).filter(Boolean).length
)
const rows = computed(() => formatRows(props.modelValue))
const avoided = computed(() =>
  avoidedFormats(props.modelValue, props.avoidFormats)
)

function update(next) {
  emit('update:modelValue', next)
}

// Every ticked format is globally avoided: slskd can never pick a file.
const allAvoided = computed(
  () =>
    props.modelValue.formats.length > 0 &&
    avoided.value.length === props.modelValue.formats.length
)

// A cleared, unreadable or clamped value shows what was kept.
function onFloorChange(band, event) {
  const next = setFloor(props.modelValue, band, event.target.value)
  event.target.value = next.band_floors[band]
  update(next)
}

function applyPreset(id) {
  if (id === 'custom') return
  update(presetLadder(id, props.modelValue, DEFAULT_SLSKD_LADDER))
}

function lineAt(line) {
  return LADDER_BANDS.indexOf(
    line === 'youtube'
      ? props.modelValue.youtube_after
      : props.modelValue.harder_after
  )
}

// The lines drawn right after `band`: the harder line first.
function linesAfter(band) {
  const out = []
  if (props.modelValue.harder_after === band) out.push('harder')
  if (props.modelValue.youtube_after === band) out.push('youtube')
  return out
}

function cap(word) {
  return word.charAt(0).toUpperCase() + word.slice(1)
}

function bandLabel(band) {
  return t(`settings.slskdBand${cap(band)}`)
}

function stepLabel(step) {
  return t(`settings.slskdStep${cap(step)}`)
}

function lineLabel(line) {
  return line === 'youtube'
    ? t('settings.slskdLineYoutube')
    : t('settings.slskdLineHarder')
}
</script>
