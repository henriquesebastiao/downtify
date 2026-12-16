<template>
  <UiModal
    :open="files.length > 0"
    :title="t('actions.addToPlaylist')"
    width="sm:max-w-sm"
    @close="close"
  >
    <ul class="space-y-1">
      <li v-for="playlist in destinations" :key="playlist.name">
        <UiButton
          class="w-full justify-start"
          variant="ghost"
          icon="playlist"
          :disabled="saving"
          @click="add(playlist)"
        >
          <span class="truncate">{{ playlist.title }}</span>
        </UiButton>
      </li>
    </ul>
    <template #footer>
      <UiButton variant="ghost" icon="plus" :disabled="saving" @click="create">
        {{ t('playlists.new') }}
      </UiButton>
    </template>
  </UiModal>
</template>

<script setup>
import { computed, ref } from 'vue'
import UiButton from '../ui/UiButton.vue'
import UiModal from '../ui/UiModal.vue'
import { usePlaylistActions } from '/src/model/playlistActions'
import { useI18n } from '/src/i18n'
import { playlistDestinations } from '/src/lib/library'

const { t } = useI18n()
const actions = usePlaylistActions()
const files = actions.destinationFiles
const saving = ref(false)
const destinations = computed(() =>
  playlistDestinations(actions.manuals(), files.value)
)

function close() {
  files.value = []
}

async function add(playlist) {
  const selection = files.value
  saving.value = true
  try {
    if (
      (await actions.addFiles(playlist, selection)) &&
      files.value === selection
    )
      close()
  } finally {
    saving.value = false
  }
}

function create() {
  actions.openCreate(files.value)
  close()
}
</script>
