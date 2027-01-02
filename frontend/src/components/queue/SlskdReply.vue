<template>
  <!-- The box starts empty: what is sent is what the admin typed. -->
  <form class="flex items-start gap-2" @submit.prevent="reply">
    <UiInput
      v-model="drafts[username]"
      class="flex-1"
      autocomplete="off"
      :placeholder="t('slskdMessages.placeholder')"
      :aria-label="t('slskdMessages.replyTo', { name: username })"
      :error="failed[username] ? t('slskdMessages.notSent') : ''"
    />
    <UiButton
      type="submit"
      :loading="!!sending[username]"
      :disabled="!canSend(username)"
    >
      {{ t('slskdMessages.send') }}
    </UiButton>
  </form>
</template>

<script setup>
import { useUi } from '/src/model/ui'
import { useI18n } from '/src/i18n'
import { slskdMessages } from '/src/lib/slskdMessages'
import UiButton from '../ui/UiButton.vue'
import UiInput from '../ui/UiInput.vue'

const props = defineProps({ username: { type: String, required: true } })

const { drafts, sending, failed, canSend, send } = slskdMessages
const { t } = useI18n()
const ui = useUi()

async function reply() {
  const sent = await send(props.username)
  if (!sent) return
  ui.toast(
    sent.retried
      ? t('slskdMessages.sentRetried', { count: sent.retried })
      : t('slskdMessages.sent'),
    { kind: 'success' }
  )
}
</script>
