<template>
  <section v-if="shown" class="rounded-panel border border-line-2 bg-surface">
    <SettingRow
      :label="t('navidromePlays.title')"
      :description="
        status.other_account
          ? t('navidromePlays.otherAccount')
          : t('navidromePlays.hint', { user: status.navidrome_user })
      "
    >
      <UiButton
        v-if="status.enabled"
        variant="ghost"
        icon="refresh"
        :loading="syncing"
        @click="sync"
      >
        {{ t('navidromePlays.checkNow') }}
      </UiButton>
      <UiSwitch
        :model-value="status.enabled"
        :disabled="saving || status.other_account"
        :aria-label="t('navidromePlays.title')"
        @update:model-value="setEnabled"
      />
    </SettingRow>
    <!-- What to know before turning it on; the dates explain a short year
         afterwards too. -->
    <ul
      v-if="!status.other_account"
      class="flex list-disc flex-col gap-1 pr-5 pb-4 pl-9 text-[13px] text-pretty text-muted"
    >
      <li v-if="!status.enabled" class="font-semibold text-fg-3">
        {{ t('navidromePlays.needs') }}
      </li>
      <li>{{ t('navidromePlays.history') }}</li>
      <li v-if="!status.enabled">
        {{ t('navidromePlays.scope', { user: status.navidrome_user }) }}
      </li>
    </ul>
    <p
      v-if="status.enabled && status.error"
      class="px-5 pb-4 text-[13px] text-pretty text-danger"
      role="alert"
    >
      {{ t(`navidromePlays.errors.${status.error}`) }}
    </p>
    <p
      v-else-if="status.enabled && status.last_checked"
      class="px-5 pb-4 text-[13px] text-pretty text-muted"
      role="status"
    >
      {{ t('navidromePlays.added', { count: status.added }) }} ·
      {{ t('navidromePlays.lastChecked', { time: lastChecked }) }}
    </p>
  </section>
</template>

<script setup>
// Count the plays made in Navidrome in one's own stats
// (/api/stats/navidrome, downtify/integrations/navidrome_plays.py). Admins
// only - it reads with the login in Settings - and only shown once
// Navidrome is set up. `changed` is emitted when plays came in.
import { computed, onMounted, ref } from 'vue'
import SettingRow from '/src/components/settings/SettingRow.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiSwitch from '/src/components/ui/UiSwitch.vue'
import API from '/src/model/api'
import { useUi } from '/src/model/ui'
import { useI18n } from '/src/i18n'

const props = defineProps({
  // Only while it can still be turned on (the year's page).
  offer: { type: Boolean, default: false },
})
const emit = defineEmits(['changed'])
const { t, locale } = useI18n()
const ui = useUi()

const status = ref(null)
const shown = ref(false)
const saving = ref(false)
const syncing = ref(false)

const lastChecked = computed(() => {
  const when = new Date(status.value?.last_checked || '')
  if (Number.isNaN(when.getTime())) return ''
  return when.toLocaleString(locale.value, {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
})

onMounted(async () => {
  try {
    const { data } = await API.navidromePlaysStatus()
    status.value = data
    shown.value = props.offer
      ? data.configured && !data.enabled && !data.other_account
      : data.configured || data.enabled
  } catch {
    // Not an admin any more, or an older server: nothing to show.
  }
})

async function sync() {
  syncing.value = true
  try {
    const { data } = await API.navidromePlaysSync()
    status.value = data
    // A sync that was running already may have added them.
    emit('changed')
  } catch {
    ui.toast(t('navidromePlays.failed'), { kind: 'error' })
  } finally {
    syncing.value = false
  }
}

async function setEnabled(enabled) {
  saving.value = true
  try {
    status.value = (await API.navidromePlaysSwitch(enabled)).data
  } catch {
    ui.toast(t('navidromePlays.failed'), { kind: 'error' })
    return
  } finally {
    saving.value = false
  }
  if (enabled) await sync()
}
</script>
