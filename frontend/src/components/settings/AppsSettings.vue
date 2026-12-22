<template>
  <div class="flex min-w-0 flex-col gap-8">
    <!-- What this section is for -->
    <SettingGroup
      :title="t('apps.androidGroup')"
      :description="t('apps.androidHint')"
    >
      <div class="flex flex-col gap-4 px-5 py-4">
        <p class="text-sm text-pretty text-fg-2">{{ t('apps.androidBody') }}</p>
        <div
          class="flex items-start gap-2.5 rounded-control bg-warn/10 px-3 py-2.5 text-[13px] text-pretty text-warn"
          role="note"
        >
          <AppIcon name="alert" :size="16" class="mt-0.5 shrink-0" />
          <span>{{ t('apps.androidUnreleased') }}</span>
        </div>
        <div class="flex flex-wrap gap-2">
          <UiButton
            :href="ANDROID_REPO"
            icon="link"
            icon-right="arrow-up-right"
          >
            {{ t('apps.androidRepo') }}
          </UiButton>
        </div>
      </div>
    </SettingGroup>

    <SettingGroup :title="t('apps.iosGroup')" :description="t('apps.iosHint')">
      <div class="flex flex-col gap-4 px-5 py-4">
        <p class="text-sm text-pretty text-fg-2">{{ t('apps.iosBody') }}</p>
        <div class="flex flex-wrap gap-2">
          <UiButton :href="IOS_REPO" icon="link" icon-right="arrow-up-right">
            {{ t('apps.iosRepo') }}
          </UiButton>
        </div>
      </div>
    </SettingGroup>

    <!-- This server -->
    <SettingGroup
      :title="t('apps.serverGroup')"
      :description="t('apps.serverGroupHint')"
    >
      <SettingRow
        :label="t('apps.serverName')"
        :description="t('apps.serverNameHint')"
        stacked
      >
        <form
          v-if="auth.isAdmin.value"
          class="flex w-full flex-col gap-2 sm:flex-row sm:items-end"
          @submit.prevent="saveName"
        >
          <UiInput
            v-model="serverName"
            class="min-w-0 flex-1"
            :label="t('apps.serverName')"
            icon="server"
            :error="nameError"
          />
          <UiButton
            type="submit"
            :loading="savingName"
            :disabled="!serverName.trim() || serverName.trim() === info?.name"
          >
            {{ t('apps.save') }}
          </UiButton>
        </form>
        <p v-else-if="info" class="text-sm font-semibold">{{ info.name }}</p>
        <UiSkeleton v-else-if="!infoLoaded" class="h-4 w-40" />
        <UiSkeleton v-if="!info && !infoLoaded" class="mt-1 h-3 w-56" />
        <p v-if="info" class="text-[12px] text-faint">
          {{ t('apps.serverId', { id: info.server_id }) }} · Downtify
          {{ info.version }}
        </p>
      </SettingRow>
    </SettingGroup>

    <!-- Subsonic apps: the /rest API and app passwords -->
    <SubsonicSettings @password-made="loadDevices" />

    <!-- ListenBrainz: one's own plays sent to one's own profile -->
    <ListenBrainzSettings />

    <!-- AudioMuse-AI: mixes of songs that sound alike -->
    <AudioMuseSettings v-if="auth.isAdmin.value" />

    <!-- Aurral: Downtify as one of its download sources -->
    <AurralSettings v-if="auth.isAdmin.value" @key-made="loadDevices" />

    <!-- The Spotify companion: your own version of personal mixes -->
    <SpotifyCompanionSettings
      v-if="auth.isAdmin.value"
      @key-made="loadDevices"
    />

    <!-- Paired apps -->
    <SettingGroup
      :title="t('apps.devicesGroup')"
      :description="
        auth.isAdmin.value
          ? t('apps.devicesGroupAdminHint')
          : t('apps.devicesGroupHint')
      "
    >
      <div class="flex items-center justify-between gap-3 px-5 py-4">
        <UiSkeleton v-if="!devicesLoaded" class="h-4 w-28" />
        <p v-else class="text-sm text-muted">
          {{ t('apps.deviceCount', { count: devices.length }) }}
        </p>
        <UiButton variant="primary" icon="plus" @click="openPairing">
          {{ t('apps.pair') }}
        </UiButton>
      </div>
      <UiSkeletonRows
        v-if="!devicesLoaded"
        :count="2"
        cover="size-10"
        round
        action
        row-class="h-16 px-5"
        gap="gap-0"
      />
      <ul v-else-if="devices.length" class="flex animate-reveal flex-col">
        <li
          v-for="device in devices"
          :key="device.id"
          class="flex items-center gap-3 px-5 py-3"
        >
          <span
            class="flex size-10 shrink-0 items-center justify-center rounded-full bg-surface-2 text-muted"
          >
            <AppIcon name="monitor" :size="18" />
          </span>
          <span class="flex min-w-0 flex-1 flex-col">
            <span class="truncate text-sm font-semibold">{{
              device.name
            }}</span>
            <span class="truncate text-[12px] text-muted">
              {{ deviceDetails(device) }}
            </span>
          </span>
          <UiButton
            size="sm"
            variant="ghost"
            icon="trash"
            @click="revoke(device)"
          >
            {{ t('apps.revoke') }}
          </UiButton>
        </li>
      </ul>
    </SettingGroup>

    <!-- Signing out -->
    <SettingGroup
      v-if="!auth.authDisabled.value"
      :title="t('apps.signOutGroup')"
    >
      <SettingRow
        :label="t('apps.signOutEverywhere')"
        :description="t('apps.signOutEverywhereHint')"
      >
        <UiButton variant="danger" icon="lock" @click="signOutEverywhere">
          {{ t('apps.signOutEverywhereButton') }}
        </UiButton>
      </SettingRow>
    </SettingGroup>

    <!-- Pairing -->
    <UiModal
      :open="pairingOpen"
      :title="t('apps.pairTitle')"
      :description="t('apps.pairBody')"
      @close="closePairing"
    >
      <div class="flex flex-col items-center gap-4 px-5 py-5 sm:px-6">
        <template v-if="pairing && pairingState === 'pending'">
          <svg
            :viewBox="`-2 -2 ${qr.size + 4} ${qr.size + 4}`"
            class="size-56 rounded-[12px] bg-white"
            role="img"
            :aria-label="t('apps.qrLabel')"
            shape-rendering="crispEdges"
          >
            <path :d="qr.d" fill="#000" />
          </svg>
          <p class="text-[13px] text-muted">{{ t('apps.orTypeCode') }}</p>
          <p
            class="font-mono text-3xl font-semibold tracking-[0.2em] text-fg select-all"
          >
            {{ pairing.code }}
          </p>
          <p class="text-[13px] text-muted" aria-live="polite">
            {{ t('apps.expiresIn', { time: formatCountdown(remaining) }) }}
          </p>
        </template>
        <template v-else-if="pairingState === 'paired'">
          <span
            class="flex size-14 items-center justify-center rounded-full bg-accent/15 text-accent"
          >
            <AppIcon name="check" :size="28" />
          </span>
          <p class="text-center text-sm font-semibold">
            {{ t('apps.paired', { name: pairedName }) }}
          </p>
        </template>
        <template v-else>
          <p class="text-center text-sm text-muted">
            {{ t('apps.pairExpired') }}
          </p>
          <UiButton icon="refresh" @click="startPairing">
            {{ t('apps.newCode') }}
          </UiButton>
        </template>
      </div>
    </UiModal>
  </div>
