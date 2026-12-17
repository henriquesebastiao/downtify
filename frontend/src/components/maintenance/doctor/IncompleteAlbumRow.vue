<template>
  <div
    class="flex items-center gap-3 px-5 py-3 text-[13px] transition-colors duration-(--dur-fast) ease-out-soft"
    :class="{ 'bg-accent/6': picked }"
  >
    <!-- Picked for "Download N missing songs". -->
    <input
      type="checkbox"
      class="size-4 shrink-0 accent-[var(--color-accent)]"
      :checked="picked"
      :disabled="busy || Boolean(album.queued) || nothingToDownload"
      :aria-label="
        t('doctor.albums.selectAlbum', {
          title: `${album.artist} — ${album.title}`,
        })
      "
      @change="$emit('select', $event.target.checked)"
    />
    <DoctorCover :file="album.cover_file" :name="album.title" />
    <div class="flex min-w-0 flex-1 flex-col">
      <p
        class="line-clamp-2 font-semibold text-fg [overflow-wrap:anywhere] sm:line-clamp-1"
        :title="album.title"
      >
        {{ album.artist }} — {{ album.title }}
      </p>
      <p class="truncate text-muted" :title="edition">
        <span class="tabular font-semibold text-fg-3">
          {{
            t('doctor.albums.owned', { owned: album.owned, total: album.total })
          }}
        </span>
        <!-- There at their place, in another length: not missing. -->
        <template v-if="album.other_version">
          ·
          {{
            t('completeAlbum.otherVersionCount', {
              count: album.other_version,
            })
          }}
        </template>
        <template v-if="edition"> · {{ edition }}</template>
      </p>
      <p
        v-if="album.queued"
        class="flex items-center gap-1 text-accent"
        role="status"
      >
        <AppIcon name="check" :size="13" stroke-width="2.5" />
        {{ t('doctor.albums.queued', { count: album.queued }) }}
      </p>
    </div>
    <!-- On a phone the row keeps its width for the title. -->
    <span
      v-if="!album.queued && !nothingToDownload"
      class="hidden shrink-0 sm:inline-flex"
    >
      <UiBadge tone="warn">
        {{ t('doctor.albums.missing', { count: album.missing }) }}
      </UiBadge>
    </span>
    <div class="flex shrink-0 items-center gap-1">
      <UiButton
        variant="ghost"
        size="sm"
        icon="list"
        :disabled="busy"
        @click="$emit('review')"
      >
        <span class="hidden sm:inline">{{ t('doctor.albums.review') }}</span>
        <span class="sr-only sm:hidden">{{ t('doctor.albums.review') }}</span>
      </UiButton>
      <UiIconButton
        icon="eye-off"
        :label="t('doctor.albums.ignore')"
        :disabled="busy"
        @click="$emit('ignore')"
      />
    </div>
  </div>
</template>

<script setup>
// One incomplete album in the Doctor's list (lib/incompleteAlbums.js):
// how much of it the library has, the edition it was checked against,
// and what can be done with it. An album that only has songs in another
// version has nothing to download: it can be reviewed, not picked.
import { computed } from 'vue'

import { useI18n } from '/src/i18n'
import { editionLabel, onlyOtherVersions } from '/src/lib/incompleteAlbums'
import AppIcon from '/src/components/ui/AppIcon.vue'
import UiBadge from '/src/components/ui/UiBadge.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiIconButton from '/src/components/ui/UiIconButton.vue'
import DoctorCover from '/src/components/maintenance/doctor/DoctorCover.vue'

const props = defineProps({
  // One of the check's `albums` (doctor_routes._albums_found).
  album: { type: Object, required: true },
  selected: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
})
defineEmits(['select', 'review', 'ignore'])

const { t } = useI18n()
const edition = computed(() => editionLabel(props.album))
const nothingToDownload = computed(() => onlyOtherVersions(props.album))
const picked = computed(
  () => props.selected && !props.album.queued && !nothingToDownload.value
)
</script>
