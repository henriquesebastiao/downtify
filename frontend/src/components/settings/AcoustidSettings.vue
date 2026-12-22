<template>
  <div class="flex flex-col gap-3 px-5 py-4">
    <div v-for="field in fields" :key="field.id" class="flex flex-col gap-3">
      <p class="text-[13px] text-pretty text-muted">
        {{ t(`settings.${field.hint}`) }}
        <a
          :href="`https://${field.link}`"
          target="_blank"
          rel="noopener"
          class="text-accent underline"
          >{{ field.link }}</a
        >
      </p>
      <div class="flex flex-wrap items-end gap-2">
        <UiInput
          v-model.trim="drafts[field.id]"
          class="min-w-[220px] flex-1"
          type="password"
          mono
          :label="t(`settings.${field.label}`)"
          :placeholder="
            field.set ? field.masked : t('settings.acoustidKeyPlaceholder')
          "
          :error="
            drafts[field.id] && !looksLikeKey(drafts[field.id])
              ? t('settings.acoustidBad')
              : ''
          "
        />
        <UiButton
          variant="primary"
          icon="check"
          :loading="saving === field.id"
          :disabled="!looksLikeKey(drafts[field.id])"
          @click="save(field, drafts[field.id])"
        >
          {{ t('settings.acoustidSaveKey') }}
        </UiButton>
        <UiButton
          v-if="field.set"
          variant="ghost"
          icon="x"
          :disabled="Boolean(saving)"
          @click="save(field, '')"
        >
          {{ t('settings.acoustidRemoveKey') }}
        </UiButton>
      </div>
    </div>
    <p
      v-if="status.keySet && !status.userKeySet"
      class="text-[13px] text-pretty text-warn"
    >
      {{ t('settings.acoustidUserKeyMissing') }}
    </p>
    <div>
      <UiButton
        icon="radar"
        :loading="testing"
        :disabled="!status.keySet"
        @click="test"
      >
        {{ t('settings.acoustidTest') }}
      </UiButton>
    </div>
    <p
      v-if="result"
      role="status"
      class="text-[13px]"
      :class="result.ok ? 'text-accent' : 'text-danger'"
    >
      {{ resultText(result) }}
    </p>
    <p
      class="text-[13px]"
      :class="status.fingerprinter ? 'text-muted' : 'text-danger'"
    >
      {{ t(`settings.${fingerprinterKey(status)}`) }}
    </p>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import UiButton from '../ui/UiButton.vue'
import UiInput from '../ui/UiInput.vue'
import {
  fingerprinterKey,
  keyTestMessage,
  looksLikeKey,
  normalizeAcoustid,
} from '/src/lib/acoustid'
import API from '/src/model/api'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const status = ref(normalizeAcoustid(null))
const drafts = reactive({ app: '', user: '' })
// The field being saved, '' when none is.
const saving = ref('')
const testing = ref(false)
const result = ref(null)

const fields = computed(() => [
  {
    id: 'app',
    label: 'acoustidKey',
    hint: 'acoustidKeyHint',
    link: 'acoustid.org/new-application',
    set: status.value.keySet,
    masked: status.value.keyHint,
    send: API.setAcoustidKey,
  },
  {
    id: 'user',
    label: 'acoustidUserKey',
    hint: 'acoustidUserKeyHint',
    link: 'acoustid.org/api-key',
    set: status.value.userKeySet,
    masked: status.value.userKeyHint,
    send: API.setAcoustidUserKey,
  },
])

function resultText(value) {
  const message = keyTestMessage(value)
  return message.key ? t(`settings.${message.key}`) : message.text
}

async function load() {
  try {
    status.value = normalizeAcoustid((await API.getAcoustid()).data)
  } catch {
    // Left as "not set up"; the settings page shows its own errors.
  }
}

async function save(field, key) {
  saving.value = field.id
  result.value = null
  try {
    status.value = normalizeAcoustid((await field.send(key)).data)
    drafts[field.id] = ''
  } catch (error) {
    result.value = {
      ok: false,
      detail: error?.response?.data?.detail || t('settings.acoustidSaveFailed'),
    }
  } finally {
    saving.value = ''
  }
}

async function test() {
  testing.value = true
  result.value = null
  try {
    result.value = (await API.testAcoustid()).data
  } catch {
    result.value = { ok: false, detail: t('settings.acoustidSaveFailed') }
  } finally {
    testing.value = false
  }
}

onMounted(load)
</script>
