<template>
  <!-- The song's other videos (the live one its official video is saved
       next to, more added by hand). One: a toggle - pressed, it plays
       instead of the first one. Several: a menu of every video. -->
  <div v-if="others.length === 1" class="flex shrink-0 gap-1">
    <button
      type="button"
      :class="pillClass(modelValue === keyOf(others[0]))"
      :aria-pressed="modelValue === keyOf(others[0]) ? 'true' : 'false'"
      :title="nameOf(others[0])"
      @click="
        $emit(
          'update:modelValue',
          modelValue === keyOf(others[0]) ? '' : keyOf(others[0])
        )
      "
    >
      <AppIcon :name="iconOf(others[0].kind)" :size="18" />
      <span class="max-sm:sr-only">{{ t(labelOf(others[0].kind)) }}</span>
    </button>
  </div>
  <UiMenu
    v-else-if="others.length > 1"
    :items="items"
    :label="t('player.videos')"
    align="start"
  >
    <template #trigger>
      <button
        type="button"
        :class="pillClass(Boolean(modelValue))"
        :aria-label="`${t('player.videos')}: ${playing.name}`"
        :title="playing.name"
      >
        <AppIcon :name="playing.icon" :size="18" />
        <span class="max-w-44 truncate max-sm:sr-only">{{ playing.name }}</span>
        <AppIcon name="chevron-down" :size="14" stroke-width="2" />
      </button>
    </template>
  </UiMenu>
</template>

<script setup>
import { computed } from 'vue'
import AppIcon from '/src/components/ui/AppIcon.vue'
import UiMenu from '/src/components/ui/UiMenu.vue'
import { useI18n } from '/src/i18n'

const props = defineProps({
  /** `{video, kind, label, url}` of each other video (GET
   *  /api/music-video `others`). */
  others: { type: Array, default: () => [] },
  /** What the song's first video is (`video`, `live`, `lyric`). */
  kind: { type: String, default: '' },
  /** The other video playing instead of the first one (its library
   *  path), '' for none. */
  modelValue: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])

const { t } = useI18n()

const LABELS = {
  live: 'player.liveVideo',
  lyric: 'player.lyricVideo',
  video: 'player.officialVideo',
}
const ICONS = { live: 'mic', lyric: 'lyrics', video: 'film' }

function labelOf(kind) {
  return LABELS[kind] || LABELS.video
}

function iconOf(kind) {
  return ICONS[kind] || ICONS.video
}

function keyOf(other) {
  return other.video || other.kind
}

// "Live video · Kanonenfest 2026": the kind, then what tells two of a
// kind apart (the concert), when the server knows it.
function nameOf(other) {
  const name = t(labelOf(other.kind))
  return other.label ? `${name} · ${other.label}` : name
}

function pillClass(on) {
  return [
    'press transition-press flex h-10 items-center gap-2 rounded-full px-3.5 text-[13px] font-semibold transition-colors duration-(--dur-fast) ease-out-soft',
    on
      ? 'bg-white/20 text-white'
      : 'bg-white/8 text-white/75 hover:bg-white/15 hover:text-white',
  ]
}

const items = computed(() => [
  {
    label: t(labelOf(props.kind)),
    icon: iconOf(props.kind),
    checked: !props.modelValue,
    action: () => emit('update:modelValue', ''),
  },
  ...props.others.map((other) => ({
    label: nameOf(other),
    icon: iconOf(other.kind),
    checked: props.modelValue === keyOf(other),
    action: () => emit('update:modelValue', keyOf(other)),
  })),
])

// What plays now: the other video picked, else the song's first one.
const playing = computed(() => {
  const other = props.others.find((o) => keyOf(o) === props.modelValue)
  if (other) return { name: nameOf(other), icon: iconOf(other.kind) }
  return { name: t(labelOf(props.kind)), icon: iconOf(props.kind) }
})
</script>
