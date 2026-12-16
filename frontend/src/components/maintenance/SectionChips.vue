<template>
  <nav
    class="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 sm:-mx-6 sm:px-6 xl:hidden"
    :aria-label="t('maintenance.sectionsNav')"
  >
    <RouterLink
      v-for="section in chips"
      :key="section.id"
      :to="{ name: 'Maintenance', hash: '#' + section.id }"
      :data-chip="section.id"
      :aria-current="route.hash === '#' + section.id ? 'location' : undefined"
      class="flex h-8 shrink-0 items-center gap-1.5 rounded-full border border-line-2 bg-surface px-3 text-[13px] font-medium text-muted hover:bg-surface-2 hover:text-fg"
    >
      {{ t(section.labelKey) }}
      <span
        v-if="busy.has(section.id)"
        data-dot
        class="h-1.5 w-1.5 shrink-0 rounded-full bg-accent"
        role="img"
        :aria-label="t('maintenance.sectionBusy')"
        :title="t('maintenance.sectionBusy')"
      ></span>
    </RouterLink>
  </nav>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import { useI18n } from '/src/i18n'
import { useMaintenance } from '/src/model/maintenance'
import { SECTIONS, busySectionIds } from '/src/model/maintenanceSections'

// The phone's way to the sections: the sidebar's sub-entries as a row of
// chips (BottomNav has no room for them).
const { t } = useI18n()
// Only the section in the address is current, as in the sidebar (the
// router would call every chip the current page: it ignores the hash).
const route = useRoute()
const { view } = useMaintenance()
const chips = SECTIONS.filter((section) => section.subEntry)
const busy = computed(() => busySectionIds(view.value))
</script>
