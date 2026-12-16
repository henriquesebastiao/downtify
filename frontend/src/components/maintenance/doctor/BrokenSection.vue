<template>
  <DoctorSection
    id="broken"
    :title="t('doctor.broken.title')"
    :description="t('doctor.broken.hint')"
    :status="badge.text"
    :status-tone="badge.tone"
    :stale="stale && Boolean(found)"
    :busy="busy"
    @recheck="scan"
  >
    <div class="flex flex-col gap-4 px-5 py-4">
      <UiSwitch
        v-model="thorough"
        :label="t('doctor.broken.thorough')"
        :description="t('doctor.broken.thoroughHint')"
        :disabled="busy"
      />
      <div>
        <UiButton
          icon="search"
          :loading="runningKind === 'broken'"
          :disabled="busy"
          @click="scan"
        >
          {{ t('doctor.broken.find') }}
        </UiButton>
      </div>
    </div>

    <template v-if="found">
      <div class="flex flex-col gap-2 px-5 pb-4 text-[13px]">
        <p class="text-fg">
          {{
            found.count
              ? t('doctor.broken.found', { count: found.count })
              : t('doctor.broken.none')
          }}
        </p>
        <p v-if="unknownCount" class="text-muted">
          {{ t('doctor.broken.unknownNote', { count: unknownCount }) }}
        </p>
      </div>

      <ul
        v-if="found.count"
        class="flex flex-col gap-1.5 px-5 pb-4 text-[13px]"
        :aria-label="t('doctor.broken.listLabel')"
      >
        <li
          v-for="file in shownFiles"
          :key="file.file"
          class="flex flex-col rounded-control bg-surface-2 px-3 py-2"
        >
          <span class="truncate text-fg" :title="file.file">{{
            file.file
          }}</span>
          <span class="truncate text-muted" :title="file.detail || undefined">
            {{ reasonLabel(file.reason) }}
            <template v-if="file.detail">({{ file.detail }})</template>
            · {{ formatBytes(file.size) }}
            <template v-if="!file.known">
              · {{ t('doctor.broken.unknown') }}
            </template>
          </span>
        </li>
      </ul>
      <div v-if="found.count > shownFiles.length" class="px-5 pb-4">
        <UiButton variant="plain" size="sm" @click="shown += PAGE">
          {{ t('doctor.showMore') }}
        </UiButton>
      </div>

      <div v-if="knownFiles.length" class="flex flex-wrap gap-2 px-5 pb-4">
        <UiButton
          variant="primary"
          icon="retry"
          :loading="runningKind === 'redownload'"
          :disabled="busy || stale"
          @click="redownload"
        >
          {{ t('doctor.broken.again', { count: knownFiles.length }) }}
        </UiButton>
      </div>

      <div class="flex flex-col gap-2 px-5 pb-4 text-[13px]">
        <p class="text-fg">
          {{
            leftovers.length
              ? t('doctor.broken.leftovers', {
                  count: leftovers.length,
                  size: formatBytes(found.leftover_bytes || 0),
                })
              : t('doctor.broken.leftoversNone')
          }}
        </p>
        <div v-if="leftovers.length">
          <UiButton
            variant="secondary"
            icon="trash"
            :loading="runningKind === 'leftovers_clean'"
            :disabled="busy || stale"
            @click="clean"
          >
            {{ t('doctor.broken.leftoversRemove') }}
          </UiButton>
        </div>
      </div>
    </template>

    <div v-if="replaced" class="flex flex-col gap-1 px-5 py-4 text-[13px]">
      <p class="text-fg">
        {{ t('doctor.broken.replaced', { count: replaced.replaced.length }) }}
      </p>
      <p v-if="replaced.cancelled" class="text-muted">
        {{ t('doctor.broken.stopped', { count: replaced.left }) }}
      </p>
      <template v-if="replaced.failed.length">
        <p class="text-warn">
          {{ t('doctor.broken.failed', { count: replaced.failed.length }) }}
        </p>
        <ul class="flex flex-col gap-1">
          <li
            v-for="item in replaced.failed.slice(0, 25)"
            :key="item.file"
            class="truncate text-muted"
            :title="item.file"
          >
            {{ item.file }} · {{ failure(item.error) }}
          </li>
        </ul>
      </template>
    </div>

    <p v-if="cleaned" class="px-5 py-4 text-[13px] text-fg">
      {{
        t('doctor.broken.leftoversRemoved', {
          count: cleaned.removed.length,
          size: formatBytes(cleaned.bytes),
        })
      }}
    </p>
  </DoctorSection>
