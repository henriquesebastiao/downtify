<template>
  <!-- "Upgrade YouTube downloads" on the Queue page (admins): it runs in
       the background, so the queue says when it's on, how far it got and
       when it waits for these downloads to finish. -->
  <div
    v-if="banner?.kind === 'running'"
    role="status"
    class="flex items-start gap-3 rounded-[14px] border border-line-2 bg-surface p-4"
  >
    <AppIcon name="youtube" :size="20" class="mt-0.5 text-muted" />
    <div class="min-w-0 flex-1">
      <p class="text-sm font-semibold">
        {{ t('youtubeUpgrade.queueTitle') }}
      </p>
      <p class="tabular mt-0.5 text-[13px] text-muted">
        {{
          t('youtubeUpgrade.queueLeft', {
            left: banner.left,
            total: banner.total,
          })
        }}
      </p>
      <p v-if="banner.wait" class="mt-0.5 text-[13px] text-muted">
        {{ t(banner.wait) }}
      </p>
      <p v-else-if="banner.current" class="mt-0.5 truncate text-[13px]">
        {{ t('youtubeUpgrade.current', { file: banner.current }) }}
      </p>
    </div>
    <UiButton
      size="sm"
      variant="ghost"
      :to="{ name: 'Maintenance', hash: '#youtube-upgrade' }"
    >
      {{ t('youtubeUpgrade.open') }}
    </UiButton>
  </div>
  <p
    v-else-if="banner?.kind === 'nightly'"
    class="flex flex-wrap items-center gap-x-2 text-[13px] text-muted"
  >
    <AppIcon name="youtube" :size="16" />
    <span>{{ t('youtubeUpgrade.queueNightly') }}</span>
    <RouterLink
      :to="{ name: 'Maintenance', hash: '#youtube-upgrade' }"
      class="hover:text-fg hover:underline"
    >
      {{ t('youtubeUpgrade.open') }}
    </RouterLink>
  </p>
</template>

<script setup>
// Polls GET /api/library/youtube-upgrade only while the Queue page is
// open (and the tab visible): every POLL_MS, more often while it runs.
import { computed, onMounted, onUnmounted, ref } from 'vue'
import AppIcon from '/src/components/ui/AppIcon.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import API from '/src/model/api'
import { queueBanner } from '/src/lib/youtubeUpgrade'
import { useI18n } from '/src/i18n'

const POLL_MS = 30000
const RUNNING_POLL_MS = 10000

const { t } = useI18n()
const status = ref(null)
const banner = computed(() => queueBanner(status.value))
let timer = null
let disposed = false

async function load() {
  if (disposed || document.hidden) return schedule()
  try {
    const { data } = await API.youtubeUpgradeStatus()
    if (!disposed) status.value = data
  } catch {
    // Not ready yet, or no longer an admin: say nothing.
    if (!disposed) status.value = null
  }
  schedule()
}

function schedule() {
  if (disposed) return
  clearTimeout(timer)
  timer = setTimeout(load, status.value?.running ? RUNNING_POLL_MS : POLL_MS)
}

onMounted(load)
onUnmounted(() => {
  disposed = true
  clearTimeout(timer)
})
</script>
