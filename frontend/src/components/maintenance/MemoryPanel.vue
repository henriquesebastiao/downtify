<template>
  <div class="flex flex-col gap-4 p-5">
    <div v-if="percent !== null" class="flex flex-col gap-2">
      <p class="tabular text-sm text-fg">
        {{
          t('maintenance.memoryOf', {
            used: formatBytes(memory.used),
            budget: formatBytes(memory.budget),
          })
        }}
        <span v-if="memory.limit" class="text-muted">
          ·
          {{ t('maintenance.limitOf', { limit: formatBytes(memory.limit) }) }}
        </span>
      </p>
      <UiProgress :value="percent" :height="8" :color="barColor" />
      <p v-if="memory.level === 'hold'" class="text-[13px] text-danger">
        {{ t('maintenance.levelHold') }}
      </p>
      <p v-else-if="memory.level === 'careful'" class="text-[13px] text-warn">
        {{ t('maintenance.levelCareful') }}
      </p>
    </div>
    <p v-else class="text-sm text-muted">
      {{ t('maintenance.unreadable') }}
    </p>
    <p v-if="sourceText" class="text-[12px] text-faint">{{ sourceText }}</p>

    <div class="flex flex-col gap-2">
      <UiSegmented
        v-model="mode"
        :options="modeOptions"
        show-labels
        class="w-fit"
      />
      <div v-if="mode === 'manual'" class="flex flex-wrap items-end gap-2">
        <UiInput
          v-model="gb"
          type="number"
          :min="0.1"
          :max="1024"
          :step="0.1"
          inputmode="decimal"
          suffix="GB"
          :aria-label="t('maintenance.budgetLabel')"
          class="w-40"
        />
        <UiButton
          variant="primary"
          :loading="saving"
          :disabled="!changed"
          @click="save"
        >
          {{ t('maintenance.save') }}
        </UiButton>
      </div>
      <p v-if="mode === 'auto'" class="text-[13px] text-muted">
        {{ t('maintenance.autoHint') }}
      </p>
    </div>

    <div class="flex flex-col gap-2 border-t border-line pt-4">
      <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
        <p class="text-sm font-semibold text-fg">
          {{ t('maintenance.recommended', { gb: recommendation.gb }) }}
        </p>
        <button
          type="button"
          class="text-[13px] font-semibold text-accent hover:underline"
          :aria-expanded="why"
          @click="why = !why"
        >
          {{ t('maintenance.why') }}
        </button>
      </div>
      <ul v-if="why" class="flex flex-col gap-1 text-[13px] text-muted">
        <li v-for="part in parts" :key="part.key">
          {{ t(`maintenance.part_${part.key}`, { gb: part.gb }) }}
        </li>
      </ul>
      <p
        v-if="recommendation.measured_gb"
        class="text-[13px] text-muted"
        data-test="measured"
      >
        {{
          t('maintenance.measured', {
            gb: recommendation.measured_gb,
            highest: formatBytes(recommendation.highest),
          })
        }}
      </p>
    </div>

    <div class="flex flex-col gap-2 border-t border-line pt-4">
      <p class="text-sm font-semibold text-fg">
        {{ t('maintenance.usageTitle') }}
      </p>
      <p v-if="!rows.length" class="text-[13px] text-muted">
        {{ t('maintenance.usageEmpty') }}
      </p>
      <div v-else class="overflow-x-auto">
        <table class="w-full text-[13px]" data-test="usage">
          <thead>
            <tr class="text-left text-faint">
              <th class="py-1 pr-3 font-medium">
                {{ t('maintenance.usageTask') }}
              </th>
              <th class="py-1 pr-3 font-medium">
                {{ t('maintenance.usageAverage') }}
              </th>
              <th class="py-1 pr-3 font-medium">
                {{ t('maintenance.usagePeak') }}
              </th>
              <th class="py-1 pr-3 font-medium">
                {{ t('maintenance.usageHighest') }}
              </th>
              <th class="py-1 font-medium">
                {{ t('maintenance.usageRuns') }}
              </th>
            </tr>
          </thead>
          <tbody class="tabular">
            <tr
              v-for="row in rows"
              :key="row.key"
              class="border-t border-line text-fg"
            >
              <td class="py-1.5 pr-3">
                {{ row.job ? row.label : t(`maintenance.usage_${row.key}`) }}
                <span v-if="row.running" class="text-accent">
                  ·
                  {{ t('maintenance.usageNow', { now: formatBytes(row.now) }) }}
                </span>
              </td>
              <td class="py-1.5 pr-3">{{ formatBytes(row.average) }}</td>
              <td class="py-1.5 pr-3">
                {{ formatBytes(row.peak) }}
                <span v-if="row.extra" class="text-muted">
                  ({{
                    t('maintenance.usageExtra', { gb: formatBytes(row.extra) })
                  }})
                </span>
              </td>
              <td class="py-1.5 pr-3">{{ formatBytes(row.highest) }}</td>
              <td class="py-1.5">{{ row.runs }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="rows.length" class="text-[12px] text-faint">
        {{ t('maintenance.usageHint') }}
      </p>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiInput from '/src/components/ui/UiInput.vue'
import UiProgress from '/src/components/ui/UiProgress.vue'
import UiSegmented from '/src/components/ui/UiSegmented.vue'
import { useI18n } from '/src/i18n'
import {
  formatBytes,
  memoryPercent,
  memoryUsageRows,
} from '/src/model/maintenance'

const props = defineProps({
  memory: { type: Object, required: true },
  recommendation: { type: Object, required: true },
  usage: { type: Array, default: () => [] },
  saving: { type: Boolean, default: false },
})
const emit = defineEmits(['save'])
const { t } = useI18n()

const mode = ref(props.memory.setting_gb ? 'manual' : 'auto')
const gb = ref(props.memory.setting_gb || props.recommendation.gb)
const why = ref(false)

// A change made elsewhere (or just saved) is what the form shows.
watch(
  () => props.memory.setting_gb,
  (value) => {
    mode.value = value ? 'manual' : 'auto'
    if (value) gb.value = value
  }
)
// Choosing Automatic saves at once; choosing By hand waits for the number.
watch(mode, (value) => {
  if (value === 'auto' && props.memory.setting_gb) emit('save', 0)
})

const percent = computed(() => memoryPercent(props.memory))
const rows = computed(() => memoryUsageRows(props.usage))
const barColor = computed(() => {
  if (percent.value >= 85) return 'bg-danger'
  if (percent.value >= 70) return 'bg-warn'
  return 'bg-accent'
})
const changed = computed(
  () => Number(gb.value) > 0 && Number(gb.value) !== props.memory.setting_gb
)
const modeOptions = computed(() => [
  { value: 'auto', label: t('maintenance.modeAuto') },
  { value: 'manual', label: t('maintenance.modeManual') },
])
const sourceText = computed(() => {
  const source = props.memory.source
  if (source === 'cgroup2' || source === 'cgroup1') {
    return t('maintenance.sourceContainer')
  }
  if (source === 'process') return t('maintenance.sourceProcess')
  return ''
})
// Each part of the recommendation, in whole or tenth GB.
const parts = computed(() =>
  (props.recommendation.parts || [])
    .filter((part) => part.mib > 0)
    .map((part) => ({
      key: part.key,
      gb: Math.round((part.mib / 1024) * 10) / 10,
    }))
)

function save() {
  emit('save', Number(gb.value))
}
</script>
