<template>
  <!-- Only there while another device of the account is around. -->
  <Transition name="swap">
    <div v-if="devices.length" ref="rootEl" class="relative inline-flex">
      <UiIconButton
        icon="devices"
        :label="t('handoff.devices')"
        :active="open"
        class="text-accent"
        aria-haspopup="dialog"
        :aria-expanded="open"
        @click="toggle"
      />
      <Transition name="menu">
        <div
          v-if="open"
          role="dialog"
          :aria-label="t('handoff.devices')"
          class="absolute top-full right-0 z-[70] mt-2 w-[min(22rem,calc(100vw-2rem))] origin-top-right overflow-y-auto overscroll-contain rounded-[12px] border border-line-3 bg-surface py-1.5 shadow-float"
          style="max-height: min(28rem, calc(100vh - 6rem))"
          @keydown.esc.stop="close(true)"
        >
          <p class="eyebrow px-3.5 pt-2 pb-1">{{ t('handoff.devices') }}</p>
          <ul>
            <li
              v-for="session in devices"
              :key="session.id"
              class="border-t border-line px-3.5 py-2.5 first:border-t-0"
            >
              <div class="flex items-center gap-2">
                <AppIcon
                  :name="session.paused ? 'pause' : 'play'"
                  :size="15"
                  class="shrink-0"
                  :class="session.paused ? 'text-muted' : 'text-accent'"
                />
                <div class="min-w-0 flex-1">
                  <p class="truncate text-sm font-medium text-fg">
                    {{ session.client }}
                  </p>
                  <p class="truncate text-xs text-muted">
                    {{ sessionLabel(session) || t('handoff.nothingPlaying') }}
                    <span class="sr-only">
                      ({{
                        session.paused
                          ? t('handoff.paused')
                          : t('handoff.playing')
                      }})
                    </span>
                  </p>
                </div>
                <div class="flex shrink-0 items-center">
                  <UiIconButton
                    icon="skip-back"
                    size="sm"
                    :label="t('handoff.previous')"
                    @click="handoff.command(session, 'previous')"
                  />
                  <UiIconButton
                    :icon="session.paused ? 'play' : 'pause'"
                    size="sm"
                    :label="
                      session.paused ? t('handoff.play') : t('handoff.pause')
                    "
                    @click="
                      handoff.command(
                        session,
                        session.paused ? 'play' : 'pause'
                      )
                    "
                  />
                  <UiIconButton
                    icon="skip-forward"
                    size="sm"
                    :label="t('handoff.next')"
                    @click="handoff.command(session, 'next')"
                  />
                </div>
              </div>
              <div
                v-if="handoff.canContinueFrom(session) || canListen"
                class="mt-1.5 flex flex-wrap gap-x-1 gap-y-0.5"
              >
                <button
                  v-if="handoff.canContinueFrom(session)"
                  type="button"
                  class="press transition-press rounded-control px-2 py-1 text-xs font-medium text-accent hover:bg-accent/10"
                  :aria-label="
                    t('handoff.continueHere') + ' · ' + session.client
                  "
                  @click="continueHere(session)"
                >
                  {{ t('handoff.continueHere') }}
                </button>
                <button
                  v-if="canListen"
                  type="button"
                  class="press transition-press rounded-control px-2 py-1 text-xs font-medium text-accent hover:bg-accent/10"
                  :aria-label="
                    t('handoff.listenThere') + ' · ' + session.client
                  "
                  @click="listenThere(session)"
                >
                  {{ t('handoff.listenThere') }}
                </button>
              </div>
            </li>
          </ul>
        </div>
      </Transition>
    </div>
  </Transition>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import AppIcon from '../ui/AppIcon.vue'
import UiIconButton from '../ui/UiIconButton.vue'
import { sessionLabel } from '/src/lib/handoff'
import { useHandoff } from '/src/model/handoff'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const handoff = useHandoff()

const open = ref(false)
const rootEl = ref(null)

const devices = computed(() => handoff.sessions.value)
// "Listen there" needs a library song loaded in this tab.
const canListen = computed(() => handoff.canListenElsewhere())

function onOutside(event) {
  if (!rootEl.value?.contains(event.target)) close()
}

function close(refocus = false) {
  open.value = false
  if (refocus) rootEl.value?.querySelector('button')?.focus()
}

function toggle() {
  open.value = !open.value
  if (open.value) handoff.refresh()
}

function continueHere(session) {
  if (handoff.continueFrom(session)) close()
}

async function listenThere(session) {
  if (await handoff.listenThere(session)) close()
}

watch(open, (isOpen) => {
  if (isOpen) document.addEventListener('pointerdown', onOutside, true)
  else document.removeEventListener('pointerdown', onOutside, true)
})
// The last other device went away while the panel was open.
watch(
  () => devices.value.length,
  (n) => {
    if (!n) open.value = false
  }
)
onBeforeUnmount(() =>
  document.removeEventListener('pointerdown', onOutside, true)
)
</script>
