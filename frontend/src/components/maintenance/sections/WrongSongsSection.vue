<template>
  <div class="flex flex-col gap-4 p-5">
    <p class="text-[13px] text-pretty text-muted">
      {{ t('wrongSongs.hint') }}
    </p>

    <!-- First run: what the check does, before anything happens. -->
    <div
      v-if="showIntro"
      class="flex flex-col gap-3 rounded-lg border border-accent/40 bg-accent/5 p-4"
      data-intro
    >
      <p class="text-sm font-semibold text-fg">
        {{ t('wrongSongs.introTitle') }}
      </p>
      <p class="text-[13px] text-pretty text-muted">
        {{ t('wrongSongs.intro') }}
      </p>
      <div class="flex flex-wrap gap-2">
        <UiButton size="sm" :loading="busy === 'check'" @click="check">
          {{ t('wrongSongs.introStart') }}
        </UiButton>
        <UiButton size="sm" variant="ghost" @click="dismissIntro">
          {{ t('wrongSongs.introDismiss') }}
        </UiButton>
      </div>
    </div>

    <div class="flex flex-wrap items-center gap-3">
      <UiButton
        v-if="running('check')"
        variant="secondary"
        size="sm"
        @click="stop('check')"
      >
        {{ t('wrongSongs.stopCheck') }}
      </UiButton>
      <UiButton
        v-else
        variant="secondary"
        size="sm"
        :loading="busy === 'check'"
        data-check
        @click="check"
      >
        {{ t('wrongSongs.check') }}
      </UiButton>
      <UiButton
        variant="ghost"
        size="sm"
        :disabled="!acoustidReady || running('listen') || !counts.suspect"
        :loading="busy === 'listen'"
        :title="acoustidReady ? '' : t('wrongSongs.listenNoKey')"
        @click="listen"
      >
        {{ t('wrongSongs.listen') }}
      </UiButton>
      <p class="text-[13px] text-muted tabular" role="status">
        {{ progressLine }}
      </p>
    </div>
    <p v-if="!acoustidReady" class="text-[13px] text-muted">
      {{ t('wrongSongs.listenNoKey') }}
      <RouterLink
        :to="{ name: 'Settings', params: { section: 'tags' } }"
        class="text-accent underline"
        >{{ t('wrongSongs.openSongIds') }}</RouterLink
      >
    </p>

    <UiTabs v-model="tab" :items="tabs" />

    <div
      v-if="tab === 'replace' && counts.wrong"
      class="flex flex-wrap items-center gap-3"
    >
      <UiButton
        size="sm"
        :disabled="running('replace')"
        :loading="busy === 'replace'"
        data-replace
        @click="replace()"
      >
        {{ t('wrongSongs.replaceNow') }}
      </UiButton>
      <p class="text-[13px] text-muted">{{ t('wrongSongs.replaceLater') }}</p>
    </div>

    <p v-if="!rows.length && !loading" class="text-[13px] text-muted">
      {{ t(`wrongSongs.empty.${tab}`) }}
    </p>

    <ul class="flex flex-col gap-3">
      <li
        v-for="row in rows"
        :key="row.file"
        class="flex gap-3 rounded-lg border border-line p-3"
        data-row
      >
        <CoverArt
          class="size-14 shrink-0"
          :src="coverURL(row.file)"
          :name="row.title"
        />
        <div class="flex min-w-0 flex-1 flex-col gap-1.5">
          <p class="truncate text-sm text-fg">
            {{ row.title || row.file }}
            <span v-if="row.artist" class="text-muted">– {{ row.artist }}</span>
          </p>
          <audio
            class="h-8 w-full"
            controls
            preload="none"
            :src="fileURL(row.file)"
            @play="onlyThis"
          />
          <p class="flex flex-wrap gap-1.5 text-[12px]">
            <UiBadge
              v-for="reason in sureReasons(row.reasons)"
              :key="reason"
              tone="danger"
            >
              {{ t(reasonKey(reason)) }}
            </UiBadge>
            <UiBadge v-if="row.reasons?.includes('maybe_clean')">
              {{ t(reasonKey('maybe_clean')) }}
            </UiBadge>
            <UiBadge v-for="note in row.notes || []" :key="note">
              {{ t(noteKey(note)) }}
            </UiBadge>
          </p>
          <p v-if="row.video_title" class="truncate text-[12px] text-muted">
            {{ t('wrongSongs.youtubeTitle', { title: row.video_title }) }}
          </p>
          <p v-if="lengthLine(row)" class="text-[12px] text-muted tabular">
            {{ t('wrongSongs.lengths', lengthLine(row)) }}
          </p>
          <p v-if="row.why" class="text-[12px] text-danger">
            {{ t(whyKey(row.why)) }}
          </p>
          <div class="flex flex-wrap gap-2">
            <template v-if="tab === 'review'">
              <UiButton
                size="sm"
                variant="secondary"
                icon="check"
                @click="decide(row.file, 'correct')"
              >
                {{ t('wrongSongs.correct') }}
              </UiButton>
              <UiButton
                size="sm"
                variant="danger"
                icon="x"
                @click="decide(row.file, 'wrong')"
              >
                {{ t('wrongSongs.wrong') }}
              </UiButton>
            </template>
            <template v-else>
              <UiButton
                size="sm"
                variant="ghost"
                @click="decide(row.file, 'undo')"
              >
                {{ t('wrongSongs.undo') }}
              </UiButton>
              <UiButton
                v-if="tab === 'replace' && row.why"
                size="sm"
                variant="secondary"
                :disabled="running('replace')"
                @click="replace([row.file])"
              >
                {{ t('wrongSongs.tryAgain') }}
              </UiButton>
            </template>
          </div>
        </div>
      </li>
    </ul>
    <UiButton
      v-if="rows.length < tabCount"
      variant="ghost"
      size="sm"
      :loading="loading"
      @click="model.loadRows(tab, rows.length)"
    >
      {{ t('wrongSongs.more') }}
    </UiButton>
  </div>
