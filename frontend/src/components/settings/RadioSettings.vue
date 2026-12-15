<template>
  <SettingGroup
    :title="t('radioSettings.title')"
    :description="t('radioSettings.description')"
  >
    <SettingRow
      v-if="state"
      :label="t('radioSettings.connection')"
      :description="state.endpoint || t('radioSettings.noEndpoint')"
    >
      <UiButton
        v-if="state.endpoint"
        variant="ghost"
        :disabled="busy"
        @click="check"
      >
        {{ t('radioSettings.check') }}
      </UiButton>
    </SettingRow>
    <template v-if="state?.endpoint">
      <SettingRow
        :label="t('radioSettings.enable')"
        :description="t('radioSettings.enableHint')"
      >
        <UiSwitch
          :model-value="state.enabled"
          :disabled="busy"
          :aria-label="t('radioSettings.enable')"
          @update:model-value="(enabled) => save({ enabled })"
        />
      </SettingRow>
      <SettingRow
        :label="t('radioSettings.transition')"
        :description="t('radioSettings.transitionHint')"
      >
        <select
          :aria-label="t('radioSettings.transition')"
          :value="state.transition ?? ''"
          :disabled="busy"
          class="rounded-control border border-line-2 bg-surface px-3 py-2"
          @change="(event) => save({ transition: event.target.value })"
        >
          <option value="" disabled>{{ t('radioSettings.station') }}</option>
          <option v-for="name in profiles" :key="name" :value="name">
            {{ t('radioSettings.' + name) }}
          </option>
        </select>
      </SettingRow>
      <RadioPreview v-if="state.enabled" />
      <p
        v-if="notice || state.pending"
        class="px-4 pb-3 text-sm text-muted"
        role="status"
      >
        {{ t('radioSettings.' + (notice || 'pending')) }}
      </p>
    </template>
    <SettingRow v-if="!state && notice" :label="t('radioSettings.failed')">
      <UiButton variant="ghost" :disabled="busy" @click="load">{{
        t('common.retry')
      }}</UiButton>
    </SettingRow>
  </SettingGroup>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import API from '/src/model/api'
import { useI18n } from '/src/i18n'
import RadioPreview from './RadioPreview.vue'
import SettingGroup from '/src/components/settings/SettingGroup.vue'
import SettingRow from '/src/components/settings/SettingRow.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiSwitch from '/src/components/ui/UiSwitch.vue'

const { t } = useI18n()
const state = ref(null)
const busy = ref(false)
const notice = ref('')
const profiles = ['short', 'steady', 'long']

async function run(action) {
  busy.value = true
  notice.value = ''
  try {
    await action()
  } catch {
    notice.value = 'failed'
  } finally {
    busy.value = false
  }
}

function save(change) {
  return run(async () => {
    state.value = (await API.saveRadioSettings(change)).data
  })
}

function check() {
  return run(async () => {
    const { data } = await API.checkRadioConnection()
    notice.value = data.state === 'connected' ? 'connected' : 'failed'
  })
}

function load() {
  return run(async () => {
    state.value = (await API.getRadioSettings()).data
  })
}

onMounted(load)
</script>
