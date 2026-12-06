<template>
  <SettingGroup :title="t('subsonic.title')" :description="t('subsonic.hint')">
    <!-- The admin's switches, saved with the rest (the save bar) -->
    <template v-if="auth.isAdmin.value">
      <SettingRow
        :label="t('subsonic.enable')"
        :description="t('subsonic.enableHint')"
      >
        <UiSwitch
          v-model="settings.subsonic_enabled"
          :aria-label="t('subsonic.enable')"
        />
      </SettingRow>
      <SettingRow
        :label="t('subsonic.online')"
        :description="t('subsonic.onlineHint')"
      >
        <UiSwitch
          v-model="settings.subsonic_online_search"
          :disabled="!settings.subsonic_enabled"
          :aria-label="t('subsonic.online')"
        />
      </SettingRow>
    </template>

    <Transition name="reveal" mode="out-in">
      <div v-if="!loaded" key="skeleton" class="flex flex-col gap-2 px-5 py-4">
        <UiSkeleton class="h-4 w-48" />
        <UiSkeleton class="h-3 w-72" />
      </div>
      <p
        v-else-if="!enabled"
        key="off"
        class="px-5 py-4 text-sm text-pretty text-muted"
      >
        {{ t('subsonic.off') }}
      </p>
      <SettingRow
        v-else
        key="connect"
        :label="t('subsonic.connect')"
        :description="t('subsonic.connectHint')"
        stacked
      >
        <div class="flex w-full flex-col gap-3">
          <dl class="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[auto_1fr]">
            <dt class="text-muted">{{ t('subsonic.server') }}</dt>
            <dd class="font-mono break-all select-all">{{ origin }}</dd>
            <dt class="text-muted">{{ t('subsonic.username') }}</dt>
            <dd class="font-mono break-all select-all">
              {{ info?.username || auth.user.value?.username }}
            </dd>
          </dl>
          <form
            class="flex w-full flex-col gap-2 sm:flex-row sm:items-end"
            @submit.prevent="makePassword"
          >
            <UiInput
              v-model="appName"
              class="min-w-0 flex-1"
              :label="t('subsonic.appName')"
              :placeholder="t('subsonic.appNamePlaceholder')"
              icon="monitor"
            />
            <UiButton type="submit" icon="plus" :loading="making">
              {{ t('subsonic.make') }}
            </UiButton>
          </form>
          <Transition name="reveal">
            <div v-if="password" class="flex flex-col gap-2">
              <p class="text-[13px] text-pretty text-warn" role="status">
                {{ t('subsonic.passwordOnce') }}
              </p>
              <div class="flex w-full flex-col gap-2 sm:flex-row sm:items-end">
                <UiInput
                  :model-value="password"
                  class="min-w-0 flex-1"
                  :label="t('subsonic.password')"
                  icon="lock"
                  mono
                  readonly
                />
                <UiButton icon="copy" @click="copy">
                  {{ copied ? t('subsonic.copied') : t('subsonic.copy') }}
                </UiButton>
              </div>
            </div>
          </Transition>
          <p class="text-[12px] text-pretty text-faint">
            {{ t('subsonic.listed') }}
          </p>
        </div>
      </SettingRow>
    </Transition>
  </SettingGroup>
</template>

<script setup>
// Settings > Apps > Subsonic apps: the Subsonic API (/rest) for apps like
// Symfonium or Feishin (downtify/web/routes/subsonic.py). Anyone signed in
// makes app passwords for their own account - each one is a paired app,
// listed and unpaired under Paired apps; an admin turns the API and its
// YouTube Music search on or off (saved with the save bar).
import { computed, onMounted, ref } from 'vue'
import UiButton from '../ui/UiButton.vue'
import UiInput from '../ui/UiInput.vue'
import UiSkeleton from '../ui/UiSkeleton.vue'
import UiSwitch from '../ui/UiSwitch.vue'
import SettingGroup from './SettingGroup.vue'
import SettingRow from './SettingRow.vue'
import API from '/src/model/api'
import { useAuth } from '/src/model/auth'
import { useSettingsManager } from '/src/model/settings'
import { useUi } from '/src/model/ui'
import { useI18n } from '/src/i18n'

const emit = defineEmits(['password-made'])
const { t } = useI18n()
const ui = useUi()
const auth = useAuth()
const { settings } = useSettingsManager()

const info = ref(null)
const loaded = ref(false)
const appName = ref('')
const password = ref('')
const making = ref(false)
const copied = ref(false)
const origin = computed(() => window.location.origin)
// An admin sees the switch as it stands (saved with the save bar).
const enabled = computed(() =>
  auth.isAdmin.value ? settings.subsonic_enabled !== false : info.value?.enabled
)

async function load() {
  try {
    const res = await API.subsonicInfo()
    info.value = res.data
  } catch {
    info.value = null
  } finally {
    loaded.value = true
  }
}

async function makePassword() {
  making.value = true
  copied.value = false
  try {
    const res = await API.subsonicPassword(appName.value.trim())
    password.value = res.data.password
    appName.value = ''
    emit('password-made')
  } catch (err) {
    ui.toast(err?.response?.data?.detail || t('toast.actionFailed'), {
      kind: 'error',
    })
  } finally {
    making.value = false
  }
}

async function copy() {
  try {
    await navigator.clipboard.writeText(password.value)
    copied.value = true
  } catch {
    // The password stays selectable in the box.
  }
}

onMounted(load)
</script>
