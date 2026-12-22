<template>
  <SettingGroup
    :title="t('audiomuse.title')"
    :description="t('audiomuse.hint')"
  >
    <SettingRow
      :label="t('audiomuse.enable')"
      :description="t('audiomuse.enableHint')"
    >
      <UiSwitch
        v-model="settings.audiomuse.enabled"
        :aria-label="t('audiomuse.enable')"
      />
    </SettingRow>
    <template v-if="settings.audiomuse.enabled">
      <div class="grid gap-4 px-5 py-4 sm:grid-cols-2">
        <UiInput
          v-model.trim="settings.audiomuse.url"
          :label="t('audiomuse.url')"
          placeholder="http://audiomuse:8000"
          type="url"
          :error="settings.audiomuse.url ? '' : t('settings.required')"
        />
        <UiInput
          v-model.trim="settings.audiomuse.token"
          :label="t('audiomuse.token')"
          :hint="t('audiomuse.tokenHint')"
          type="password"
          autocomplete="off"
        />
      </div>
      <div class="px-5 py-4">
        <ConnectionTest
          kind="audiomuse"
          :config="settings.audiomuse"
          :url="settings.audiomuse.url"
        />
      </div>
    </template>
  </SettingGroup>
</template>

<script setup>
// Settings > Apps > AudioMuse-AI: the user's own server that knows which
// songs sound alike (downtify/integrations/audiomuse.py). Saved with the
// rest of the settings (the save bar).
import UiInput from '../ui/UiInput.vue'
import UiSwitch from '../ui/UiSwitch.vue'
import ConnectionTest from './ConnectionTest.vue'
import SettingGroup from './SettingGroup.vue'
import SettingRow from './SettingRow.vue'
import { useSettingsManager } from '/src/model/settings'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const { settings } = useSettingsManager()
</script>
