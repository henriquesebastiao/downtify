<template>
  <!-- The last messages of a chat; a message sent again and again once. -->
  <ul class="flex flex-col gap-1 text-[13px]">
    <li
      v-for="(message, index) in shown"
      :key="index"
      class="break-words whitespace-pre-line"
      :class="message.mine ? 'text-muted' : 'text-fg-2'"
    >
      <span v-if="message.mine" class="font-semibold"
        >{{ t('slskdMessages.you') }}:
      </span>
      <span>{{ message.text }}</span>
    </li>
  </ul>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from '/src/i18n'

const props = defineProps({ messages: { type: Array, required: true } })
const { t } = useI18n()

const shown = computed(() => {
  const last = new Map()
  props.messages.forEach((m, i) => last.set(`${m.mine}:${m.text}`, i))
  return props.messages
    .filter((m, i) => last.get(`${m.mine}:${m.text}`) === i)
    .slice(-6)
})
</script>
