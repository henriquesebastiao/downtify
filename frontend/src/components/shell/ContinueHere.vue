<template>
  <!-- Only there while another device of the account is connected, or a sync group exists. -->
  <Transition name="swap">
    <div
      v-if="devices.length || sync.others.value.length || sync.group.value"
      ref="rootEl"
      class="relative inline-flex"
    >
      <UiIconButton
        icon="devices"
        :label="t('handoff.devices')"
        :active="open"
        class="text-accent"
        aria-haspopup="dialog"
        :aria-expanded="open"
        @click="toggle"
      />
      <Transition name="menu">
        <div
          v-if="open"
          role="dialog"
          :aria-label="t('handoff.devices')"
          class="absolute top-full right-0 z-[70] mt-2 w-[min(22rem,calc(100vw-2rem))] origin-top-right overflow-y-auto overscroll-contain rounded-[12px] border border-line-3 bg-surface pt-1.5 pb-1 shadow-float"
          style="max-height: min(32rem, calc(100vh - 6rem))"
          @keydown.esc.stop="close(true)"
        >
          <p class="eyebrow px-3.5 pt-2 pb-1.5">{{ t('handoff.devices') }}</p>

          <!-- The browser refused to start the sound: one tap lifts it. -->
          <div
            v-if="sync.needsGesture.value"
            class="mx-2 mb-2 flex items-center gap-2 rounded-[10px] bg-accent/10 px-3 py-2"
          >
            <p class="min-w-0 flex-1 text-xs text-fg">
              {{ t('sync.joinPrompt') }}
            </p>
            <button type="button" :class="linkButton" @click="sync.join()">
              {{ t('sync.join') }}
            </button>
          </div>

          <!-- What plays: one card and one row of controls for the group. -->
          <section
            v-if="sync.group.value"
            class="mx-2 mb-2 rounded-[10px] bg-surface-2 p-3"
            :aria-label="t('player.nowPlaying')"
          >
            <div class="flex items-center gap-3">
              <CoverArt
                :thumb="150"
                :src="nowTrack?.hasCover ? nowTrack.cover : ''"
                :name="nowTrack ? nowTrack.album || nowTrack.title : ''"
                rounded="rounded-[8px]"
                :letter-size="16"
                :icon-size="18"
                class="size-12"
              />
              <div class="min-w-0 flex-1">
                <p class="truncate text-sm font-semibold text-fg">
                  {{ nowTrack ? nowTrack.title : t('handoff.nothingPlaying') }}
                </p>
                <p v-if="nowTrack?.artist" class="truncate text-xs text-muted">
                  {{ nowTrack.artist }}
                </p>
              </div>
            </div>
            <div class="mt-2 flex items-center justify-center gap-2">
              <UiIconButton
                icon="skip-back"
                :label="t('handoff.previous')"
                :disabled="!nowTrack"
                @click="sync.controlGroup('previous')"
              />
              <UiIconButton
                :icon="sync.groupPlaying.value ? 'pause' : 'play'"
                round
                size="lg"
                :label="
                  sync.groupPlaying.value
                    ? t('handoff.pause')
                    : t('handoff.play')
                "
                :disabled="!nowTrack"
                active
                class="bg-accent/12"
                @click="
                  sync.controlGroup(sync.groupPlaying.value ? 'pause' : 'play')
                "
              />
              <UiIconButton
                icon="skip-forward"
                :label="t('handoff.next')"
                :disabled="!nowTrack"
                @click="sync.controlGroup('next')"
              />
            </div>
          </section>

          <!-- The group: one line a device; a tap plays only there, the speaker adds or removes it. -->
          <ul v-if="members.length">
            <li
              v-for="row in members"
              :key="row.id"
              class="flex flex-wrap items-center gap-x-1 px-2"
            >
              <button
                type="button"
                class="press transition-press flex min-w-0 flex-1 items-center gap-3 rounded-control px-1.5 py-2 text-left hover:bg-surface-2 disabled:pointer-events-none"
                :disabled="row.sounds && soundCount <= 1"
                :aria-label="t('sync.playThere') + ' · ' + row.name"
                @click="sync.playThere(row)"
              >
                <AppIcon
                  :name="kindIcon(row.kind)"
                  :size="18"
                  class="shrink-0"
                  :class="row.sounds ? 'text-accent' : 'text-muted'"
                />
                <span class="min-w-0 flex-1">
                  <span class="block truncate text-sm font-medium text-fg">
                    {{ row.name }}
                  </span>
                  <span
                    v-if="row.self && row.name !== t('sync.thisDevice')"
                    class="block truncate text-xs text-muted"
                  >
                    {{ t('sync.thisDevice') }}
                  </span>
                </span>
              </button>
              <UiIconButton
                :icon="row.sounds ? 'volume' : 'volume-mute'"
                toggle
                :active="row.sounds"
                :disabled="row.sounds && soundCount <= 1"
                :label="t('sync.soundOn', { device: row.name })"
                :title="
                  row.sounds && soundCount <= 1
                    ? t('sync.lastSpeaker')
                    : t('sync.soundOn', { device: row.name })
                "
                @click="sync.toggleOutput(row)"
              />
              <!-- On its own full-width line: a short slider is too coarse to aim. -->
              <DeviceVolume
                v-if="volumeOf(row.id, row.self) !== null"
                :name="row.name"
                :level="volumeOf(row.id, row.self)"
                class="mb-1 mr-3 ml-9 basis-full"
                @input="setVolume(row.id, row.name, row.self, $event)"
                @commit="deviceVolume.commit(row.id, row.self)"
              />
            </li>
          </ul>
          <div
            v-if="members.length > 1"
            class="flex items-start gap-2 px-3.5 pt-1 pb-2"
          >
            <p class="min-w-0 flex-1 text-xs text-muted">
              {{ t('sync.outputHint') }}
            </p>
            <button
              v-if="!allSound"
              type="button"
              :class="linkButton"
              @click="sync.playAll()"
            >
              {{ t('sync.playAll') }}
            </button>
          </div>

          <!-- Devices that play on their own, outside any group. -->
          <template v-if="independent.length || idleOutside.length">
            <p v-if="members.length" class="eyebrow px-3.5 pt-2 pb-1">
              {{ t('sync.ownPlayback') }}
            </p>
            <ul>
              <li v-for="session in independent" :key="session.id" class="px-2">
                <div class="flex items-center gap-3 px-1.5 py-2">
                  <AppIcon
                    :name="kindIcon(deviceKind(session.client))"
                    :size="18"
                    class="shrink-0"
                    :class="session.paused ? 'text-muted' : 'text-accent'"
                  />
                  <div class="min-w-0 flex-1">
                    <p class="truncate text-sm font-medium text-fg">
                      {{ session.client }}
                    </p>
                    <p class="truncate text-xs text-muted">
                      {{ sessionLabel(session) || t('handoff.nothingPlaying') }}
                      <span class="sr-only">
                        ({{
                          session.paused
                            ? t('handoff.paused')
                            : t('handoff.playing')
                        }})
                      </span>
                    </p>
                  </div>
                  <div class="flex shrink-0 items-center">
                    <UiIconButton
                      icon="skip-back"
                      size="sm"
                      :label="t('handoff.previous') + ' · ' + session.client"
                      @click="sync.drive(session, 'previous')"
                    />
                    <UiIconButton
                      :icon="session.paused ? 'play' : 'pause'"
                      size="sm"
                      :label="
                        (session.paused
                          ? t('handoff.play')
                          : t('handoff.pause')) +
                        ' · ' +
                        session.client
                      "
                      @click="
                        sync.drive(session, session.paused ? 'play' : 'pause')
                      "
                    />
                    <UiIconButton
                      icon="skip-forward"
                      size="sm"
                      :label="t('handoff.next') + ' · ' + session.client"
                      @click="sync.drive(session, 'next')"
                    />
                  </div>
                </div>
                <div
                  v-if="volumeOf(session.id) !== null"
                  class="flex items-center gap-2 pb-1 pl-[2.625rem]"
                >
                  <AppIcon
                    name="volume"
                    :size="14"
                    class="shrink-0 text-muted"
                  />
                  <DeviceVolume
                    :name="session.client"
                    :level="volumeOf(session.id)"
                    class="min-w-0 flex-1"
                    @input="
                      setVolume(session.id, session.client, false, $event)
                    "
                    @commit="deviceVolume.commit(session.id)"
                  />
                </div>
                <div
                  v-if="handoff.canContinueFrom(session) || canListen"
                  class="flex flex-wrap gap-x-1 gap-y-0.5 pb-1.5 pl-[2.625rem]"
                >
                  <button
                    v-if="handoff.canContinueFrom(session)"
                    type="button"
                    :class="linkButton"
                    :aria-label="
                      t('handoff.continueHere') + ' · ' + session.client
                    "
                    @click="continueHere(session)"
                  >
                    {{ t('handoff.continueHere') }}
                  </button>
                  <button
                    v-if="canListen"
                    type="button"
                    :class="linkButton"
                    :aria-label="
                      t('handoff.listenThere') + ' · ' + session.client
                    "
                    @click="listenThere(session)"
                  >
                    {{ t('handoff.listenThere') }}
                  </button>
                </div>
              </li>
              <li
                v-for="idle in idleOutside"
                :key="idle.id"
                class="flex items-center gap-3 px-3.5 py-2"
              >
                <AppIcon
                  :name="kindIcon(deviceKind(idle.label))"
                  :size="18"
                  class="shrink-0 text-muted"
                />
                <div class="min-w-0 flex-1">
                  <p class="truncate text-sm font-medium text-fg">
                    {{ idle.label }}
                  </p>
                  <p class="truncate text-xs text-muted">
                    {{ t('handoff.nothingPlaying') }}
                  </p>
                  <DeviceVolume
                    v-if="volumeOf(idle.id) !== null"
                    :name="idle.label"
                    :level="volumeOf(idle.id)"
                    class="w-full"
                    @input="setVolume(idle.id, idle.label, false, $event)"
                    @commit="deviceVolume.commit(idle.id)"
                  />
                </div>
              </li>
            </ul>
          </template>

          <!-- Alone: nothing to sync with yet. -->
          <p
            v-if="!members.length && !independent.length && !idleOutside.length"
            class="px-3.5 py-3 text-sm text-muted"
          >
            {{ t('sync.alone') }}
          </p>

          <!-- No group yet: pick the devices to play in sync. -->
          <div
            v-if="!sync.group.value && candidates.length >= 2"
            class="px-3.5 py-2"
          >
            <fieldset v-if="picking" class="space-y-1">
              <legend class="text-xs font-medium text-fg">
                {{ t('sync.pickDevices') }}
              </legend>
              <label
                v-for="candidate in candidates"
                :key="candidate.id"
                class="flex cursor-pointer items-center gap-2 py-1 text-sm text-fg"
              >
                <input
                  v-model="picked"
                  type="checkbox"
                  :value="candidate.id"
                  class="size-4 accent-accent"
                />
                <span class="truncate">{{ candidate.client }}</span>
              </label>
              <div class="flex gap-x-1 pt-1">
                <button
                  type="button"
                  :class="linkButton"
                  :disabled="picked.length < 2"
                  @click="startSync"
                >
                  {{ t('sync.start') }}
                </button>
                <button
                  type="button"
                  :class="linkButton"
                  @click="picking = false"
                >
                  {{ t('sync.cancel') }}
                </button>
              </div>
            </fieldset>
            <button
              v-else
              type="button"
              :class="linkButton"
              @click="openPicker"
            >
              {{ t('sync.playInSync') }}
            </button>
          </div>

          <!-- Settings, folded away. -->
          <div class="mt-1 border-t border-line">
            <button
              type="button"
              class="press transition-press flex w-full items-center justify-between gap-2 px-3.5 py-2.5 text-left text-sm font-medium text-fg hover:bg-surface-2"
              :aria-expanded="settingsOpen"
              aria-controls="devices-settings"
              @click="settingsOpen = !settingsOpen"
            >
              <span class="flex items-center gap-2">
                <AppIcon name="sliders" :size="15" class="text-muted" />
                {{ t('sync.settings') }}
              </span>
              <AppIcon
                :name="settingsOpen ? 'chevron-up' : 'chevron-down'"
                :size="14"
                class="text-muted"
              />
            </button>
            <Transition name="collapse">
              <div
                v-if="settingsOpen"
                id="devices-settings"
                class="space-y-4 px-3.5 pt-1 pb-3"
              >
                <div v-if="sync.group.value">
                  <label
                    for="sync-delay"
                    class="flex items-center justify-between text-xs font-medium text-fg"
                  >
                    {{ t('sync.delay') }}
                    <span class="tabular-nums text-muted">
                      {{ t('sync.delayValue', { ms: sync.userDelayMs.value }) }}
                    </span>
                  </label>
                  <div class="mt-1 flex items-center gap-1">
                    <UiIconButton
                      icon="minus"
                      size="sm"
                      :label="t('sync.delayLess')"
                      @click="sync.setDelay(sync.userDelayMs.value - 10)"
                    />
                    <input
                      id="sync-delay"
                      type="range"
                      min="-500"
                      max="500"
                      step="10"
                      :value="sync.userDelayMs.value"
                      aria-describedby="sync-delay-hint"
                      class="min-w-0 flex-1 accent-accent"
                      @input="sync.setDelay($event.target.value)"
                    />
                    <UiIconButton
                      icon="plus"
                      size="sm"
                      :label="t('sync.delayMore')"
                      @click="sync.setDelay(sync.userDelayMs.value + 10)"
                    />
                  </div>
                  <p id="sync-delay-hint" class="text-xs text-muted">
                    {{ t('sync.delayHint') }}
                  </p>
                  <p class="text-xs tabular-nums text-muted">
                    {{
                      t('sync.latency', {
                        ms: Math.round(sync.measuredLatency.value * 1000),
                      })
                    }}
                  </p>
                </div>
                <UiInput
                  :model-value="sync.deviceName.value"
                  :label="t('sync.deviceName')"
                  :hint="t('sync.deviceNameHint')"
                  :placeholder="t('sync.deviceNamePlaceholder')"
                  autocomplete="off"
                  @change="sync.setDeviceName"
                />
                <UiSwitch
                  :model-value="sync.autoSync.value"
                  :label="t('sync.autoSync')"
                  :description="t('sync.autoSyncHint')"
                  @update:model-value="sync.setAutoSync"
                />
                <div
                  v-if="sync.group.value"
                  class="flex flex-wrap gap-x-1 gap-y-0.5"
                >
                  <button
                    v-if="sync.role.value"
                    type="button"
                    :class="linkButton"
                    @click="sync.leave()"
                  >
                    {{ t('sync.leave') }}
                  </button>
                  <button
                    type="button"
                    :class="linkButton"
                    @click="sync.stop()"
                  >
                    {{ t('sync.stop') }}
                  </button>
                </div>
              </div>
            </Transition>
          </div>
        </div>
      </Transition>
    </div>
  </Transition>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import CoverArt from '../ui/CoverArt.vue'
