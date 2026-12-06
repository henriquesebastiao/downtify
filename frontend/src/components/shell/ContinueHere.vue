<template>
  <!-- Only there while another device of the account plays something. -->
  <Transition name="swap">
    <span v-if="items.length" class="inline-flex">
      <UiMenu :items="items" :label="t('handoff.continueHere')">
        <template #trigger>
          <UiIconButton
            icon="devices"
            :label="t('handoff.continueHere')"
            class="text-accent"
            @click="handoff.refresh()"
          />
        </template>
      </UiMenu>
    </span>
  </Transition>
</template>

<script setup>
import { computed } from 'vue'
import UiIconButton from '../ui/UiIconButton.vue'
import UiMenu from '../ui/UiMenu.vue'
import { sessionLabel } from '/src/lib/handoff'
import { useHandoff } from '/src/model/handoff'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const handoff = useHandoff()

// One group per device: its name, then its song (play or pause icon).
const items = computed(() =>
  handoff.sessions.value.flatMap((session) => [
    { heading: session.client },
    {
      label: sessionLabel(session) || t('handoff.continueHere'),
      icon: session.paused ? 'pause' : 'play',
      action: () => handoff.continueFrom(session),
    },
  ])
)
</script>
