<template>
  <SettingGroup :title="t('browsers.group')" :description="t('browsers.hint')">
    <UiSkeletonRows
      v-if="!loaded"
      :count="2"
      cover="size-10"
      round
      action
      row-class="h-16 px-5"
      gap="gap-0"
    />
    <p v-else-if="failed" class="px-5 py-4 text-sm text-muted">
      {{ t('toast.actionFailed') }}
    </p>
    <ul v-else class="flex animate-reveal flex-col">
      <li
        v-for="browser in browsers"
        :key="browser.id"
        class="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3"
      >
        <span
          class="flex size-10 shrink-0 items-center justify-center rounded-full bg-surface-2 text-muted"
        >
          <AppIcon name="monitor" :size="18" />
        </span>
        <span class="flex min-w-0 flex-1 basis-40 flex-col">
          <span class="flex min-w-0 items-center gap-2">
            <span class="truncate text-sm font-semibold">{{
              nameOf(browser)
            }}</span>
            <UiBadge v-if="browser.current" tone="accent">
              {{ t('browsers.current') }}
            </UiBadge>
          </span>
          <span class="truncate text-[12px] text-muted">
            {{ detailsOf(browser) }}
          </span>
        </span>
        <span class="flex w-full items-center justify-between gap-4 sm:w-auto">
          <UiSwitch
            class="items-center"
            :model-value="browser.keep_signed_in"
            :label="t('browsers.keep')"
            :disabled="busy === browser.id"
            @update:model-value="setKeep(browser, $event)"
          />
          <UiButton
            size="sm"
            variant="ghost"
            icon="log-out"
            @click="signOut(browser)"
          >
            {{ t('account.signOut') }}
          </UiButton>
        </span>
      </li>
    </ul>
  </SettingGroup>

  <SettingGroup :title="t('apps.signOutGroup')">
    <SettingRow
      :label="t('apps.signOutEverywhere')"
      :description="t('apps.signOutEverywhereHint')"
    >
      <UiButton variant="danger" icon="lock" @click="openEverywhere">
        {{ t('apps.signOutEverywhereButton') }}
      </UiButton>
    </SettingRow>
  </SettingGroup>

  <UiModal
    :open="everywhereOpen"
    :title="t('apps.signOutEverywhereTitle')"
    :description="t('apps.signOutEverywhereBody')"
    @close="everywhereOpen = false"
  >
    <div class="flex flex-col gap-4">
      <UiSwitch v-model="keepThis" :label="t('browsers.keepThis')" />
      <fieldset v-if="apps.length" class="flex flex-col gap-3">
        <legend class="mb-3 text-[13px] text-muted">
          {{ t('browsers.keepApps') }}
        </legend>
        <UiSwitch
          v-for="app in apps"
          :key="app.id"
          :model-value="keptApps.includes(app.id)"
          :label="app.name"
          @update:model-value="keepApp(app.id, $event)"
        />
      </fieldset>
    </div>
    <template #footer>
      <UiButton @click="everywhereOpen = false">
        {{ t('common.cancel') }}
      </UiButton>
      <UiButton
        variant="danger"
        :loading="signingOut"
        @click="signOutEverywhere"
      >
        {{ t('apps.signOutEverywhereButton') }}
      </UiButton>
    </template>
  </UiModal>
</template>

<script setup>
// Settings > Apps: the browsers you're signed in to, and signing out of
// them - one by one, or everywhere but what you choose to keep. See
// downtify/auth/browsers.py.
import { computed, onMounted, ref } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import UiBadge from '../ui/UiBadge.vue'
import UiButton from '../ui/UiButton.vue'
import UiModal from '../ui/UiModal.vue'
import UiSkeletonRows from '../ui/UiSkeletonRows.vue'
import UiSwitch from '../ui/UiSwitch.vue'
import SettingGroup from './SettingGroup.vue'
import SettingRow from './SettingRow.vue'
import API from '/src/model/api'
import { useAuth } from '/src/model/auth'
import { useUi } from '/src/model/ui'
import { timeAgo } from '/src/lib/format'
import { useI18n } from '/src/i18n'

// Every paired app listed above (everyone's, for an admin).
const props = defineProps({ devices: { type: Array, default: () => [] } })
const emit = defineEmits(['signed-out'])

const { t, locale } = useI18n()
const ui = useUi()
const auth = useAuth()

const browsers = ref([])
const loaded = ref(false)
const failed = ref(false)
const busy = ref('')

const everywhereOpen = ref(false)
const keepThis = ref(true)
const keptApps = ref([])
const signingOut = ref(false)
const apps = computed(() =>
  props.devices.filter((d) => d.user_id === auth.user.value?.id)
)

function fail(err) {
  ui.toast(err?.response?.data?.detail || t('toast.actionFailed'), {
    kind: 'error',
  })
}

async function load() {
  try {
    browsers.value = (await API.listBrowsers()).data || []
    failed.value = false
  } catch {
    failed.value = true
  } finally {
    loaded.value = true
  }
}

function nameOf(browser) {
  return browser.name || t('browsers.unknown')
}

function detailsOf(browser) {
  return [
    t('apps.lastSeen', { when: timeAgo(browser.last_seen_at, locale.value) }),
    browser.last_ip,
  ]
    .filter(Boolean)
    .join(' · ')
}

async function setKeep(browser, keep) {
  busy.value = browser.id
  try {
    await API.keepBrowser(browser.id, keep)
    browser.keep_signed_in = keep
    // This one's cookie lasts as long as its session: get it renewed.
    if (browser.current) await auth.load()
  } catch (err) {
    fail(err)
    await load()
  } finally {
    busy.value = ''
  }
}

async function signOut(browser) {
  const ok = await ui.confirm({
    title: t('browsers.signOutTitle', { name: nameOf(browser) }),
    body: t('browsers.signOutBody'),
    confirmLabel: t('account.signOut'),
    danger: true,
  })
  if (!ok) return
  if (browser.current) {
    await auth.signOut()
    return
  }
  try {
    await API.signOutBrowser(browser.id)
    browsers.value = browsers.value.filter((b) => b.id !== browser.id)
  } catch (err) {
    fail(err)
    await load()
  }
}

function openEverywhere() {
  keepThis.value = true
  keptApps.value = []
  everywhereOpen.value = true
}

function keepApp(id, keep) {
  keptApps.value = keep
    ? [...keptApps.value, id]
    : keptApps.value.filter((kept) => kept !== id)
}

async function signOutEverywhere() {
  signingOut.value = true
  try {
    await API.signOutEverywhere({
      keepThisBrowser: keepThis.value,
      keepDevices: keptApps.value,
    })
    if (!keepThis.value) {
      window.location.reload()
      return
    }
    everywhereOpen.value = false
    emit('signed-out')
    await load()
  } catch (err) {
    fail(err)
  } finally {
    signingOut.value = false
  }
}

onMounted(load)
</script>
