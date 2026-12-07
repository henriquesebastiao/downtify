<template>
  <SettingGroup
    :title="t('listenbrainz.title')"
    :description="t('listenbrainz.hint')"
  >
    <Transition name="reveal" mode="out-in">
      <div v-if="!status" key="skeleton" class="flex flex-col gap-2 px-5 py-4">
        <UiSkeleton class="h-4 w-48" />
        <UiSkeleton class="h-3 w-72" />
      </div>
      <div v-else key="ready" class="flex flex-col">
        <!-- Is Navidrome already sending this person's plays? -->
        <SettingRow
          :label="t('listenbrainz.navidrome')"
          :description="t('listenbrainz.navidromeHint')"
        >
          <UiSwitch
            :model-value="status.navidrome_sends"
            :disabled="busy"
            :aria-label="t('listenbrainz.navidrome')"
            @update:model-value="setSwitch('navidrome_sends', $event)"
          />
        </SettingRow>
        <Transition name="reveal">
          <div v-if="status.navidrome_sends" class="px-5 pb-4">
            <div
              class="flex items-start gap-2.5 rounded-control bg-warn/10 px-3 py-2.5 text-[13px] text-pretty text-warn"
              role="note"
            >
              <AppIcon name="alert" :size="16" class="mt-0.5 shrink-0" />
              <span>{{ t('listenbrainz.navidromeOn') }}</span>
            </div>
          </div>
        </Transition>

        <!-- Send my plays -->
        <SettingRow
          :label="t('listenbrainz.enable')"
          :description="
            status.navidrome_sends
              ? t('listenbrainz.enableNavidrome')
              : status.token_set
                ? t('listenbrainz.enableHint')
                : t('listenbrainz.enableNoToken')
          "
        >
          <UiSwitch
            :model-value="status.enabled && !status.navidrome_sends"
            :disabled="busy || status.navidrome_sends || !status.token_set"
            :aria-label="t('listenbrainz.enable')"
            @update:model-value="setSwitch('enabled', $event)"
          />
        </SettingRow>

        <!-- The user token -->
        <SettingRow
          :label="t('listenbrainz.token')"
          :description="t('listenbrainz.tokenHint')"
          stacked
        >
          <form
            class="flex w-full flex-col gap-3"
            @submit.prevent="saveToken(draft)"
          >
            <p class="text-[13px] text-pretty text-muted">
              {{ t('listenbrainz.tokenWhere') }}
              <a
                href="https://listenbrainz.org/settings/"
                target="_blank"
                rel="noopener"
                class="text-accent underline"
                >listenbrainz.org/settings</a
              >
            </p>
            <div class="flex flex-wrap items-end gap-2">
              <UiInput
                v-model.trim="draft"
                class="min-w-[220px] flex-1"
                type="password"
                mono
                icon="lock"
                :label="t('listenbrainz.token')"
                :placeholder="
                  status.token_set
                    ? `•••• ${status.token_hint}`
                    : t('listenbrainz.tokenPlaceholder')
                "
              />
              <UiButton
                type="submit"
                variant="primary"
                icon="check"
                :loading="saving"
                :disabled="!draft"
              >
                {{ t('listenbrainz.save') }}
              </UiButton>
              <UiButton
                v-if="status.token_set"
                variant="ghost"
                icon="x"
                :disabled="saving"
                @click="saveToken('')"
              >
                {{ t('listenbrainz.remove') }}
              </UiButton>
            </div>
            <UiInput
              v-model.trim="server"
              :label="t('listenbrainz.server')"
              :placeholder="status.default_server"
              icon="server"
            />
            <p class="text-[12px] text-pretty text-faint">
              {{ t('listenbrainz.serverHint') }}
            </p>
          </form>
        </SettingRow>

        <!-- How it's going -->
        <div
          v-if="status.token_set || error"
          class="flex flex-col gap-1 px-5 py-4 text-[13px]"
          role="status"
        >
          <p v-if="error" class="text-danger">{{ error }}</p>
          <template v-else>
            <p v-if="status.refused" class="text-danger">
              {{ t('listenbrainz.refused') }}
            </p>
            <p v-else-if="status.user_name" class="text-fg-2">
              {{ t('listenbrainz.connected', { name: status.user_name }) }}
            </p>
            <p v-if="status.sent" class="text-muted">
              {{
                t('listenbrainz.sent', {
                  count: status.sent,
                  when: status.last_sent
                    ? timeAgo(status.last_sent, locale)
                    : '',
                })
              }}
            </p>
            <p v-if="status.pending" class="text-muted">
              {{ t('listenbrainz.pending', { count: status.pending }) }}
            </p>
            <p v-if="status.last_error && !status.refused" class="text-warn">
              {{ t('listenbrainz.retrying') }}
            </p>
          </template>
        </div>

        <!-- Weekly playlists ListenBrainz makes for this account, watched
             like any playlist; songs that leave them can be cleared. -->
        <div
          class="flex flex-col gap-3 border-t border-line px-5 py-4"
          aria-labelledby="lb-discovery-title"
        >
          <div class="flex flex-col gap-1">
            <h3
              id="lb-discovery-title"
              class="text-[14px] font-semibold text-fg"
            >
              {{ t('listenbrainz.discovery.title') }}
            </h3>
            <p class="text-[13px] text-pretty text-muted">
              {{ t('listenbrainz.discovery.hint') }}
            </p>
          </div>
          <p
            v-if="discovery && !discovery.user_name"
            class="text-[13px] text-pretty text-muted"
            role="note"
          >
            {{ t('listenbrainz.discovery.needToken') }}
          </p>
          <template v-else-if="discovery">
            <div
              v-for="item in discovery.playlists"
              :key="item.kind"
              class="flex flex-col gap-3 rounded-control border border-line px-4 py-3"
            >
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex min-w-0 flex-col">
                  <span class="text-[14px] font-medium text-fg">{{
                    t(`listenbrainz.discovery.kinds.${kindKey(item.kind)}`)
                  }}</span>
                  <span class="text-[12px] text-pretty text-muted">{{
                    t(`listenbrainz.discovery.kindHints.${kindKey(item.kind)}`)
                  }}</span>
                </div>
                <RouterLink
                  v-if="item.watch"
                  :to="`/monitor/watch/${item.watch.id}`"
                  class="text-[13px] text-accent underline"
                  >{{ t('listenbrainz.discovery.open') }}</RouterLink
                >
                <UiButton
                  v-else
                  variant="secondary"
                  icon="plus"
                  :loading="adding === item.kind"
                  :disabled="!!adding"
                  @click="watch(item)"
                >
                  {{ t('listenbrainz.discovery.watch') }}
                </UiButton>
              </div>

              <template v-if="item.watch">
                <fieldset class="flex flex-col gap-2">
                  <legend class="mb-1 text-[13px] font-medium text-fg-2">
                    {{ t('listenbrainz.discovery.oldSongs') }}
                  </legend>
                  <label
                    v-for="mode in MODES"
                    :key="mode"
                    class="flex cursor-pointer items-start gap-2.5 rounded-control px-2 py-1.5 hover:bg-surface-2"
                  >
                    <input
                      type="radio"
                      class="mt-1 accent-accent"
                      :name="`lb-mode-${item.kind}`"
                      :value="mode"
                      :checked="item.watch.mode === mode"
                      :disabled="!!savingOptions"
                      @change="setOptions(item.watch, { mode })"
                    />
                    <span class="flex flex-col">
                      <span class="text-[13px] text-fg">{{
                        t(`listenbrainz.discovery.modes.${mode}`)
                      }}</span>
                      <span class="text-[12px] text-pretty text-muted">{{
                        t(`listenbrainz.discovery.modeHints.${mode}`, {
                          weeks: item.watch.weeks,
                          plays: KEEP_PLAYS,
                        })
                      }}</span>
                    </span>
                  </label>
                </fieldset>
                <div
                  v-if="item.watch.mode !== 'keep'"
                  class="flex flex-wrap items-end gap-2"
                >
                  <UiInput
                    class="w-48"
                    type="number"
                    min="1"
                    max="52"
                    inputmode="numeric"
                    :label="t('listenbrainz.discovery.weeks')"
                    :model-value="item.watch.weeks"
                    @change="setWeeks(item.watch, $event)"
                  />
                </div>
                <p
                  v-if="item.watch.out || item.watch.kept || item.watch.trashed"
                  class="text-[12px] text-muted"
                >
                  {{
                    t('listenbrainz.discovery.counts', {
                      out: item.watch.out,
                      kept: item.watch.kept,
                      trashed: item.watch.trashed,
                    })
                  }}
                </p>
                <template v-if="item.watch.mode !== 'keep'">
                  <p
                    v-for="note in notes"
                    :key="note"
                    class="flex items-start gap-2 text-[12px] text-pretty text-warn"
                    role="note"
                  >
                    <AppIcon name="alert" :size="14" class="mt-0.5 shrink-0" />
                    <span>{{ t(`listenbrainz.discovery.notes.${note}`) }}</span>
                  </p>
                </template>
              </template>
            </div>
          </template>
          <p v-if="discoveryError" class="text-[13px] text-danger">
            {{ discoveryError }}
          </p>
        </div>
      </div>
    </Transition>
  </SettingGroup>