import DeviceVolume from './DeviceVolume.vue'
import UiIconButton from '../ui/UiIconButton.vue'
import UiInput from '../ui/UiInput.vue'
import UiSwitch from '../ui/UiSwitch.vue'
import { sessionLabel } from '/src/lib/handoff'
import { deviceKind } from '/src/lib/sync'
import { useDeviceVolume } from '/src/model/deviceVolume'
import { useHandoff } from '/src/model/handoff'
import { usePlayer } from '/src/model/player'
import { useSync } from '/src/model/sync'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const handoff = useHandoff()
const sync = useSync()
const player = usePlayer()
const deviceVolume = useDeviceVolume()

// A device's own volume (not the group's sound switch): this tab's player
// directly, another device by an order. `null`: it never said, no slider.
const volumeOf = (id, self = false) => deviceVolume.levelOf(id, self)
const setVolume = (id, name, self, level) =>
  deviceVolume.setLevel(id, name, self, level)

const linkButton =
  'press transition-press rounded-control px-2 py-1 text-xs font-medium text-accent hover:bg-accent/10 disabled:pointer-events-none disabled:opacity-50'

const open = ref(false)
// The settings (delay, name, automatic sync, leaving) start folded.
const settingsOpen = ref(false)
const rootEl = ref(null)

