<template>
  <div
    class="mx-auto flex max-w-[1280px] flex-col gap-6 px-4 pt-6 pb-10 sm:px-6 md:pt-8 lg:px-10"
  >
    <PageHeader :title="t('reports.title')" :subtitle="t('reports.subtitle')">
      <UiButton variant="ghost" icon="library" :to="{ name: 'Library' }">
        {{ t('library.backToLibrary') }}
      </UiButton>
      <UiButton
        variant="ghost"
        icon="refresh"
        :loading="loading"
        @click="reload"
      >
        <span class="max-sm:sr-only">{{ t('common.refresh') }}</span>
      </UiButton>
    </PageHeader>

    <UiEmpty
      v-if="!auth.isAdmin.value"
      icon="lock"
      :title="t('reports.adminOnly')"
      :body="t('reports.adminOnlyHint')"
    />

    <template v-else>
      <div class="flex flex-wrap items-center gap-2">
        <UiSegmented v-model="filter" :options="filters" show-labels />
      </div>

      <p v-if="error" class="text-[13px] text-danger" role="alert">
        {{ error }}
      </p>

      <UiEmpty
        v-if="!items.length && !loading"
        icon="flag"
        :title="filter ? t('reports.noMatch') : t('reports.empty')"
        :body="filter ? '' : t('reports.emptyHint')"
      />
      <UiSkeletonRows
        v-else-if="!items.length"
        :count="5"
        cover=""
        action
        row-class="h-[84px] px-4"
        gap="gap-0 divide-y divide-line-2 overflow-hidden rounded-panel border border-line-2 bg-surface"
      />
      <ul
        v-else
        class="flex animate-reveal flex-col divide-y divide-line-2 overflow-hidden rounded-panel border border-line-2 bg-surface"
      >
        <li
          v-for="item in items"
          :key="item.id"
          class="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3"
        >
          <div class="min-w-0 flex-1 basis-60">
            <p class="truncate font-semibold text-fg">
              {{ item.title || '—' }}
            </p>
            <p class="truncate text-sm text-muted">
              {{ item.artist || '—' }} · {{ item.album || '—' }}
            </p>
            <p class="tabular mt-0.5 truncate text-[12px] text-faint">
              {{ t('reports.reporter', { username: item.username || '—' }) }}
            </p>
            <p
              v-if="item.note"
              class="mt-1 whitespace-pre-wrap text-[13px] text-muted"
            >
              {{ item.note }}
            </p>
          </div>
          <div class="flex shrink-0 flex-col items-end gap-1">
            <UiBadge :tone="stateTone(item.state)">
              {{ t('reports.states.' + item.state) }}
            </UiBadge>
            <span class="tabular text-[12px] text-faint">
              {{ t('reports.reporter', { username: item.username || '—' }) }}
            </span>
          </div>
          <div
            v-if="item.state === 'open'"
            class="flex w-full shrink-0 gap-2 sm:w-auto"
          >
            <UiButton
              size="sm"
              :loading="busy === 'resolve-' + item.id"
              @click="close(item.id, 'resolve')"
            >
              {{ t('reports.resolve') }}
            </UiButton>
            <UiButton
              size="sm"
              variant="ghost"
              :loading="busy === 'dismiss-' + item.id"
              @click="close(item.id, 'dismiss')"
            >
              {{ t('reports.dismiss') }}
            </UiButton>
          </div>
        </li>
      </ul>

      <div v-if="nextCursor" class="flex items-center justify-end gap-2">
        <UiButton
          size="sm"
          variant="ghost"
          icon-right="chevron-right"
          :loading="loading"
          @click="loadMore"
        >
          {{ t('reports.loadMore') }}
        </UiButton>
      </div>
    </template>
  </div>
</template>

<script setup>
// Song problem reports from paired apps, seen and closed by admins.
import { ref, watch } from 'vue'

import PageHeader from '/src/components/library/PageHeader.vue'
import UiBadge from '/src/components/ui/UiBadge.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiEmpty from '/src/components/ui/UiEmpty.vue'
import UiSegmented from '/src/components/ui/UiSegmented.vue'
import UiSkeletonRows from '/src/components/ui/UiSkeletonRows.vue'
import { t } from '/src/i18n'
import API from '/src/model/api'
import { useAuth } from '/src/model/auth'

const auth = useAuth()

const items = ref([])
const loading = ref(false)
const busy = ref('')
const error = ref('')
const nextCursor = ref(null)
const filter = ref('open')

const filters = [
  { value: 'open', label: t('reports.filters.open') },
  { value: 'resolved', label: t('reports.filters.resolved') },
  { value: 'dismissed', label: t('reports.filters.dismissed') },
]

function stateTone(state) {
  return (
    {
      open: 'warn',
      resolved: 'accent',
      dismissed: 'neutral',
    }[state] || 'neutral'
  )
}

async function fetch(reset = false) {
  if (!auth.isAdmin.value) return
  loading.value = true
  error.value = ''
  if (reset) {
    items.value = []
    nextCursor.value = null
  }
  try {
    const params = {
      limit: 50,
      state: filter.value,
    }
    if (!reset && nextCursor.value) {
      params.before = nextCursor.value
    }
    const { data } = await API.listReports(params)
    items.value = reset
      ? data.entries
      : [...items.value, ...data.entries]
    nextCursor.value = data.next
  } catch (err) {
    error.value =
      err?.response?.data?.detail?.code || err?.message || t('reports.failed')
  } finally {
    loading.value = false
  }
}

function reload() {
  fetch(true)
}

function loadMore() {
  fetch(false)
}

async function close(id, action) {
  busy.value = `${action}-${id}`
  error.value = ''
  try {
    if (action === 'resolve') {
      await API.resolveReport(id)
    } else {
      await API.dismissReport(id)
    }
    await fetch(true)
  } catch (err) {
    error.value =
      err?.response?.data?.detail?.code || err?.message || t('reports.failed')
  } finally {
    busy.value = ''
  }
}

watch(filter, () => fetch(true))
fetch(true)
</script>
