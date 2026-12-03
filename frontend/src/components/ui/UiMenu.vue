<template>
  <span ref="triggerEl" class="inline-flex" @click.stop="toggle">
    <slot name="trigger" :open="open">
      <UiIconButton :icon="icon" :label="label" :size="size" />
    </slot>
  </span>
  <!-- Capped to the room it has (place()): a long menu scrolls inside,
       without scrolling the page behind it. -->
  <Teleport to="body">
    <Transition name="menu">
      <div
        v-if="open"
        ref="menuEl"
        role="menu"
        class="fixed z-[70] min-w-52 max-w-72 scroll-py-1.5 overflow-x-hidden overflow-y-auto overscroll-contain rounded-[12px] border border-line-3 bg-surface py-1.5 shadow-float"
        :style="position"
        @keydown="onKeydown"
      >
        <template v-for="(item, i) in visibleItems" :key="i">
          <div v-if="item.divider" class="my-1.5 h-px bg-line" />
          <p v-else-if="item.heading" class="eyebrow px-3.5 pt-2 pb-1">
            {{ item.heading }}
          </p>
          <button
            v-else
            type="button"
            role="menuitem"
            :disabled="item.disabled"
            class="flex h-10 w-full items-center gap-3 px-3.5 text-left text-sm transition-colors focus:outline-none disabled:opacity-40"
            :class="
              item.danger
                ? 'text-danger hover:bg-danger/10 focus:bg-danger/10'
                : 'text-fg-2 hover:bg-surface-2 focus:bg-surface-2'
            "
            @click="run(item)"
          >
            <AppIcon v-if="item.icon" :name="item.icon" :size="17" />
            <span class="min-w-0 flex-1 truncate">{{ item.label }}</span>
            <AppIcon
              v-if="item.checked"
              name="check"
              :size="16"
              class="text-accent"
            />
          </button>
        </template>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import UiIconButton from './UiIconButton.vue'
import { popoverOrigin } from '/src/lib/motion'
import {
  placeMenuX,
  placeMenuY,
  scrollClosesMenu,
} from '/src/lib/menuPlacement'

const props = defineProps({
  items: { type: Array, required: true },
  label: { type: String, default: 'More' },
  icon: { type: String, default: 'more' },
  size: { type: String, default: 'md' },
  align: { type: String, default: 'end' },
})

const open = ref(false)
const triggerEl = ref(null)
const menuEl = ref(null)
const anchor = ref({ x: 0, y: 0, width: 0, height: 0, point: false })
const position = ref({})

const visibleItems = computed(() => props.items.filter((item) => !item.hidden))

async function place() {
  const menu = menuEl.value
  if (!menu) return
  const { innerWidth: vw, innerHeight: vh } = window
  const a = anchor.value
  // Its height first: capping it can bring a scrollbar, which takes
  // width, so the width is measured once the cap is on.
  const { top, maxHeight, height } = placeMenuY(menu.offsetHeight, a, vh)
  position.value = {
    left: '-9999px',
    top: `${top}px`,
    maxHeight: `${maxHeight}px`,
  }
  await nextTick()
  if (menuEl.value !== menu) return
  const w = menu.offsetWidth
  const left = placeMenuX(w, a, vw, props.align)
  // It grows out of its trigger (or the pointer), not from its middle.
  const origin = popoverOrigin(
    { left, top, width: w, height },
    { left: a.x, top: a.y, width: a.width, height: a.height }
  )
  position.value = {
    left: `${left}px`,
    top: `${top}px`,
    maxHeight: `${maxHeight}px`,
    transformOrigin: origin,
  }
}

async function show(nextAnchor) {
  anchor.value = nextAnchor
  position.value = { left: '-9999px', top: '0px' }
  open.value = true
  await nextTick()
  await place()
  if (!open.value) return
  focusItem(menuEl.value?.querySelector('button:not(:disabled)'))
  document.addEventListener('pointerdown', onOutside, true)
  window.addEventListener('resize', hide)
  window.addEventListener('scroll', onScroll, true)
}

function hide() {
  open.value = false
  document.removeEventListener('pointerdown', onOutside, true)
  window.removeEventListener('resize', hide)
  window.removeEventListener('scroll', onScroll, true)
}

function toggle() {
  if (open.value) {
    hide()
    return
  }
  const rect = triggerEl.value.getBoundingClientRect()
  show({
    x: rect.left,
    y: rect.top,
    width: rect.width,
    height: rect.height,
    point: false,
  })
}

/** Open at the pointer, for right-click context menus. */
function openAt(event) {
  event.preventDefault()
  show({ x: event.clientX, y: event.clientY, width: 0, height: 0, point: true })
}

function onOutside(event) {
  if (menuEl.value?.contains(event.target)) return
  if (triggerEl.value?.contains(event.target)) return
  hide()
}

// The page scrolling moves the trigger away: close. The menu scrolling
// through its own items doesn't.
function onScroll(event) {
  if (scrollClosesMenu(menuEl.value, event)) hide()
}

function run(item) {
  hide()
  item.action?.()
}

// Scrolls a long menu just enough to show the item (not to its middle,
// as focus() alone would).
function focusItem(button) {
  if (!button) return
  button.focus({ preventScroll: true })
  button.scrollIntoView?.({ block: 'nearest' })
}

function onKeydown(event) {
  const buttons = [...menuEl.value.querySelectorAll('button:not(:disabled)')]
  const index = buttons.indexOf(document.activeElement)
  if (event.key === 'Escape') {
    hide()
    triggerEl.value?.querySelector('button')?.focus()
  } else if (event.key === 'ArrowDown') {
    event.preventDefault()
    focusItem(buttons[(index + 1) % buttons.length])
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    focusItem(buttons[(index - 1 + buttons.length) % buttons.length])
  } else if (event.key === 'Home' || event.key === 'End') {
    event.preventDefault()
    focusItem(event.key === 'Home' ? buttons[0] : buttons.at(-1))
  } else if (event.key === 'Tab') {
    hide()
  }
}

onBeforeUnmount(hide)

defineExpose({ openAt, hide })
</script>
