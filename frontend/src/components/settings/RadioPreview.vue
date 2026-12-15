<template>
  <SettingRow
    :label="metadata?.title || t('radioSettings.title')"
    :description="metadata?.artist"
  >
    <img
      v-if="metadata?.cover_id"
      :src="base + '/cover/' + metadata.cover_id"
      alt=""
      class="mr-2 size-10 rounded-control object-cover"
    />
    <audio
      ref="audio"
      preload="none"
      @timeupdate="advance"
      @error="onAudioError"
    />
    <UiButton :disabled="starting" variant="ghost" @click="toggle">
      {{ t(listening ? 'player.pause' : 'common.play') }}
    </UiButton>
  </SettingRow>
  <p v-if="failed" class="px-4 pb-3 text-sm text-danger" role="alert">
    {{ t('radioSettings.failed') }}
  </p>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import API from '/src/model/api'
import { usePlayer } from '/src/model/player'
import { useI18n } from '/src/i18n'
import config from '/src/config'
import SettingRow from './SettingRow.vue'
import UiButton from '/src/components/ui/UiButton.vue'

const { t } = useI18n()
const player = usePlayer()
const base = config.BASEURL + '/api/v1/radio'
const audio = ref(null)
const metadata = ref(null)
const listening = ref(false)
const starting = ref(false)
const failed = ref(false)
const pending = []
let timer
let generation = 0
let observed = ''

function advance() {
  while (pending.length && audio.value?.currentTime >= pending[0].position) {
    metadata.value = pending.shift().track
  }
}

async function refresh(run) {
  try {
    const { data } = await API.getRadioStatus()
    if (run !== generation || !data.title) return
    const key = JSON.stringify([
      data.track_id,
      data.title,
      data.artist,
      data.track_started_at,
    ])
    if (key === observed) return
    observed = key
    const wait = data.transition_wait_ms
    if (!Number.isFinite(wait) || wait <= 0) {
      pending.length = 0
      metadata.value = data
    } else {
      pending.push({
        position: audio.value.currentTime + wait / 1000,
        track: data,
      })
    }
  } finally {
    if (run === generation) {
      timer = setTimeout(() => {
        void refresh(run).catch(() => {})
      }, 5000)
    }
  }
}

function stop() {
  generation++
  clearTimeout(timer)
  pending.length = 0
  metadata.value = null
  observed = ''
  if (audio.value) {
    audio.value.pause()
    audio.value.removeAttribute('src')
    audio.value.load()
  }
  listening.value = false
  starting.value = false
}

function onAudioError() {
  if (!starting.value && !listening.value) return
  stop()
  failed.value = true
}

async function toggle() {
  if (listening.value) {
    stop()
    return
  }
  const run = ++generation
  starting.value = true
  failed.value = false
  try {
    await API.prepareRadio()
    if (generation !== run) return
    player.pause()
    audio.value.src = base + '/stream'
    await audio.value.play()
    if (generation !== run) return
    listening.value = true
    void refresh(run).catch(() => {})
  } catch {
    if (generation === run) {
      stop()
      failed.value = true
    }
  } finally {
    if (generation === run) starting.value = false
  }
}

watch(
  () => player.isPlaying.value,
  (playing) => {
    if (playing && (listening.value || starting.value)) stop()
  }
)
onBeforeUnmount(stop)
</script>
