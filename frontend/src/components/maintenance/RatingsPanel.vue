<template>
  <div class="flex flex-col">
    <p class="px-5 pt-5 pb-4 text-[13px] text-pretty text-muted">
      {{ t('maintenance.ratingsHint') }}
    </p>
    <div class="flex flex-col divide-y divide-line border-t border-line">
      <template v-if="!loaded" />
      <template v-else-if="!s.navidrome.enabled">
        <div
          class="flex flex-wrap items-center justify-between gap-3 px-5 py-4"
        >
          <p class="text-sm text-muted">
            {{ t('maintenance.ratingsNeedNavidrome') }}
          </p>
          <UiButton
            variant="ghost"
            size="sm"
            :to="{ name: 'Settings', params: { section: 'navidrome' } }"
            icon-right="arrow-up-right"
          >
            {{ t('maintenance.open') }}
          </UiButton>
        </div>
      </template>
      <template v-else>
        <SettingRow
          :label="t('settings.ratingsSource')"
          :description="t('settings.ratingsSourceHint')"
        >
          <UiSelect
            :model-value="s.navidrome_ratings.source"
            @update:model-value="(v) => change('source', v)"
            :options="sourceOptions"
            :label="t('settings.ratingsSource')"
          />
        </SettingRow>
        <SettingRow :label="t('settings.ratingsRepeat')">
          <UiSelect
            :model-value="s.navidrome_ratings.repeat"
            @update:model-value="(v) => change('repeat', v)"
            :options="repeatOptions"
            :label="t('settings.ratingsRepeat')"
          />
        </SettingRow>
        <SettingRow
          :label="t('settings.ratingsSkipRated')"
          :description="t('settings.ratingsSkipRatedHint')"
        >
          <UiSwitch
            :model-value="s.navidrome_ratings.skip_rated"
            @update:model-value="(v) => change('skip_rated', v)"
            :aria-label="t('settings.ratingsSkipRated')"
          />
        </SettingRow>
        <SettingRow :label="t('settings.ratingsSkipStarred')">
          <UiSwitch
            :model-value="s.navidrome_ratings.skip_starred"
            @update:model-value="(v) => change('skip_starred', v)"
            :aria-label="t('settings.ratingsSkipStarred')"
          />
        </SettingRow>
        <SettingRow
          :label="t('settings.ratingsGrading')"
          :description="t('settings.ratingsGradingHint')"
        >
          <UiSelect
            :model-value="shownGrading(s.navidrome_ratings)"
            @update:model-value="(v) => change('grading', v)"
            :options="gradingOptions"
            :label="t('settings.ratingsGrading')"
          />
        </SettingRow>
        <NavidromeRatings :options="s.navidrome_ratings" />
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

import SettingRow from '/src/components/settings/SettingRow.vue'
import NavidromeRatings from '/src/components/settings/NavidromeRatings.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiSelect from '/src/components/ui/UiSelect.vue'
import UiSwitch from '/src/components/ui/UiSwitch.vue'
import { useI18n } from '/src/i18n'
import { useSettingsManager } from '/src/model/settings'
import { useUi } from '/src/model/ui'
import { ratingChoices, shownGrading } from '/src/lib/navidromeRatings'

// The star ratings live here, beside the other library jobs. Each
// option is saved as soon as it is changed (there is no Save bar here).
const { t } = useI18n()
const ui = useUi()
const { settings: s, loaded, saveRatingsOptions } = useSettingsManager()

const repeatOptions = computed(() => ratingChoices('repeat', t))
const sourceOptions = computed(() => ratingChoices('source', t))
const gradingOptions = computed(() =>
  ratingChoices('grading', t, s.value.navidrome_ratings.source)
)

let saving = Promise.resolve()
function change(key, value) {
  s.value.navidrome_ratings = { ...s.value.navidrome_ratings, [key]: value }
  // One save after the other, so the last change is the one kept.
  saving = saving
    .then(saveRatingsOptions)
    .catch(() =>
      ui.toast(t('maintenance.ratingsSaveFailed'), { kind: 'error' })
    )
}
</script>
