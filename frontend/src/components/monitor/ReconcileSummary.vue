<template>
  <!-- The hourly sweep of downloaded songs (GET /api/monitor/reconcile):
       a sweep it held back because a folder looked away, and the songs
       it forgot lately because their file is gone. Admins only: it
       covers every account's watches. -->
  <section
    v-if="auth.isAdmin.value && status && (held || removed.length)"
    class="flex flex-col gap-3"
  >
    <div
      v-if="held"
      role="alert"
      class="flex flex-col gap-3 rounded-panel border border-warn/40 bg-warn/8 p-4"
    >
      <div class="flex items-start gap-3">
        <AppIcon name="alert" :size="18" class="mt-0.5 shrink-0 text-warn" />
        <div class="min-w-0 flex-1">
          <p class="font-semibold">
            {{ t('reconcile.heldTitle', { count: held.count }) }}
          </p>
          <p class="mt-1 text-[13px] text-pretty text-muted">
            {{ t('reconcile.heldBody', { checked: held.checked }) }}
          </p>
        </div>
        <UiButton
          variant="secondary"
          icon="trash"
          :loading="busy"
          @click="forget"
        >
          {{ t('reconcile.forget') }}
        </UiButton>
      </div>
      <details class="text-[13px]">
        <summary class="cursor-pointer text-muted">
          {{ t('reconcile.heldSample', { count: held.songs.length }) }}
        </summary>
        <ul class="mt-2 flex flex-col gap-1">
          <li v-for="row in held.songs" :key="rowKey(row)" class="truncate">
            {{ row.filename }}
            <span v-if="row.watch" class="text-muted">· {{ row.watch }}</span>
          </li>
        </ul>
      </details>
    </div>

    <details
      v-if="removed.length"
      class="rounded-panel border border-line-2 bg-surface p-4"
    >
      <summary class="cursor-pointer font-semibold">
        {{ t('reconcile.removedTitle', { count: removed.length }) }}
      </summary>
      <p class="mt-2 text-[13px] text-pretty text-muted">
        {{ t('reconcile.removedBody') }}
      </p>
      <ul class="mt-3 flex flex-col gap-1.5 text-[13px]">
        <li
          v-for="row in removed"
          :key="rowKey(row) + row.at"
          class="flex min-w-0 flex-wrap items-baseline gap-x-2"
        >
          <span class="min-w-0 truncate">{{ row.filename }}</span>
          <RouterLink
            v-if="row.watch_id && row.watch"
            :to="watchRouteFor({ id: row.watch_id, kind: row.kind })"
            class="text-muted hover:text-fg hover:underline"
            >{{ t('queue.fromWatch', { name: row.watch }) }}</RouterLink
          >
          <span class="text-faint">{{ timeAgo(row.at, locale) }}</span>
        </li>
      </ul>
      <UiButton
        class="mt-3"
        size="sm"
        variant="ghost"
        :loading="busy"
        @click="clear"
      >
        {{ t('reconcile.clear') }}
      </UiButton>
    </details>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import UiButton from '../ui/UiButton.vue'
import { useAuth } from '/src/model/auth'
import { useUi } from '/src/model/ui'
import monitorApi from '/src/model/monitor'
import { timeAgo } from '/src/lib/format'
import { watchRouteFor } from '/src/lib/watchStats'
import { useI18n } from '/src/i18n'

const { t, locale } = useI18n()
const auth = useAuth()
const ui = useUi()
const status = ref(null)
const busy = ref(false)

const held = computed(() => status.value?.held || null)
const removed = computed(() => status.value?.removed || [])

function rowKey(row) {
  return `${row.watch_id}:${row.track_id}`
}

async function load() {
  if (!auth.isAdmin.value) return
  try {
    status.value = (await monitorApi.getReconcile()).data
  } catch {
    status.value = null
  }
}

async function forget() {
  const ok = await ui.confirm({
    title: t('reconcile.forgetTitle', { count: held.value.count }),
    body: t('reconcile.forgetBody'),
    confirmLabel: t('reconcile.forget'),
  })
  if (!ok) return
  busy.value = true
  try {
    const { data } = await monitorApi.forgetMissing()
    status.value = data
    ui.toast(t('reconcile.forgotten', { count: data.forgotten }), {
      kind: 'success',
    })
  } catch {
    ui.toast(t('reconcile.failed'), { kind: 'error' })
  } finally {
    busy.value = false
  }
}

async function clear() {
  busy.value = true
  try {
    status.value = (await monitorApi.clearReconcile()).data
  } catch {
    ui.toast(t('reconcile.failed'), { kind: 'error' })
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>