</template>

<script setup>
import { computed, ref, watch } from 'vue'

import { useI18n } from '/src/i18n'
import { useUi } from '/src/model/ui'
import { formatBytes } from '/src/lib/format'
import UiButton from '/src/components/ui/UiButton.vue'
import UiSwitch from '/src/components/ui/UiSwitch.vue'
import DoctorSection from '/src/components/maintenance/doctor/DoctorSection.vue'

const props = defineProps({
  // The last broken-song scan (doctor_routes._broken_found), or null.
  found: { type: Object, default: null },
  // The last "Download again" run (doctor_routes._redownload_files).
  replaced: { type: Object, default: null },
  // The last leftover cleanup (doctor_routes._clean_leftovers).
  cleaned: { type: Object, default: null },
  busy: { type: Boolean, default: false },
  runningKind: { type: String, default: '' },
  stale: { type: Boolean, default: false },
})
const emit = defineEmits(['scan', 'redownload', 'clean'])
const { t } = useI18n()
const ui = useUi()

const PAGE = 25
const shown = ref(PAGE)
// Also decode every song once (slow; off unless asked for each time).
const thorough = ref(false)

watch(
  () => props.found,
  () => {
    shown.value = PAGE
  }
)

const files = computed(() => props.found?.files || [])
const knownFiles = computed(() => files.value.filter((f) => f.known))
const unknownCount = computed(
  () => files.value.length - knownFiles.value.length
)
const leftovers = computed(() => props.found?.leftovers || [])
const shownFiles = computed(() => files.value.slice(0, shown.value))
const badge = computed(() => {
  const found = props.found
  if (!found) return { text: t('doctor.badge.notChecked'), tone: 'neutral' }
  if (!found.count && !leftovers.value.length) {
    return { text: t('doctor.badge.allGood'), tone: 'accent' }
  }
  return {
    text: t('doctor.broken.badge', {
      count: found.count + leftovers.value.length,
    }),
    tone: 'warn',
  }
})

function reasonLabel(reason) {
  if (reason === 'empty') return t('doctor.broken.reasonEmpty')
  if (reason === 'damaged') return t('doctor.broken.reasonDamaged')
  return t('doctor.broken.reasonUnreadable')
}

function failure(code) {
  for (const key of [
    `doctor.broken.error.${code}`,
    `doctor.convertError.${code}`,
  ]) {
    const text = t(key)
    if (text !== key) return text
  }
  return code
}

function scan() {
  emit('scan', { thorough: thorough.value })
}

async function redownload() {
  const found = props.found
  const ok = await ui.confirm({
    title: t('doctor.broken.againTitle'),
    body: t('doctor.broken.againBody', {
      count: knownFiles.value.length,
      where: found.trash ? t('doctor.dupeToTrash') : t('doctor.dupeForGood'),
    }),
    confirmLabel: t('doctor.broken.againConfirm'),
  })
  if (!ok) return
  emit(
    'redownload',
    knownFiles.value.map((f) => f.file)
  )
}

async function clean() {
  const ok = await ui.confirm({
    title: t('doctor.broken.leftoversTitle'),
    body: t('doctor.broken.leftoversBody', {
      count: leftovers.value.length,
      size: formatBytes(props.found.leftover_bytes || 0),
    }),
    confirmLabel: t('doctor.broken.leftoversConfirm'),
    danger: true,
  })
  if (!ok) return
  emit(
    'clean',
    leftovers.value.map((f) => f.file)
  )
}
</script>
