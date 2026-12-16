<template>
  <UiPanel
    v-if="total > 0"
    :title="t('youtubeUpgrade.recheck.title')"
    :description="t('youtubeUpgrade.recheck.hint')"
  >
    <div class="flex flex-col gap-3" role="radiogroup">
      <div v-for="option in options" :key="option.value" class="flex flex-col">
        <label class="flex items-start gap-2.5 text-sm text-fg">
          <input
            type="radio"
            name="recheck-which"
            class="mt-1 accent-accent"
            :value="option.value"
            :checked="which === option.value"
            @change="which = option.value"
          />
          <span>{{ t('youtubeUpgrade.recheck.' + option.value) }}</span>
        </label>
        <div
          v-if="option.value === 'before' && which === 'before'"
          class="mt-2 ml-6 max-w-56"
        >
          <UiInput
            v-model="day"
            type="date"
            :aria-label="t('youtubeUpgrade.recheck.dateLabel')"
          />
        </div>
        <p
          v-if="option.value === 'different' && unknown > 0"
          class="mt-1 ml-6 text-[12px] text-pretty text-faint"
        >
          {{ t('youtubeUpgrade.recheck.unknown', { count: unknown }) }}
        </p>
      </div>
    </div>

    <!-- The remembered rules (copy_rules.snapshot) also hold min_match, from
         match_min_score. It has no setting, so the text below omits it. -->
    <p class="mt-3 text-[13px] text-pretty text-muted">
      {{ t('youtubeUpgrade.recheck.whatCounts') }}
    </p>

    <div class="mt-4 flex flex-wrap items-center gap-3">
      <UiButton
        variant="primary"
        icon="retry"
        :disabled="!canStart"
        :loading="starting"
        @click="start"
      >
        {{ t('youtubeUpgrade.recheck.button', { count: count ?? 0 }) }}
      </UiButton>
      <span
        v-if="rechecking || queued"
        class="text-[13px] text-muted"
        role="status"
      >
        {{
          rechecking
            ? t('youtubeUpgrade.recheck.running')
            : t('youtubeUpgrade.recheck.queued')
        }}
      </span>
    </div>
    <p v-if="error" class="mt-2 text-[13px] text-danger" role="alert">
      {{ error }}
    </p>
  </UiPanel>
</template>

<script setup>
// "Recheck songs with no slskd copy" (admins): Soulseek is searched again
// for the songs that had no good enough copy, with today's settings.
// Nothing happens until the button is pressed. The answer to a press is
// handed up (`started`) like the page's own Start.
import { computed, ref, watch } from 'vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiInput from '/src/components/ui/UiInput.vue'
import UiPanel from '/src/components/ui/UiPanel.vue'
import API from '/src/model/api'
import { startedBody } from '/src/model/maintenance'
import { beforeInstant, errorKey } from '/src/lib/youtubeUpgrade'
import { useI18n } from '/src/i18n'

const props = defineProps({
  // The status's `no_copy`: { total, different, unknown }.
  noCopy: { type: Object, default: null },
  // The run going is a Recheck.
  rechecking: { type: Boolean, default: false },
  // A Recheck waits its turn on the Maintenance queue.
  queued: { type: Boolean, default: false },
})
const emit = defineEmits(['started'])

const { t } = useI18n()
const options = [{ value: 'all' }, { value: 'before' }, { value: 'different' }]

const which = ref('all')
const day = ref('')
const count = ref(null)
const starting = ref(false)
const error = ref('')
let asked = 0

const total = computed(() => Number(props.noCopy?.total) || 0)
const unknown = computed(() => Number(props.noCopy?.unknown) || 0)
const before = computed(() =>
  which.value === 'before' ? beforeInstant(day.value) : ''
)
const canStart = computed(
  () =>
    (count.value || 0) > 0 &&
    !starting.value &&
    !props.rechecking &&
    !props.queued &&
    (which.value !== 'before' || Boolean(before.value))
)

function message(e) {
  const detail = e?.response?.data?.detail
  if (detail?.code) return t(errorKey(detail.code))
  return typeof detail === 'string' ? detail : t(errorKey('failed'))
}

// How many songs the choice picks: asked again when the choice or the
// counts change (a stale answer is dropped).
async function recount() {
  const turn = ++asked
  // Hidden panel (no song lacks a copy): nothing to count, nothing to ask.
  if (total.value === 0) {
    count.value = 0
    return
  }
  if (which.value === 'before' && !before.value) {
    count.value = 0
    return
  }
  try {
    const { data } = await API.youtubeRecheckCount(
      which.value,
      before.value || null
    )
    if (turn === asked) count.value = Number(data.count) || 0
  } catch (e) {
    if (turn !== asked) return
    count.value = 0
    error.value = message(e)
  }
}

watch(
  () => [
    which.value,
    before.value,
    props.noCopy?.total,
    props.noCopy?.different,
    props.noCopy?.unknown,
  ],
  () => {
    error.value = ''
    recount()
  },
  { immediate: true }
)

async function start() {
  starting.value = true
  error.value = ''
  try {
    const res = await API.youtubeRecheckStart(which.value, before.value || null)
    // Waiting its turn: said once, and the page keeps its status.
    const data = startedBody(res)
    if (data) emit('started', data)
  } catch (e) {
    error.value = message(e)
  } finally {
    starting.value = false
  }
}
</script>
