<template>
  <div class="flex flex-col gap-3 text-[13px]">
    <p v-if="!compact" class="text-pretty text-muted">
      {{ t('covers.hint') }}
    </p>

    <div v-if="running" class="flex flex-col gap-2" role="status">
      <p class="text-fg">
        {{
          status.phase === 'listing'
            ? t('covers.listing')
            : t('covers.progress', {
                done: status.done,
                total: status.total,
                phase:
                  status.phase === 'albums'
                    ? t('covers.phaseAlbums')
                    : t('covers.phasePlaylists'),
              })
        }}
      </p>
      <UiProgress
        :value="percent"
        :indeterminate="status.phase === 'listing' || !status.total"
      />
      <div>
        <UiButton
          size="sm"
          variant="secondary"
          icon="x"
          :loading="stopping"
          @click="stop"
        >
          {{ t('covers.stop') }}
        </UiButton>
      </div>
    </div>

    <div v-else class="flex flex-wrap gap-2">
      <UiButton
        size="sm"
        variant="secondary"
        icon="search"
        :loading="starting === 'look'"
        :disabled="Boolean(starting)"
        @click="begin(true)"
      >
        {{ t('covers.check') }}
      </UiButton>
      <UiButton
        size="sm"
        variant="primary"
        icon="wand"
        :loading="starting === 'upgrade'"
        :disabled="Boolean(starting)"
        @click="begin(false)"
      >
        {{ t('covers.upgrade') }}
      </UiButton>
    </div>

    <template v-if="finished">
      <p class="text-fg">{{ summary }}</p>
      <p v-if="counts.best || counts.none" class="text-muted">
        {{
          t('covers.otherCounts', {
            best: counts.best,
            none: counts.none,
          })
        }}
      </p>
      <ul
        v-if="shownItems.length"
        class="flex flex-col gap-1.5"
        :aria-label="t('covers.listLabel')"
      >
        <li
          v-for="(item, index) in shownItems"
          :key="`${item.kind}:${item.name}:${index}`"
          class="flex items-center gap-3 rounded-control bg-surface-2 px-3 py-2"
        >
          <UiBadge :tone="item.kind === 'album' ? 'neutral' : 'accent'">
            {{
              item.kind === 'album'
                ? t('covers.kindAlbum')
                : t('covers.kindPlaylist')
            }}
          </UiBadge>
          <span class="min-w-0 flex-1 truncate text-fg" :title="item.name">
            {{ item.name }}
          </span>
          <span
            class="shrink-0 tabular-nums"
            :class="item.state === 'failed' ? 'text-danger' : 'text-muted'"
          >
            {{
              item.state === 'failed'
                ? t('covers.itemFailed')
                : t('covers.size', { before: item.before, after: item.after })
            }}
          </span>
        </li>
      </ul>
      <div v-if="items.length > shownItems.length">
        <UiButton variant="plain" size="sm" @click="shown += PAGE">
          {{ t('covers.showMore') }}
        </UiButton>
      </div>
      <div v-if="status.look_only && counts.can_upgrade && !running">
        <UiButton
          size="sm"
          variant="primary"
          icon="wand"
          :loading="starting === 'upgrade'"
          @click="begin(false)"
        >
          {{ t('covers.upgradeThese', { count: counts.can_upgrade }) }}
        </UiButton>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

import UiBadge from '/src/components/ui/UiBadge.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiProgress from '/src/components/ui/UiProgress.vue'
import { useI18n } from '/src/i18n'
import API from '/src/model/api'
import { notifyWaiting } from '/src/model/maintenance'
import { useUi } from '/src/model/ui'

defineProps({
  /** Leave the explanation out (Settings shows it in its row). */
  compact: { type: Boolean, default: false },
})
const emit = defineEmits(['status'])

const { t } = useI18n()
const ui = useUi()

const PAGE = 8
const POLL_MS = 2000

const status = ref({ state: 'idle' })
const starting = ref('')
const stopping = ref(false)
const shown = ref(PAGE)
let timer = null

const running = computed(() => status.value.state === 'running')
const finished = computed(() =>
  ['done', 'stopped', 'failed'].includes(status.value.state)
)
const counts = computed(() => status.value.counts || {})
const items = computed(() => status.value.items || [])
const shownItems = computed(() => items.value.slice(0, shown.value))
const percent = computed(() =>
  status.value.total ? (100 * status.value.done) / status.value.total : 0
)

const summary = computed(() => {
  const s = status.value
  if (s.state === 'failed') return t('covers.failed')
  const c = counts.value
  const head = s.look_only
    ? c.can_upgrade
      ? t('covers.canUpgrade', { count: c.can_upgrade })
      : t('covers.allBest')
    : c.upgraded
      ? t('covers.upgraded', { count: c.upgraded })
      : t('covers.nothingUpgraded')
  const tail = s.state === 'stopped' ? ` ${t('covers.stoppedNote')}` : ''
  const failed = c.failed
    ? ` ${t('covers.failedCount', { count: c.failed })}`
    : ''
  return head + failed + tail
})

async function load() {
  try {
    const res = await API.coverCheck()
    status.value = res.data || { state: 'idle' }
    emit('status', status.value)
  } catch {
    // Kept as it was; the next poll tries again.
  }
  schedule()
}

function schedule() {
  clearTimeout(timer)
  timer = running.value ? setTimeout(load, POLL_MS) : null
}

async function begin(lookOnly) {
  starting.value = lookOnly ? 'look' : 'upgrade'
  shown.value = PAGE
  try {
    const res = await API.startCoverCheck(lookOnly)
    if (!notifyWaiting(res)) {
      status.value = res.data
      emit('status', status.value)
      schedule()
    }
  } catch (err) {
    const detail = err?.response?.data?.detail
    ui.toast(typeof detail === 'string' ? detail : t('covers.startFailed'), {
      kind: 'error',
    })
  } finally {
    starting.value = ''
  }
}

async function stop() {
  stopping.value = true
  try {
    await API.stopCoverCheck()
    await load()
  } finally {
    stopping.value = false
  }
}

onMounted(load)
onBeforeUnmount(() => clearTimeout(timer))
</script>