</template>

<script setup>
// The Wrong songs section: YouTube downloads that are probably the wrong
// audio (a clean edit, a music video, a remix...), to listen to and
// decide on. Nothing is replaced until "Replace now".
import { useIntervalFn, useLocalStorage } from '@vueuse/core'
import { computed, onMounted, ref, watch } from 'vue'
import CoverArt from '/src/components/ui/CoverArt.vue'
import UiBadge from '/src/components/ui/UiBadge.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiTabs from '/src/components/ui/UiTabs.vue'
import { useI18n } from '/src/i18n'
import { coverURL, fileURL } from '/src/lib/paths'
import {
  introVisible,
  lengthLine,
  noteKey,
  reasonKey,
  sureReasons,
  whyKey,
} from '/src/lib/wrongSongs'
import { usePlayer } from '/src/model/player'
import { useUi } from '/src/model/ui'
import { isWaiting, notifyWaiting } from '/src/model/waiting'
import { useWrongSongs } from '/src/model/wrongSongs'

const { t } = useI18n()
const ui = useUi()
const player = usePlayer()
const model = useWrongSongs()
const { status, rows, counts, loading } = model
const tab = ref('review')
const busy = ref('')
const dismissed = useLocalStorage('downtify-wrong-songs-intro-dismissed', false)

const showIntro = computed(() => introVisible(status.value, dismissed.value))
const acoustidReady = computed(() => Boolean(status.value?.acoustid_ready))
const tabs = computed(() => [
  {
    id: 'review',
    label: t('wrongSongs.tabReview'),
    count: counts.value.suspect ?? 0,
  },
  {
    id: 'replace',
    label: t('wrongSongs.tabReplace'),
    count: counts.value.wrong ?? 0,
  },
  {
    id: 'correct',
    label: t('wrongSongs.tabCorrect'),
    count: counts.value.correct ?? 0,
  },
])
const tabCount = computed(
  () =>
    ({
      review: counts.value.suspect,
      replace: counts.value.wrong,
      correct: counts.value.correct,
    })[tab.value] || 0
)

const running = (which) => status.value?.[which]?.state === 'running'

const progressLine = computed(() => {
  const s = status.value
  if (!s) return ''
  for (const which of ['check', 'listen', 'replace']) {
    if (running(which)) {
      return t(`wrongSongs.running.${which}`, {
        done: s[which].done || 0,
        total: s[which].total || 0,
      })
    }
  }
  if (!s.ever_checked) return t('wrongSongs.neverChecked')
  const date = new Date((s.last_checked_at || 0) * 1000)
  return t('wrongSongs.lastCheck', {
    when: Number.isNaN(date.getTime()) ? '' : date.toLocaleString(),
    count: s.counts?.suspect || 0,
  })
})

async function act(which, call) {
  busy.value = which
  try {
    const res = await call()
    if (isWaiting(res)) notifyWaiting(res)
    else ui.toast(t('wrongSongs.started'), { kind: 'success' })
  } catch (err) {
    const code = err?.response?.data?.detail?.code
    ui.toast(
      code === 'no_acoustid_key'
        ? t('wrongSongs.listenNoKey')
        : t('wrongSongs.startFailed'),
      { kind: 'error' }
    )
  } finally {
    busy.value = ''
  }
}

const check = () => act('check', model.check)
const listen = () => act('listen', model.listen)
const replace = (files = null) => act('replace', () => model.replace(files))
const stop = (which) => model.stop(which)

function dismissIntro() {
  dismissed.value = true
}

async function decide(file, decision) {
  try {
    await model.decide(file, decision)
  } catch {
    ui.toast(t('wrongSongs.decideFailed'), { kind: 'error' })
  }
}

// One song plays at a time, and the main player stops for it.
function onlyThis(event) {
  if (player.isPlaying.value) player.pause()
  for (const audio of document.querySelectorAll('audio')) {
    if (audio !== event.target && !audio.paused) audio.pause()
  }
}

watch(tab, (which) => model.loadRows(which))

// While something runs, the lists and counts follow it.
const wasRunning = ref(false)
useIntervalFn(async () => {
  const now = ['check', 'listen', 'replace'].some(running)
  if (!now && !wasRunning.value) return
  await model.load()
  if (wasRunning.value && !['check', 'listen', 'replace'].some(running)) {
    await model.loadRows(tab.value)
  }
  wasRunning.value = ['check', 'listen', 'replace'].some(running)
}, 4000)

onMounted(async () => {
  try {
    await model.load()
    wasRunning.value = ['check', 'listen', 'replace'].some(running)
    await model.loadRows('review')
  } catch {
    // The section shows its empty state.
  }
})
</script>
