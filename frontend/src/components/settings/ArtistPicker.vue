<template>
  <!-- "Only for these artists": the artists chosen as chips, then a field
       that suggests the Monitor's artists. A name the Monitor doesn't
       have is typed and added as it stands (lib/artistPicker.js). -->
  <div ref="box" class="relative w-full" @focusout="onFocusOut">
    <div
      class="flex min-h-11 w-full cursor-text flex-wrap items-center gap-1.5 rounded-control border border-line-3 bg-bg px-2 py-1.5 transition-colors focus-within:border-accent"
      @mousedown="onBoxMouseDown"
    >
      <ul v-if="chosen.length" role="list" class="contents">
        <li
          v-for="(name, n) in chosen"
          :key="name"
          class="inline-flex h-8 max-w-full items-center gap-0.5 rounded-full bg-surface-2 pr-1 pl-3 text-[13px] font-medium text-fg-2"
        >
          <span class="min-w-0 truncate">{{ name }}</span>
          <button
            type="button"
            class="press transition-press grid size-6 shrink-0 place-items-center rounded-full text-muted hover:bg-raised hover:text-fg"
            :aria-label="t('settings.musicVideoArtistsRemove', { name })"
            @click="remove(n)"
          >
            <AppIcon name="x" :size="12" />
          </button>
        </li>
      </ul>
      <input
        ref="input"
        :value="text"
        type="text"
        role="combobox"
        autocomplete="off"
        :spellcheck="false"
        :placeholder="t('settings.musicVideoArtistsAdd')"
        :aria-label="label || undefined"
        aria-autocomplete="list"
        :aria-expanded="showList ? 'true' : 'false'"
        :aria-controls="listId"
        :aria-activedescendant="
          showList && active >= 0 ? `${listId}-${active}` : undefined
        "
        class="h-8 min-w-36 flex-1 bg-transparent px-1 text-sm text-fg outline-none placeholder:text-faint"
        @focus="open = true"
        @input="onInput"
        @keydown="onKey"
        @paste="onPaste"
      />
    </div>

    <!-- Opened by typing, so it doesn't animate (like the settings
         search's list). -->
    <div
      v-if="showList"
      class="absolute top-full right-0 left-0 z-40 mt-2 max-h-[min(50vh,360px)] overflow-y-auto overscroll-contain rounded-panel border border-line-3 bg-surface p-1.5 shadow-float sm:right-auto sm:w-[360px]"
    >
      <p
        v-if="hasWatched"
        :id="`${listId}-from`"
        class="eyebrow px-3 pt-1.5 pb-1"
      >
        {{ t('settings.musicVideoArtistsWatched') }}
      </p>
      <ul
        :id="listId"
        role="listbox"
        :aria-label="label || undefined"
        class="flex flex-col"
      >
        <li
          v-for="(option, n) in options"
          :id="`${listId}-${n}`"
          :key="`${option.kind}|${option.name}`"
          role="option"
          :aria-selected="n === active ? 'true' : 'false'"
          class="flex h-9 cursor-pointer items-center gap-2 rounded-control px-3 text-sm"
          :class="[
            n === active
              ? 'bg-surface-2 text-fg'
              : 'text-fg-2 hover:bg-surface-2/60',
            option.kind === 'typed' && hasWatched ? 'mt-1' : '',
          ]"
          @mousedown.prevent
          @mousemove="active = n"
          @click="pick(option)"
        >
          <AppIcon
            v-if="option.kind === 'typed'"
            name="plus"
            :size="14"
            class="shrink-0 text-faint"
          />
          <span class="min-w-0 truncate">{{
            option.kind === 'typed'
              ? t('settings.musicVideoArtistsTyped', { name: option.name })
              : option.name
          }}</span>
        </li>
      </ul>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, useId } from 'vue'
