<template>
  <!-- The Soulseek users who kept transfers waiting and are asked last for
       now (admins): GET/DELETE /api/slskd/unreliable. -->
  <SettingRow
    :label="t('slskdUnreliable.title')"
    :description="t('slskdUnreliable.hint')"
    stacked
  >
    <div class="w-full">
      <Transition name="reveal" mode="out-in">
        <UiSkeletonRows
          v-if="!users && !failed"
          :count="2"
          cover=""
          row-class="h-14"
          gap="gap-0"
        />
        <div v-else-if="!users" class="flex flex-wrap items-center gap-3">
          <p class="text-[13px] text-danger" role="alert">
            {{ t('slskdUnreliable.loadFailed') }}
          </p>
          <UiButton size="sm" variant="ghost" icon="refresh" @click="load">
            {{ t('common.retry') }}
          </UiButton>
        </div>
        <p v-else-if="!users.length" class="text-[13px] text-muted">
          {{ t('slskdUnreliable.empty') }}
        </p>
        <div v-else class="flex flex-col gap-3">
          <ul
            class="flex max-h-96 flex-col divide-y divide-line overflow-y-auto"
          >
            <li
              v-for="user in users"
              :key="user.username"
              class="flex items-center gap-3 py-2.5"
            >
              <div class="min-w-0 flex-1">
                <p class="truncate text-sm font-medium" :title="user.username">
                  {{ user.username }}
                </p>
                <p class="text-[12.5px] text-pretty text-muted">
                  {{ t('slskdUnreliable.stalls', { count: user.stalls }) }}
                  ·
                  {{
                    t('slskdUnreliable.last', {
                      when: timeAgo(user.last_stall, locale),
                    })
                  }}
                  ·
                  {{
                    t('slskdUnreliable.until', {
                      when: exact(user.goes_last_until),
                    })
                  }}
                </p>
              </div>
              <UiButton
                size="sm"
                variant="ghost"
                :loading="busy === user.username"
                :disabled="busy !== null"
                :aria-label="
                  t('slskdUnreliable.clearUser', { name: user.username })
                "
                @click="clear(user.username)"
              >
                {{ t('slskdUnreliable.clear') }}
              </UiButton>
            </li>
          </ul>
          <UiButton
            class="self-start"
            size="sm"
            :loading="busy === ALL"
            :disabled="busy !== null"
            @click="clearAll"
          >
            {{ t('slskdUnreliable.clearAll') }}
          </UiButton>
        </div>
      </Transition>
    </div>
  </SettingRow>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import API from '/src/model/api'
import { useUi } from '/src/model/ui'
import { timeAgo } from '/src/lib/format'
import { useI18n } from '/src/i18n'
import UiButton from '/src/components/ui/UiButton.vue'
import UiSkeletonRows from '/src/components/ui/UiSkeletonRows.vue'
import SettingRow from '/src/components/settings/SettingRow.vue'

const { t, locale } = useI18n()
const ui = useUi()

// `null` until the first answer.
const users = ref(null)
const failed = ref(false)
// What is being cleared: a user's name, ALL, or nothing (`null`).
const ALL = Symbol('all')
const busy = ref(null)

function exact(when) {
  return new Intl.DateTimeFormat(locale.value, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(when))
}

async function load() {
  failed.value = false
  try {
    users.value = (await API.getSlskdUnreliable()).data.users
  } catch {
    // An older list stays on screen.
    failed.value = true
  }
}

async function run(what, request) {
  busy.value = what
  try {
    await request()
    await load()
  } catch {
    ui.toast(t('slskdUnreliable.clearFailed'), { kind: 'error' })
  } finally {
    busy.value = null
  }
}

function clear(username) {
  return run(username, () => API.clearSlskdUnreliable(username))
}

async function clearAll() {
  const ok = await ui.confirm({
    title: t('slskdUnreliable.clearAllTitle'),
    body: t('slskdUnreliable.clearAllBody'),
    confirmLabel: t('slskdUnreliable.clearAll'),
  })
  if (ok) await run(ALL, () => API.clearAllSlskdUnreliable())
}

// Their time runs out while the page is open.
let timer = null
onMounted(() => {
  load()
  timer = setInterval(load, 60000)
})
onBeforeUnmount(() => clearInterval(timer))
</script>