const devices = computed(() => handoff.sessions.value)
// Connected devices that play nothing (so aren't in the list above).
// A device with no name is a socket the server no longer knows: not listed.
const idleDevices = computed(() =>
  sync.idleDevices(devices.value).filter((d) => d.label)
)

// The group's devices, this one first: a name, what it is, whether it sounds.
const members = computed(() => {
  const rows = []
  for (const m of sync.group.value?.members || []) {
    const self = sync.isSelf(m)
    const session = devices.value.find((s) => s.id === m.id)
    const known = sync.present.value.find((d) => d.id === m.id)
    const name = self
      ? sync.deviceName.value ||
        sync.selfSession.value?.client ||
        t('sync.thisDevice')
      : session?.client || known?.label
    // A member that is neither playing nor connected (its socket closed and
    // the server has not pruned it yet) has no name to show: leave it out.
    if (!name) continue
    const hint = self
      ? `${name} ${globalThis.navigator?.userAgent || ''}`
      : name
    rows.push({
      id: m.id,
      self,
      name,
      kind: deviceKind(hint),
      sounds: m.output !== false,
    })
  }
  return [...rows.filter((r) => r.self), ...rows.filter((r) => !r.self)]
})
const soundCount = computed(() => members.value.filter((r) => r.sounds).length)
// Every member of the group sounds already.
const allSound = computed(() => members.value.every((r) => r.sounds))
// Devices that play by themselves: not in the group.
const independent = computed(() =>
  devices.value.filter((s) => !sync.memberRole(s))
)
const idleOutside = computed(() =>
  idleDevices.value.filter((d) => !members.value.some((m) => m.id === d.id))
)

