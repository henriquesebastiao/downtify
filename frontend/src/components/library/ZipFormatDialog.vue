<template>
  <UiModal
    :open="Boolean(question)"
    :title="t('library.downloadZip')"
    :description="t('common.tracks', { count })"
    width="sm:max-w-md"
    @close="answer(null)"
  >
    <div class="flex flex-col gap-5">
      <div>
        <UiButton size="lg" class="w-full" @click="answer(ORIGINAL)">
          {{ t('library.zip.original') }}
        </UiButton>
        <p class="mt-2 text-[13px] text-muted">
          {{ t('library.zip.originalHint') }}
        </p>
      </div>
      <div role="group" :aria-labelledby="groupId">
        <p :id="groupId" class="mb-2 text-sm font-semibold text-fg">
          {{ t('library.zip.mp3') }}
        </p>
        <div class="grid grid-cols-4 gap-2">
          <UiButton
            v-for="bitrate in MP3_BITRATES"
            :key="bitrate"
            size="lg"
            class="tabular-nums"
            @click="answer(mp3(bitrate))"
          >
            {{ bitrate }}
          </UiButton>
        </div>
        <p class="mt-2 text-[13px] text-pretty text-muted">
          {{ t('library.zip.mp3Hint') }}
        </p>
      </div>
    </div>
    <template #footer>
      <UiButton variant="ghost" @click="answer(null)">{{
        t('common.cancel')
      }}</UiButton>
    </template>
  </UiModal>
</template>

<script setup>
// Every answer starts the download itself: no second click to confirm.
import { ref, useId, watch } from 'vue'
import UiButton from '../ui/UiButton.vue'
import UiModal from '../ui/UiModal.vue'
import { MP3_BITRATES, ORIGINAL, mp3 } from '/src/lib/zipFormat'
import { useZipDownload } from '/src/model/zipDownload'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const { question, answer } = useZipDownload()
const groupId = `zip-mp3-${useId()}`

// Kept while the dialog fades out, when the question is already answered.
const count = ref(question.value?.count || 0)
watch(question, (next) => {
  if (next) count.value = next.count
})
</script>