</template>

<script setup>
// Settings > Apps > ListenBrainz: the signed-in account's own plays sent
// to its own ListenBrainz profile (downtify/web/routes/listenbrainz.py).
// Every account sets this for itself, admins too. "Navidrome sends my
// plays already" stops Downtify sending, as the person asked.
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppIcon from '../ui/AppIcon.vue'
import UiButton from '../ui/UiButton.vue'
import UiInput from '../ui/UiInput.vue'
import UiSkeleton from '../ui/UiSkeleton.vue'
import UiSwitch from '../ui/UiSwitch.vue'
import SettingGroup from './SettingGroup.vue'
import SettingRow from './SettingRow.vue'
import API from '/src/model/api'
import monitorAPI from '/src/model/monitor'
import { timeAgo } from '/src/lib/format'
import { useI18n } from '/src/i18n'

const { t, locale } = useI18n()

const status = ref(null)
const draft = ref('')
const server = ref('')
const saving = ref(false)
const busy = ref(false)
const error = ref('')

// Weekly playlists (downtify/monitor/discovery_rotation.py): what to do
// with songs that leave a watched one. "keep" is the default.
const MODES = ['keep', 'unless_kept', 'unless_played']
const KEEP_PLAYS = 3
const discovery = ref(null)
const discoveryError = ref('')
const adding = ref('')
const savingOptions = ref(false)

