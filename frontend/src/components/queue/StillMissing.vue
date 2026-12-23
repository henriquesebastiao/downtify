<template>
  <!-- Songs that failed and haven't come in since (GET /api/queue/missing):
       saved on the server, so they stay after a reload or a restart, and
       leave on their own once any source downloads them. -->
  <div class="flex flex-col gap-3">
    <div
      class="flex flex-wrap items-start justify-between gap-3 rounded-[14px] border border-line-2 bg-surface p-4"
    >
      <p class="min-w-0 flex-1 text-[13px] text-pretty text-muted">
        {{ t('stillMissing.hint') }}
      </p>
      <div v-if="songs.length" class="flex flex-wrap gap-2">
        <UiButton
          variant="secondary"
          icon="retry"
          :loading="busy"
          @click="tryAgain(songs)"
        >
          {{ t('stillMissing.tryAll', { count: songs.length }) }}
        </UiButton>
        <UiButton variant="ghost" icon="x" :disabled="busy" @click="removeAll">
          {{ t('stillMissing.removeAll', { count: songs.length }) }}
        </UiButton>
      </div>
    </div>

    <UiSkeletonRows
      v-if="!loaded"
      :count="4"
      row-class="h-[72px] rounded-[14px] border border-line-2 bg-surface px-4"
      gap="gap-2"
    />
    <UiEmpty
      v-else-if="!songs.length"
      icon="check-circle"
      :title="t('stillMissing.emptyTitle')"
      :body="removed ? '' : t('stillMissing.emptyBody')"
    />
    <ul v-else class="flex flex-col gap-2">
      <li
        v-for="song in songs"
        :key="song.song_id"
        class="flex items-start gap-3.5 rounded-[14px] border border-danger/25 bg-danger/6 p-3.5"
      >
        <div class="min-w-0 flex-1">
          <div class="flex min-w-0 items-center gap-2">
            <span class="truncate text-[15px] font-semibold">{{
              song.name || song.song_id
            }}</span>
            <UiBadge v-if="song.retrying" tone="accent">
              {{ t('stillMissing.retrying') }}
            </UiBadge>
          </div>
          <p v-if="song.artists" class="truncate text-[13px] text-muted">
            {{ song.artists }}
          </p>
          <p class="mt-1 flex flex-wrap gap-x-1.5 text-xs text-muted">
            <template v-for="(watch, index) in song.watches" :key="watch.id">
              <RouterLink
                :to="watchRouteFor(watch)"
                class="hover:text-fg hover:underline"
                >{{
                  t('queue.fromWatch', { name: watch.name })
                }}</RouterLink><span
                v-if="index < song.watches.length - 1 || song.song"
                >·</span
              >
            </template>
            <span v-if="song.song">{{ t('stillMissing.fromQueue') }}</span>
          </p>
          <p
            v-if="song.error"
            class="mt-1 line-clamp-2 text-xs break-words text-danger"
            :title="song.error"
          >
            {{ song.error }}
          </p>
          <p class="mt-1 text-[11.5px] text-faint">
            {{ t('stillMissing.attempts', { count: song.attempts }) }}
            <!-- "first" only when it reads differently from "last". -->
            <template
              v-if="
                song.first_failed_at &&
                timeAgo(song.first_failed_at, locale) !==
                  timeAgo(song.last_failed_at, locale)
              "
            >
              ·
              {{
                t('stillMissing.since', {
                  when: timeAgo(song.first_failed_at, locale),
                })
              }}
            </template>
            <template v-if="song.last_failed_at">
              ·
              {{
                t('stillMissing.last', {
                  when: timeAgo(song.last_failed_at, locale),
                })
              }}
            </template>
          </p>
        </div>
        <UiButton
          size="sm"
          variant="ghost"
          icon="retry"
          :disabled="song.retrying || busy"
          @click="tryAgain([song])"
        >
          <span class="max-sm:sr-only">{{ t('stillMissing.tryOne') }}</span>
        </UiButton>
        <UiButton
          size="sm"
          variant="ghost"
          icon="x"
          :disabled="song.retrying || busy"
          @click="remove([song])"
        >
          <span class="max-sm:sr-only">{{ t('stillMissing.remove') }}</span>
        </UiButton>
      </li>
    </ul>
    <UiButton
      v-if="loaded && removed"
      class="self-start"
      size="sm"
      variant="ghost"
      :disabled="busy"
      @click="restore"
    >
      {{ t('stillMissing.restore', { count: removed }) }}
    </UiButton>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import UiBadge from '/src/components/ui/UiBadge.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiEmpty from '/src/components/ui/UiEmpty.vue'
import UiSkeletonRows from '/src/components/ui/UiSkeletonRows.vue'
import API from '/src/model/api'
import { useDownloadManager } from '/src/model/download'
import MonitorAPI from '/src/model/monitor'
import { useStillMissing } from '/src/model/stillMissing'
import { useUi } from '/src/model/ui'
import { retryPlan } from '/src/lib/stillMissing'
import { timeAgo } from '/src/lib/format'
import { watchRouteFor } from '/src/lib/watchStats'
import { useI18n } from '/src/i18n'

const { t, locale } = useI18n()
const dm = useDownloadManager()
const ui = useUi()
const { songs, removed, loaded, refresh, refreshSoon } = useStillMissing()
const busy = ref(false)

// Queue jobs go back on the queue; a watch's songs are tried again by
// checking the watch (each once). Songs that work leave the list.
async function tryAgain(list) {
  const plan = retryPlan(list)
  if (!plan.jobs.length && !plan.watchIds.length) return
  busy.value = true
  try {
    for (const song of plan.jobs) dm.retry(song)
    const results = await Promise.allSettled(
      plan.watchIds.map((id) => MonitorAPI.checkMonitoredPlaylist(id))
    )
    const failed = results.filter((r) => r.status === 'rejected').length
    if (failed) {
      ui.toast(t('stillMissing.checkFailed', { count: failed }), {
        kind: 'error',
      })
    } else {
      ui.toast(
        t('stillMissing.started', {
          count: plan.jobs.length + plan.watchIds.length,
        })
      )
    }
  } finally {
    busy.value = false
    refreshSoon(3000)
  }
}

async function change(request) {
  busy.value = true
  try {
    await request()
    await refresh()
    return true
  } catch {
    ui.toast(t('stillMissing.removeFailed'), { kind: 'error' })
    return false
  } finally {
    busy.value = false
  }
}

// Songs already downloading again stay.
async function remove(list) {
  const ids = list.filter((s) => !s.retrying).map((s) => s.song_id)
  if (!ids.length) return
  if (await change(() => API.removeStillMissing(ids))) {
    ui.toast(t('stillMissing.removed'))
  }
}

async function removeAll() {
  const list = [...songs.value]
  const ok = await ui.confirm({
    title: t('stillMissing.removeAllTitle'),
    body: t('stillMissing.removeAllBody'),
    confirmLabel: t('stillMissing.removeAll', { count: list.length }),
    danger: true,
  })
  if (ok) await remove(list)
}

function restore() {
  return change(() => API.restoreStillMissing())
}
</script>
