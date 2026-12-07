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
      </div>
    </Transition>
  </SettingGroup>
</template>

<script setup>
// Settings > Apps > ListenBrainz: the signed-in account's own plays sent
// to its own ListenBrainz profile (downtify/web/routes/listenbrainz.py).
// Every account sets this for itself, admins too. "Navidrome sends my
// plays already" stops Downtify sending, as the person asked.
import { onMounted, ref } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import UiButton from '../ui/UiButton.vue'
import UiInput from '../ui/UiInput.vue'
import UiSkeleton from '../ui/UiSkeleton.vue'
import UiSwitch from '../ui/UiSwitch.vue'
import SettingGroup from './SettingGroup.vue'
import SettingRow from './SettingRow.vue'
import API from '/src/model/api'
import { timeAgo } from '/src/lib/format'
import { useI18n } from '/src/i18n'

const { t, locale } = useI18n()

const status = ref(null)
const draft = ref('')
const server = ref('')
const saving = ref(false)
const busy = ref(false)
const error = ref('')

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

onMounted(load)
</script>
