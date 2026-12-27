<template>
  <UiModal
    :open="Boolean(target)"
    :title="t('changeCover.title')"
    :description="description"
    width="sm:max-w-3xl"
    @close="dismiss"
  >
    <div
      v-if="target"
      class="flex flex-col gap-5 sm:flex-row sm:items-start sm:gap-6"
    >
      <figure
        class="flex items-center gap-4 sm:w-44 sm:shrink-0 sm:flex-col sm:items-stretch sm:gap-2.5"
      >
        <CoverArt
          :src="picked ? picked.image : target.cover"
          :name="target.name"
          shadow
          :letter-size="52"
          class="size-24 sm:aspect-square sm:h-auto sm:w-full"
        />
        <figcaption class="min-w-0 text-[13px] text-muted" aria-live="polite">
          <span class="block font-semibold text-fg-3">{{
            picked ? t('changeCover.new') : t('changeCover.current')
          }}</span>
          <span v-if="pickedSize" class="tabular">{{ pickedSize }}</span>
        </figcaption>
      </figure>

      <div class="flex min-w-0 flex-1 flex-col gap-4">
        <form
          v-if="!libraryOnly"
          class="flex gap-2"
          @submit.prevent="submitQuery"
        >
          <label
            class="flex h-11 min-w-0 flex-1 items-center gap-2.5 rounded-control border border-line-3 bg-bg px-3.5 focus-within:border-accent"
          >
            <AppIcon
              :name="isLink ? 'link' : 'search'"
              :size="16"
              class="text-faint"
            />
            <span class="sr-only">{{ t('changeCover.searchLabel') }}</span>
            <input
              v-model="query"
              type="text"
              autocomplete="off"
              :placeholder="t('changeCover.searchLabel')"
              class="h-full min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-faint"
            />
          </label>
          <UiButton type="submit" icon="search" :loading="searching">
            {{ t('search.searchButton') }}
          </UiButton>
        </form>

        <button
          type="button"
          class="flex w-fit items-center gap-1.5 text-[13px] text-muted hover:text-fg"
          @click="filePicker?.click()"
        >
          <AppIcon name="upload" :size="14" />{{ t('artistArt.upload') }}
        </button>
        <input
          ref="filePicker"
          type="file"
          accept="image/jpeg,image/png,image/webp,image/gif"
          class="hidden"
          @change="onFile"
        />

        <p v-if="errorText" role="alert" class="text-[13px] text-danger">
          {{ errorText }}
        </p>

        <Transition v-if="!libraryOnly" name="reveal">
          <div v-if="searching" :class="gridClass" aria-busy="true">
            <div v-for="n in 8" :key="n" class="flex flex-col gap-1.5">
              <UiSkeleton class="aspect-square w-full !rounded-cover" />
              <UiSkeleton class="h-3 w-4/5" />
              <UiSkeleton class="h-3 w-1/2" />
            </div>
          </div>
          <div v-else-if="covers.length" :class="gridClass">
            <button
              v-for="cover in covers"
              :key="cover.image_url"
              type="button"
              class="group flex min-w-0 flex-col gap-1.5 text-left disabled:opacity-50"
              :disabled="saving"
              :aria-pressed="isPicked(cover)"
              @click="pick(cover.image_url)"
            >
              <CoverArt
                :src="cover.thumb_url"
                :name="cover.name"
                shadow
                class="aspect-square w-full transition-transform duration-(--dur-base) ease-out-soft group-hover:scale-[1.02]"
                :class="
                  isPicked(cover) ? 'ring-2 ring-accent' : 'ring-1 ring-line-2'
                "
              >
                <span
                  v-if="isPicked(cover)"
                  class="absolute top-1.5 right-1.5 flex size-6 items-center justify-center rounded-full bg-accent text-on-accent shadow-[0_1px_4px_rgba(0,0,0,0.45)]"
                >
                  <AppIcon name="check" :size="14" stroke-width="3" />
                </span>
              </CoverArt>
              <span class="flex flex-col text-[13px] leading-snug">
                <span class="truncate" :title="cover.name">{{
                  cover.name
                }}</span>
                <span class="truncate text-muted">{{ cover.artist }}</span>
                <span class="truncate text-xs text-faint">{{
                  coverSourceName(cover.source, t('artistArt.sourceLink'))
                }}</span>
              </span>
            </button>
          </div>
          <p v-else-if="searched" class="text-[13px] text-muted">
            {{ t('changeCover.none') }}
          </p>
        </Transition>
      </div>
    </div>

    <template #footer>
      <UiButton variant="ghost" :disabled="saving" @click="close">
        {{ t('common.cancel') }}
      </UiButton>
      <UiButton
        variant="primary"
        :loading="saving"
        :disabled="!picked"
        @click="apply"
      >
        {{ t('changeCover.title') }}
      </UiButton>
    </template>
  </UiModal>