import AppIcon from '/src/components/ui/AppIcon.vue'
import { useI18n } from '/src/i18n'
import Monitor from '/src/model/monitor'
import {
  activeAfterTyping,
  keyAction,
  pickerOptions,
  splitTyped,
  typedNames,
  watchedArtists,
  withArtists,
  withoutArtist,
} from '/src/lib/artistPicker'

const props = defineProps({
  // The artists chosen (the setting's list).
  modelValue: { type: Array, default: () => [] },
  // Names the field for screen readers: the setting's own label.
  label: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])
const { t } = useI18n()

const listId = `artist-picker-${useId()}`
const box = ref(null)
const input = ref(null)
const text = ref('')
const open = ref(false)
const active = ref(-1)
const watched = ref([])

const chosen = computed(() =>
  Array.isArray(props.modelValue) ? props.modelValue : []
)
const options = computed(() =>
  pickerOptions({
    watched: watched.value,
    chosen: chosen.value,
    text: text.value,
  })
)
const showList = computed(() => open.value && options.value.length > 0)
const hasWatched = computed(() =>
  options.value.some((option) => option.kind === 'watched')
)

// The Monitor's artists, read once. Without them (nobody is watched, or
// the list couldn't be read) the field still takes typed names.
onMounted(async () => {
  try {
    const { data } = await Monitor.listMonitoredPlaylists()
    watched.value = watchedArtists(data)
  } catch {
    watched.value = []
  }
})

function add(names) {
  if (names.length) {
    emit('update:modelValue', withArtists(chosen.value, names))
  }
  text.value = ''
  active.value = -1
}

function remove(index) {
  emit('update:modelValue', withoutArtist(chosen.value, index))
  input.value?.focus()
}

function pick(option) {
  add([option.name])
  input.value?.focus()
}

function onInput(event) {
  // A semicolon that came as text, not as a key press, ends a name too.
  const { names, rest } = splitTyped(event.target.value)
  if (names.length) {
    emit('update:modelValue', withArtists(chosen.value, names))
  }
  text.value = rest
  // The field keeps what was typed even when the text didn't change
  // (a lone semicolon in an empty field).
  event.target.value = rest
  open.value = true
  active.value = activeAfterTyping(text.value, options.value)
}

function onKey(event) {
  if (event.isComposing) return
  const arrow = event.key === 'ArrowDown' || event.key === 'ArrowUp'
  // An arrow key brings a closed list back; any other key only reads
  // the list while it shows.
  const listed = arrow || showList.value
  const action = keyAction({
    key: event.key,
    text: text.value,
    active: listed ? active.value : -1,
    options: listed ? options.value : [],
    chosen: chosen.value,
    open: showList.value,
  })
  if (!action) return
  event.preventDefault()
  if (action.move !== undefined) {
    open.value = true
    active.value = action.move
    nextTick(() => {
      document
        .getElementById(`${listId}-${active.value}`)
        ?.scrollIntoView({ block: 'nearest' })
    })
  } else if (action.add) {
    add(action.add)
  } else if (action.removeLast) {
    emit(
      'update:modelValue',
      withoutArtist(chosen.value, chosen.value.length - 1)
    )
  } else if (action.close) {
    // Kept from the app's own Escape handling (it would close a dialog).
    event.stopPropagation()
    open.value = false
    active.value = -1
  }
}

// Several names pasted at once ("AC/DC; Kite", or one a line) each
// become a chip; a single name is pasted into the field like any text.
function onPaste(event) {
  const pasted = event.clipboardData?.getData('text') ?? ''
  if (!/[;\n]/.test(pasted)) return
  event.preventDefault()
  add(typedNames(text.value + pasted))
}

// A click on the field's free room goes to its text.
function onBoxMouseDown(event) {
  if (event.target.closest('button, input')) return
  event.preventDefault()
  input.value?.focus()
}

// Leaving the field keeps a name that was typed but not added yet:
// "Save changes" right after typing must not lose it.
function onFocusOut(event) {
  if (box.value?.contains(event.relatedTarget)) return
  if (text.value.trim()) add(typedNames(text.value))
  open.value = false
  active.value = -1
}
</script>
