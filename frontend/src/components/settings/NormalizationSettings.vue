<template>
  <SettingGroup
    :title="t('normalization.title')"
    :description="t('normalization.hint')"
  >
    <SettingRow
      :label="t('normalization.enable')"
      :description="t('normalization.enableHint')"
    >
      <UiSwitch
        v-model="normalizeVolume"
        :aria-label="t('normalization.enable')"
      />
    </SettingRow>
    <SettingRow
      v-if="normalizeVolume"
      :label="t('normalization.level')"
      :description="t('normalization.levelHint')"
      stacked
    >
      <UiSegmented
        v-model="normalizationLevel"
        show-labels
        :options="[
          { value: 'normal', label: t('normalization.levelNormal') },
          { value: 'louder', label: t('normalization.levelLouder') },
          { value: 'maximum', label: t('normalization.levelMaximum') },
        ]"
      />
    </SettingRow>
    <p
      v-if="normalizeVolume && player.currentTrack.value"
      class="px-5 pb-4 text-sm text-muted"
      role="status"
    >
      {{
        t(
          `normalization.states.${supported ? normalizationState : 'unavailable'}`
        )
      }}
    </p>
  </SettingGroup>
</template>

<script setup>
import SettingGroup from './SettingGroup.vue'
import SettingRow from './SettingRow.vue'
import UiSwitch from '../ui/UiSwitch.vue'
import UiSegmented from '../ui/UiSegmented.vue'
import { usePlayerPrefs } from '/src/model/playerPrefs'
import { normalizationState } from '/src/model/normalization'
import { useEqualizer } from '/src/model/equalizer'
import { usePlayer } from '/src/model/player'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const { normalizeVolume, normalizationLevel } = usePlayerPrefs()
const { supported } = useEqualizer()
const player = usePlayer()
</script>
