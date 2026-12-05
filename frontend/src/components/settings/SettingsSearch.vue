<template>
  <div ref="box" class="relative w-full sm:w-[340px]" @focusout="onFocusOut">
    <span
      class="flex h-11 items-center gap-2.5 rounded-control border border-line-3 bg-bg px-3 transition-colors focus-within:border-accent"
    >
      <AppIcon name="search" :size="17" class="text-faint" />
      <input
        ref="input"
        v-model="query"
        type="search"
        role="combobox"
        autocomplete="off"
        :spellcheck="false"
        :placeholder="t('settings.searchPlaceholder')"
        :aria-label="t('settings.searchLabel')"
        aria-autocomplete="list"
        :aria-expanded="open ? 'true' : 'false'"
        :aria-controls="listId"
        :aria-activedescendant="
          open && results.length ? `${listId}-${active}` : undefined
        "
        class="h-full min-w-0 flex-1 bg-transparent text-sm text-fg outline-none placeholder:text-faint [&::-webkit-search-cancel-button]:hidden"
        @focus="onFocus"
        @input="open = true"
        @keydown="onKey"
      />
      <button
        v-if="query"
        type="button"
        class="text-muted hover:text-fg"
        :aria-label="t('settings.searchClear')"
        @click="clear"
      >
        <AppIcon name="x" :size="15" />
      </button>
    </span>

    <div
      v-if="open && query.trim()"
      class="absolute top-full right-0 left-0 z-40 mt-2 max-h-[min(60vh,480px)] overflow-y-auto rounded-panel border border-line-3 bg-surface p-1.5 shadow-float sm:left-auto sm:w-[420px]"
    >
      <p v-if="!ready" class="px-3 py-2.5 text-[13px] text-muted" role="status">
        {{ t('settings.searchLoading') }}
      </p>
      <p
        v-else-if="!results.length"
        class="px-3 py-2.5 text-[13px] text-muted"
        role="status"
      >
        {{ t('settings.searchNothing', { query: query.trim() }) }}
      </p>
      <ul v-else :id="listId" role="listbox" class="flex flex-col">
        <li
          v-for="(item, n) in results"
          :id="`${listId}-${n}`"
          :key="`${item.section}|${item.kind}|${item.text}|${item.where}`"
          role="option"
          :aria-selected="n === active ? 'true' : 'false'"
          class="flex cursor-pointer flex-col gap-0.5 rounded-control px-3 py-2"
          :class="n === active ? 'bg-surface-2' : 'hover:bg-surface-2/60'"
          @mousedown.prevent
          @mousemove="active = n"
          @click="pick(item)"
        >
          <span class="flex items-center gap-2 text-sm font-semibold text-fg">
            <AppIcon
              :name="KIND_ICON[item.kind]"
              :size="14"
              class="shrink-0 text-faint"
            />
            <span class="min-w-0 truncate">{{ item.text }}</span>
          </span>
          <span v-if="item.hint" class="line-clamp-1 text-[12px] text-muted">
            {{ item.hint }}
          </span>
          <span v-if="item.kind !== 'section'" class="text-[11px] text-faint">
            {{ item.where }}
          </span>
        </li>
      </ul>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, useId } from 'vue'
import { useI18n } from '/src/i18n'
import AppIcon from '/src/components/ui/AppIcon.vue'
import { parseSettingsSources, searchSettings } from '/src/lib/settingsSearch'

const props = defineProps({
  // The sections this user can open: { id, label }.
  sections: { type: Array, required: true },
})
const emit = defineEmits(['go'])
const { t } = useI18n()

const KIND_ICON = {
  section: 'sliders',
  group: 'folder',
  row: 'check',
  button: 'arrow-up-right',
}

// The Settings page's own sources, read only when the box is first used
// (they are not part of the page otherwise).
const SOURCES = import.meta.glob(
  ['/src/views/SettingsView.vue', '/src/components/settings/**/*.vue'],
  { query: '?raw', import: 'default' }
)

const listId = `settings-search-${useId()}`
const box = ref(null)
const input = ref(null)
const query = ref('')
const open = ref(false)
const active = ref(0)
const entries = ref([])
const ready = ref(false)
let loading = null

function load() {
  if (!loading) {
    loading = Promise.all(
      Object.entries(SOURCES).map(async ([path, read]) => [
        path
          .split('/')
          .pop()
          .replace(/\.vue$/, ''),
        await read(),
      ])
    ).then((pairs) => {
      entries.value = parseSettingsSources(Object.fromEntries(pairs))
      ready.value = true
    })
  }
  return loading
}

const results = computed(() =>
  ready.value
    ? searchSettings(entries.value, query.value, t, props.sections)
    : []
)

function onFocus() {
  load()
  open.value = true
}

function onFocusOut(event) {
  if (!box.value?.contains(event.relatedTarget)) open.value = false
}

function clear() {
  query.value = ''
  active.value = 0
  input.value?.focus()
}

function pick(item) {
  open.value = false
  input.value?.blur()
  emit('go', item)
}

function onKey(event) {
  const count = results.value.length
  if (event.key === 'ArrowDown' && count) {
    event.preventDefault()
    open.value = true
    active.value = (active.value + 1) % count
  } else if (event.key === 'ArrowUp' && count) {
    event.preventDefault()
    active.value = (active.value - 1 + count) % count
  } else if (event.key === 'Enter' && open.value && count) {
    event.preventDefault()
    pick(results.value[Math.min(active.value, count - 1)])
  } else if (event.key === 'Enter' && !ready.value && query.value.trim()) {
    // Typed and pressed Enter before the list was read: go to the best
    // match once it is.
    event.preventDefault()
    load().then(() => {
      if (results.value.length) pick(results.value[0])
    })
  } else if (event.key === 'Escape') {
    // Kept from the app's own Escape handling (it would close a dialog).
    event.stopPropagation()
    if (query.value) query.value = ''
    else input.value?.blur()
    open.value = false
  } else {
    active.value = 0
  }
}

defineExpose({ focus: () => input.value?.focus() })
</script>