</template>

<script setup>
// Pick another cover for a song, or for every song of an album (issue
// #856): from the album search, an image address or the admin's device.
import { computed, ref, watch } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import CoverArt from '../ui/CoverArt.vue'
import UiButton from '../ui/UiButton.vue'
import UiModal from '../ui/UiModal.vue'
import UiSkeleton from '../ui/UiSkeleton.vue'
import API from '/src/model/api'
import { useChangeCover } from '/src/model/changeCover'
import { libraryOnly } from '/src/model/musicPolicy'
import { useUi } from '/src/model/ui'
import { isImageUrlQuery } from '/src/lib/artistArt'
import {
  MAX_COVER_BYTES,
  coverQuery,
  coverSourceName,
  failureReasons,
} from '/src/lib/changeCover'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const ui = useUi()
const { target, close, save } = useChangeCover()

const gridClass = 'grid grid-cols-2 gap-x-3 gap-y-4 sm:grid-cols-4'

const query = ref('')
const covers = ref([])
const searching = ref(false)
const searched = ref(false)
const saving = ref(false)
const errorText = ref('')
const filePicker = ref(null)
// The picture chosen: { image } - an address or a data: URL.
const picked = ref(null)
const pickedSize = ref('')
// Answers that arrive after a newer search, or for a closed dialog.
let run = 0

const isLink = computed(() => isImageUrlQuery(query.value))
const description = computed(() => {
  if (!target.value) return ''
  const { name, files, whole } = target.value
  return whole
    ? t('changeCover.albumBody', { name, count: files.length })
    : t('changeCover.songBody', { name })
})

function isPicked(cover) {
  return picked.value?.image === cover.image_url
}

// Shows the picture's real size, so a small one isn't picked by accident.
function pick(image) {
  picked.value = { image }
  pickedSize.value = ''
  errorText.value = ''
  const probe = new Image()
  probe.referrerPolicy = 'no-referrer'
  probe.onload = () => {
    if (picked.value?.image !== image) return
    pickedSize.value = `${probe.naturalWidth} × ${probe.naturalHeight} px`
  }
  probe.onerror = () => {
    if (picked.value?.image !== image) return
    picked.value = null
    errorText.value = t('changeCover.notAnImage')
  }
  probe.src = image
}

function submitQuery() {
  if (isLink.value) pick(query.value.trim())
  else search()
}

async function search() {
  const text = query.value.trim()
  if (!text) return
  const current = ++run
  errorText.value = ''
  searching.value = true
  try {
    const { data } = await API.searchCovers(text)
    if (current === run) covers.value = data
  } catch (err) {
    if (current !== run) return
    covers.value = []
    errorText.value = err?.response?.data?.detail || t('artistArt.searchFailed')
  } finally {
    if (current === run) {
      searching.value = false
      searched.value = !errorText.value
    }
  }
}

function onFile(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  if (file.size > MAX_COVER_BYTES) {
    errorText.value = t('changeCover.tooLarge')
    return
  }
  const current = target.value
  const reader = new FileReader()
  reader.onload = () => {
    if (target.value === current) pick(String(reader.result))
  }
  reader.onerror = () => {
    errorText.value = t('changeCover.notAnImage')
  }
  reader.readAsDataURL(file)
}

async function apply() {
  saving.value = true
  errorText.value = ''
  try {
    const { changed, failed } = await save(picked.value.image)
    if (failed.length) {
      errorText.value = t('changeCover.partial', {
        failed: failed.length,
        total: changed.length + failed.length,
        reasons: failureReasons(failed),
      })
      return
    }
    ui.toast(t('changeCover.done'), { kind: 'success' })
    close()
  } catch (err) {
    errorText.value = err?.response?.data?.detail || t('changeCover.failed')
  } finally {
    saving.value = false
  }
}

function dismiss() {
  if (!saving.value) close()
}

watch(target, (next) => {
  run += 1
  covers.value = []
  searching.value = false
  searched.value = false
  picked.value = null
  pickedSize.value = ''
  errorText.value = ''
  query.value = next ? coverQuery(next) : ''
  if (next && !libraryOnly.value) search()
})
</script>
