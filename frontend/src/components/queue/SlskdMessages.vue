<template>
  <!-- Who wrote after Downtify asked them for a file (admins). Notifications
       link here (#slskd-messages). -->
  <UiPanel
    v-if="people.length"
    id="slskd-messages"
    class="scroll-mt-24"
    :title="t('slskdMessages.title')"
    :description="t('slskdMessages.hint')"
  >
    <template v-if="waiting.length" #actions>
      <UiBadge tone="warn">{{
        t('slskdMessages.waiting', { count: waiting.length })
      }}</UiBadge>
    </template>

    <ul v-if="waiting.length" class="flex flex-col gap-5">
      <li v-for="person in waiting" :key="person.username" class="min-w-0">
        <div class="flex items-baseline justify-between gap-3">
          <h3 class="min-w-0 truncate text-sm font-semibold">
            {{ person.username }}
          </h3>
          <span class="shrink-0 text-[12px] text-muted">{{
            timeAgo(person.messages.at(-1).at, locale)
          }}</span>
        </div>
        <SlskdChat class="mt-1.5" :messages="person.messages" />
        <p v-if="person.songs.length" class="mt-1.5 text-[12px] text-muted">
          {{ t('slskdMessages.askedFor', { songs: songNames(person.songs) }) }}
        </p>
        <SlskdReply class="mt-2" :username="person.username" />
      </li>
    </ul>

    <div v-if="answered.length" :class="waiting.length ? 'mt-5' : ''">
      <button
        type="button"
        class="text-[13px] font-semibold text-fg-3 hover:text-fg"
        :aria-expanded="showAnswered"
        @click="toggled = !showAnswered"
      >
        {{ showAnswered ? '▾' : '▸' }}
        {{ t('slskdMessages.answered', { count: answered.length }) }}
      </button>
      <ul v-if="showAnswered" class="mt-3 flex flex-col gap-4">
        <li v-for="person in answered" :key="person.username" class="min-w-0">
          <h3 class="truncate text-sm font-semibold">{{ person.username }}</h3>
          <SlskdChat class="mt-1.5" :messages="person.messages" />
          <SlskdReply class="mt-2" :username="person.username" />
        </li>
      </ul>
    </div>
  </UiPanel>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from '/src/i18n'
import { timeAgo } from '/src/lib/format'
import { slskdMessages, songNames } from '/src/lib/slskdMessages'
import UiBadge from '../ui/UiBadge.vue'
import UiPanel from '../ui/UiPanel.vue'
import SlskdChat from './SlskdChat.vue'
import SlskdReply from './SlskdReply.vue'

const { people, waiting, answered, load } = slskdMessages
const { t, locale } = useI18n()
const route = useRoute()
// Open by itself when somebody wrote after the reply: "You are verified"
// and "Wrong word" look the same to Downtify.
const toggled = ref(null)
const showAnswered = computed(
  () =>
    toggled.value ??
    answered.value.some((person) => !person.messages.at(-1).mine)
)
let timer = null

onMounted(async () => {
  timer = setInterval(load, 60000)
  await load()
  if (route.hash !== '#slskd-messages') return
  await nextTick()
  document.getElementById('slskd-messages')?.scrollIntoView()
})
onBeforeUnmount(() => clearInterval(timer))
</script>
