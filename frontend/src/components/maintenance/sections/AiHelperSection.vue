<template>
  <AiHelper :busy="busy" :stale="stale" @applied="applied" />
</template>

<script setup>
// The Doctor's AI helper, in its own Maintenance section. It needs the
// Doctor's state (a job running, sections out of date after a repair):
// it comes with the page's view (GET /api/maintenance, read every 3 s), so
// it follows a job that ends or a re-check without a poller of its own.
// An applied suggestion tells the Doctor section, and reads the view again.
import { computed } from 'vue'

import AiHelper from '/src/components/maintenance/doctor/AiHelper.vue'
import { doctorChanged } from '/src/model/doctorEvents'
import { useMaintenance } from '/src/model/maintenance'

const { view, load } = useMaintenance()
const doctor = computed(() => view.value?.sections?.['ai-helper'] || {})
const busy = computed(() => Boolean(doctor.value.doctor_busy))
const stale = computed(() => doctor.value.stale || [])

function applied() {
  doctorChanged()
  load()
}
</script>