</template>

<script setup>
// Settings > Apps: the server's name (an admin changes it), your paired
// apps - everyone's, for an admin - and pairing a new one to your
// account, and signing out everywhere. See downtify/auth/core.py.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import UiButton from '../ui/UiButton.vue'
import UiInput from '../ui/UiInput.vue'
import UiModal from '../ui/UiModal.vue'
import UiSkeleton from '../ui/UiSkeleton.vue'
import UiSkeletonRows from '../ui/UiSkeletonRows.vue'
import SettingGroup from './SettingGroup.vue'
import SettingRow from './SettingRow.vue'
import AudioMuseSettings from './AudioMuseSettings.vue'
import AurralSettings from './AurralSettings.vue'
import ListenBrainzSettings from './ListenBrainzSettings.vue'
import SubsonicSettings from './SubsonicSettings.vue'
import SpotifyCompanionSettings from './SpotifyCompanionSettings.vue'
import API from '/src/model/api'
import { useAuth } from '/src/model/auth'
import { useUi } from '/src/model/ui'
import { formatCountdown, pairingUri, qrPath } from '/src/lib/auth'
import { timeAgo } from '/src/lib/format'
import { useI18n } from '/src/i18n'

const { t, locale } = useI18n()
const ui = useUi()
const auth = useAuth()

// The Android client, still in development - no release yet.
const ANDROID_REPO = 'https://github.com/henriquesebastiao/downtify-android'
const IOS_REPO = 'https://github.com/michaelmoskie/Downtify-IOS-Client'

const info = ref(null)
const serverName = ref('')
const nameError = ref('')
const savingName = ref(false)
const devices = ref([])
const devicesLoaded = ref(false)
const infoLoaded = ref(false)