// The song the group plays: this tab's own view of it while a member, else
// what the leader reports.
const nowTrack = computed(() => {
  if (!sync.group.value) return null
  let track = null
  if (sync.role.value) track = player.currentTrack.value
  else
    track =
      devices.value.find((s) => s.id === sync.group.value.leader?.id)?.track ||
      null
  if (!track) return null
  return {
    title: track.title || '',
    album: track.album || '',
    artist: track.artist || (track.artists || []).join(', '),
    cover: track.cover || '',
    hasCover: Boolean(track.hasCover),
  }
})

const kindIcon = (kind) =>
  kind === 'phone' ? 'smartphone' : kind === 'computer' ? 'monitor' : 'devices'

// "Listen there" needs a library song loaded in this tab.
const canListen = computed(() => handoff.canListenElsewhere())

// The devices that can join a group: this one (once it has reported
// something) and every other.
const candidates = computed(() => {
  const self = sync.selfSession.value
  const others = devices.value.map((d) => ({ ...d }))
  return self ? [{ ...self, client: t('sync.thisDevice') }, ...others] : others
})
const picking = ref(false)
const picked = ref([])
function openPicker() {
  picked.value = candidates.value.map((c) => c.id)
  picking.value = true
}

async function startSync() {
  const chosen = candidates.value.filter((c) => picked.value.includes(c.id))
  if (await sync.startGroup(chosen)) picking.value = false
}

function onOutside(event) {
  if (!rootEl.value?.contains(event.target)) close()
}

function close(refocus = false) {
  open.value = false
  if (refocus) rootEl.value?.querySelector('button')?.focus()
}

function toggle() {
  open.value = !open.value
  if (open.value) {
    handoff.refresh()
    sync.refreshSelf()
  }
}

function continueHere(session) {
  if (handoff.continueFrom(session)) close()
}

async function listenThere(session) {
  if (await handoff.listenThere(session)) close()
}

watch(open, (isOpen) => {
  if (isOpen) document.addEventListener('pointerdown', onOutside, true)
  else document.removeEventListener('pointerdown', onOutside, true)
})
watch(
  () => sync.group.value,
  (group) => {
    if (!group && !devices.value.length && !sync.others.value.length)
      open.value = false
  }
)
// The last other device went away while the panel was open.
watch(
  () => devices.value.length,
  (n) => {
    if (!n && !sync.group.value && !sync.others.value.length) open.value = false
  }
)
onBeforeUnmount(() =>
  document.removeEventListener('pointerdown', onOutside, true)
)
</script>