// i18n keys can't hold dashes nicely: weekly-exploration -> weeklyExploration
function kindKey(kind) {
  return kind.replace(/-(\w)/g, (_, c) => c.toUpperCase())
}

// Why songs may not be removed yet, shown under a cleanup choice.
const notes = computed(() => {
  const d = discovery.value
  if (!d) return []
  const out = []
  if (!d.admin) out.push('notAdmin')
  else if (!d.trash_on) out.push('trashOff')
  if (!d.navidrome_on) out.push('noNavidrome')
  return out
})

async function loadDiscovery() {
  try {
    discovery.value = (await API.listenbrainzDiscovery()).data
  } catch {
    discovery.value = null
  }
}

async function watch(item) {
  adding.value = item.kind
  discoveryError.value = ''
  try {
    await monitorAPI.addMonitoredPlaylist(
      item.url,
      discovery.value.interval_minutes
    )
    await loadDiscovery()
  } catch (err) {
    discoveryError.value =
      err?.response?.data?.detail || t('toast.actionFailed')
  } finally {
    adding.value = ''
  }
}

async function setOptions(watched, values) {
  savingOptions.value = true
  discoveryError.value = ''
  try {
    discovery.value = (
      await API.listenbrainzDiscoveryOptions(watched.id, values)
    ).data
  } catch (err) {
    discoveryError.value =
      err?.response?.data?.detail || t('toast.actionFailed')
    await loadDiscovery()
  } finally {
    savingOptions.value = false
  }
}

function setWeeks(watched, event) {
  const weeks = Number(event?.target?.value ?? event)
  if (!Number.isInteger(weeks) || weeks < 1 || weeks > 52) return
  if (weeks !== watched.weeks) setOptions(watched, { weeks })
}

function shown(data) {
  status.value = data
  server.value = data?.server || ''
}

async function load() {
  try {
    shown((await API.listenbrainzStatus()).data)
  } catch {
    shown({ enabled: false, navidrome_sends: false, token_set: false })
  }
}

// What went wrong saving the token, in the reader's language.
function saveError(err) {
  const code = err?.response?.status
  const detail = err?.response?.data?.detail || ''
  if (code === 502) return t('listenbrainz.unreachable')
  if (code === 400 && detail.includes('refused')) {
    return t('listenbrainz.tokenRefused')
  }
  if (code === 400 && detail.includes('server')) {
    return t('listenbrainz.serverBad')
  }
  if (code === 400) return t('listenbrainz.tokenBad')
  return detail || t('toast.actionFailed')
}

async function saveToken(token) {
  saving.value = true
  error.value = ''
  try {
    shown((await API.listenbrainzSetToken(token, server.value)).data)
    draft.value = ''
    loadDiscovery()
  } catch (err) {
    error.value = saveError(err)
  } finally {
    saving.value = false
  }
}

async function setSwitch(name, value) {
  busy.value = true
  error.value = ''
  try {
    shown((await API.listenbrainzSwitches({ [name]: value })).data)
  } catch (err) {
    error.value = err?.response?.data?.detail || t('toast.actionFailed')
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  load()
  loadDiscovery()
})
</script>