function errorOf(err) {
  return err?.response?.data?.detail || t('toast.actionFailed')
}

async function loadInfo() {
  try {
    const res = await API.getServerInfo()
    info.value = res.data
    serverName.value = res.data.name
  } catch {
    // Shown as missing; the page stays usable.
  } finally {
    infoLoaded.value = true
  }
}

async function loadDevices() {
  try {
    const res = await API.listDevices()
    devices.value = res.data || []
  } catch {
    devices.value = []
  } finally {
    devicesLoaded.value = true
  }
}

async function saveName() {
  savingName.value = true
  nameError.value = ''
  try {
    const res = await API.renameServer(serverName.value.trim())
    info.value = res.data
    serverName.value = res.data.name
    ui.toast(t('apps.saved'), { kind: 'success' })
  } catch (err) {
    nameError.value = errorOf(err)
  } finally {
    savingName.value = false
  }
}

function deviceDetails(device) {
  const parts = []
  if (auth.isAdmin.value && device.username)
    parts.push(t('apps.ownedBy', { name: device.username }))
  if (device.platform) parts.push(device.platform)
  if (device.last_seen_at)
    parts.push(
      t('apps.lastSeen', { when: timeAgo(device.last_seen_at, locale.value) })
    )
  if (device.last_ip) parts.push(device.last_ip)
  return parts.join(' · ')
}

async function revoke(device) {
  const ok = await ui.confirm({
    title: t('apps.revokeTitle', { name: device.name }),
    body: t('apps.revokeBody'),
    confirmLabel: t('apps.revoke'),
    danger: true,
  })
  if (!ok) return
  try {
    await API.revokeDevice(device.id)
    devices.value = devices.value.filter((d) => d.id !== device.id)
  } catch (err) {
    ui.toast(errorOf(err), { kind: 'error' })
  }
}

// ── Pairing ─────────────────────────────────────────────────────────
const pairingOpen = ref(false)
const pairing = ref(null)
const pairingState = ref('pending')
const pairedName = ref('')
const remaining = ref(0)
let timer = null
let offMessage = null

const qr = computed(() =>
  qrPath(
    pairingUri({
      origin: window.location.origin,
      serverId: info.value?.server_id,
      code: pairing.value?.code,
    })
  )
)

function stopTimers() {
  clearInterval(timer)
  timer = null
}

async function poll() {
  remaining.value = Math.max(0, remaining.value - 1)
  if (!pairing.value || pairingState.value !== 'pending') return
  if (remaining.value <= 0) {
    pairingState.value = 'expired'
    stopTimers()
    return
  }
  // Every other second is enough; the WebSocket usually tells first.
  if (remaining.value % 2) return
  try {
    const res = await API.getPairing(pairing.value.pairing_id)
    if (res.data.status === 'paired') onPaired(res.data.device)
    else if (res.data.status === 'expired') pairingState.value = 'expired'
  } catch {
    // Try again on the next tick.
  }
}

function onPaired(device) {
  if (pairingState.value === 'paired') return
  pairingState.value = 'paired'
  pairedName.value = device?.name || ''
  stopTimers()
  loadDevices()
}

async function startPairing() {
  stopTimers()
  pairingState.value = 'pending'
  try {
    const res = await API.startPairing()
    pairing.value = res.data
    remaining.value = res.data.expires_in
    timer = setInterval(poll, 1000)
  } catch (err) {
    pairingOpen.value = false
    ui.toast(errorOf(err), { kind: 'error' })
  }
}

function openPairing() {
  pairingOpen.value = true
  startPairing()
}

function closePairing() {
  if (pairing.value && pairingState.value === 'pending')
    API.cancelPairing(pairing.value.pairing_id).catch(() => {})
  pairingOpen.value = false
  pairing.value = null
  stopTimers()
}

async function signOutEverywhere() {
  const ok = await ui.confirm({
    title: t('apps.signOutEverywhereTitle'),
    body: t('apps.signOutEverywhereBody'),
    confirmLabel: t('apps.signOutEverywhereButton'),
    danger: true,
  })
  if (!ok) return
  try {
    await API.signOutEverywhere()
    window.location.reload()
  } catch (err) {
    ui.toast(errorOf(err), { kind: 'error' })
  }
}

onMounted(() => {
  loadInfo()
  loadDevices()
  offMessage = API.onMessage((data) => {
    if (
      data?.type === 'device_paired' &&
      data.pairing_id === pairing.value?.pairing_id
    )
      onPaired(data.device)
  })
})

onBeforeUnmount(() => {
  stopTimers()
  offMessage?.()
})
</script>
