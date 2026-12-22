<template>
  <UiPanel :title="t('maintenance.boardTitle')">
    <template #actions>
      <UiButton
        data-pause="toggle"
        :variant="view.paused ? 'primary' : 'secondary'"
        size="sm"
        :icon="view.paused ? 'play' : 'pause'"
        :loading="busy === 'pause'"
        :disabled="focusBusy"
        @click="emit('pause', !view.paused)"
      >
        {{
          view.paused
            ? t('maintenance.resumeQueue')
            : t('maintenance.pauseQueue')
        }}
      </UiButton>
    </template>

    <FocusSwitch
      v-if="view.focus"
      :focus="view.focus"
      :idle="!queued.length && !view.waiting.length"
      :busy="focusBusy || busy === 'pause'"
      @change="(on) => emit('focus', on)"
    />

    <p v-if="view.paused" class="mb-3 text-[13px] text-warn" role="status">
      {{ t('maintenance.pausedHint') }}
    </p>
    <p v-else-if="view.held" class="mb-3 text-[13px] text-warn" role="status">
      {{ t('maintenance.heldLowMemory') }}
    </p>
    <p
      v-else-if="view.quiet_until"
      class="mb-3 text-[13px] text-pretty text-muted"
      role="status"
    >
      {{ t('maintenance.quietHold', { time: view.quiet_until }) }}
    </p>

    <p v-if="!queued.length && !view.waiting.length" class="text-sm text-muted">
      {{ t('maintenance.nothingQueued') }}
    </p>

    <div v-else class="flex flex-col divide-y divide-line">
      <div v-if="queued.length" data-running="queue">
        <p
          class="pt-3 text-[11px] font-semibold tracking-wide text-accent uppercase"
        >
          {{ t('maintenance.runningTitle') }}
        </p>
        <JobRow v-for="job in queued" :key="job.key" :job="job" />
      </div>

      <ol class="flex flex-col divide-y divide-line">
        <li
          v-for="(job, index) in view.waiting"
          :key="job.run_id"
          :data-run="job.run_id"
          class="flex items-center justify-between gap-3 py-3"
        >
          <div class="flex min-w-0 items-center gap-3">
            <span
              class="tabular w-12 shrink-0 text-[11px] font-semibold tracking-wide uppercase"
              :class="index === 0 ? 'text-accent' : 'text-faint'"
            >
              {{ index === 0 ? t('maintenance.next') : job.position }}
            </span>
            <p
              class="min-w-0 text-sm font-semibold break-words text-fg max-sm:line-clamp-2 sm:truncate"
            >
              {{ job.title }}
            </p>
          </div>
          <div class="flex shrink-0 items-center">
            <UiIconButton
              v-if="index > 0"
              data-move="up"
              icon="chevron-up"
              :label="`${t('maintenance.moveUp')}: ${job.title}`"
              size="sm"
              :disabled="busy === job.run_id"
              @click="emit('move', job, job.position - 1)"
            />
            <span v-else class="size-8" aria-hidden="true" />
            <UiIconButton
              v-if="index < view.waiting.length - 1"
              data-move="down"
              icon="chevron-down"
              :label="`${t('maintenance.moveDown')}: ${job.title}`"
              size="sm"
              :disabled="busy === job.run_id"
              @click="emit('move', job, job.position + 1)"
            />
            <span v-else class="size-8" aria-hidden="true" />
            <UiIconButton
              data-move="remove"
              icon="x"
              :label="`${t('maintenance.remove')}: ${job.title}`"
              size="sm"
              :disabled="busy === job.run_id"
              @click="emit('remove', job)"
            />
          </div>
        </li>
      </ol>
    </div>

    <div
      v-if="others.length"
      data-running="other"
      class="mt-4 border-t border-line pt-3"
    >
      <p class="text-[13px] text-muted">
        {{ t('maintenance.alsoRunning') }}
      </p>
      <div class="flex flex-col divide-y divide-line">
        <JobRow v-for="job in others" :key="job.key" :job="job" />
      </div>
    </div>
  </UiPanel>
</template>

<script setup>
// The queue board: the Focus switch, the job running now, then the ones
// waiting in line (Next first) with ↑/↓ to move them and ✕ to take them
// out, and a button that pauses the whole queue.
import { computed } from 'vue'
import FocusSwitch from '/src/components/maintenance/FocusSwitch.vue'
import JobRow from '/src/components/maintenance/JobRow.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiIconButton from '/src/components/ui/UiIconButton.vue'
import UiPanel from '/src/components/ui/UiPanel.vue'
import { useI18n } from '/src/i18n'

const props = defineProps({
  // GET /api/maintenance: running, waiting (with position), paused, held,
  // focus.
  view: { type: Object, required: true },
  // 'pause' while that is saved, or the run_id being changed.
  busy: { type: String, default: '' },
  // Focus mode is being saved.
  focusBusy: { type: Boolean, default: false },
})
const emit = defineEmits(['move', 'remove', 'pause', 'focus'])
const { t } = useI18n()

// Jobs on the queue run one at a time; other library tasks (a backup,
// the Wanted check) run beside them and are listed apart.
const queued = computed(() => props.view.running.filter((job) => job.heavy))
const others = computed(() => props.view.running.filter((job) => !job.heavy))
</script>
