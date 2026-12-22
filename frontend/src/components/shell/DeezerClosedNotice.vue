<template>
  <!-- Deezer closed its keyless public API: say once, at the top of
       every page, which features are paused (they fail with the same
       message), instead of each one just looking empty. -->
  <div
    v-if="notice"
    role="status"
    class="mx-4 mt-3 flex items-start gap-3 rounded-[14px] border border-line-2 bg-surface p-4 md:mx-6"
  >
    <AppIcon name="alert" :size="20" class="mt-0.5 text-muted" />
    <div class="min-w-0 flex-1">
      <p class="text-sm font-semibold">{{ t('deezerClosed.title') }}</p>
      <p class="mt-0.5 text-[13px] text-muted">
        {{ t('deezerClosed.body') }}
      </p>
      <p v-if="nextTry" class="mt-0.5 text-[13px] text-muted">
        {{ t('deezerClosed.nextTry', { time: nextTry }) }}
      </p>
    </div>
    <UiButton size="sm" variant="ghost" @click="hide">
      {{ t('deezerClosed.hide') }}
    </UiButton>
  </div>
</template>

<script setup>
// Asks GET /api/deezer/status on opening and every POLL_MS while the
// tab is visible. Hidden per closing, for this browser tab.
import { computed, onMounted, onUnmounted, ref } from 'vue'
import AppIcon from '/src/components/ui/AppIcon.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import API from '/src/model/api'
import { currentLocale, useI18n } from '/src/i18n'
import { deezerNotice, hiddenSince, hideNotice } from '/src/lib/deezerStatus'

const POLL_MS = 10 * 60 * 1000

const { t } = useI18n()
const status = ref(null)
const hidden = ref(hiddenSince())
const notice = computed(() => deezerNotice(status.value, hidden.value))
const nextTry = computed(() => {
  const iso = notice.value?.nextTry
  if (!iso) return ''
  try {
    return new Date(iso).toLocaleTimeString(currentLocale.value, {
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return ''
  }
})
let timer = null
let disposed = false

async function load() {
  if (!disposed && !document.hidden) {
    try {
      const { data } = await API.deezerStatus()
      if (!disposed) status.value = data
    } catch {
      // An older server, or not signed in yet: say nothing.
    }
  }
  if (!disposed) timer = setTimeout(load, POLL_MS)
}

function hide() {
  const since = notice.value?.since || ''
  hideNotice(since)
  hidden.value = since
}

onMounted(load)
onUnmounted(() => {
  disposed = true
  clearTimeout(timer)
})
</script>
