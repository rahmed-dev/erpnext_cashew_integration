<script setup>
import { computed, watch, onBeforeUnmount } from 'vue';
import { useRoute, useRouter } from 'vue-router';

import RunHeader from '@/components/run-workspace/RunHeader.vue';
import StateStepper from '@/components/run-workspace/StateStepper.vue';
import UploadSection from '@/components/run-workspace/sections/UploadSection.vue';
import RowsWorkbench from '@/components/run-workspace/sections/RowsWorkbench.vue';
import CompletedSummary from '@/components/run-workspace/sections/CompletedSummary.vue';
import SkeletonBlock from '@/components/shared/SkeletonBlock.vue';
import EmptyState from '@/components/shared/EmptyState.vue';

import { useRun } from '@/composables/useRun';
import { useRunRealtime } from '@/composables/useRunRealtime';

const route = useRoute();
const router = useRouter();

const runName = computed(() => route.params.run_name || null);
const { doc, rows, loading, error, reload, patchDoc, patchRow } = useRun(runName);

watch(runName, () => { reload(); }, { immediate: true });

useRunRealtime(runName, { patchDoc, patchRow });

const status = computed(() => doc.value?.status || (runName.value ? null : 'Draft'));

// f017: a safety net under the realtime events. While the worker owns the run,
// re-read it every 5 s, so a lost socket event cannot leave "Working..." on
// screen after the import or the revert ends (Riz, 2026-12-03 manual test).
const BUSY = ['Queued', 'Processing', 'Reverting'];
const BUSY_POLL_MS = 5000;
let busyTimer = null;
function stopBusyPoll() {
  if (busyTimer) clearInterval(busyTimer);
  busyTimer = null;
}
watch(status, (s, before) => {
  if (BUSY.includes(s)) {
    if (!busyTimer) busyTimer = setInterval(() => reload({ silent: true }), BUSY_POLL_MS);
  } else {
    stopBusyPoll();
    // The run left a busy status: load the final rows and counters once.
    if (BUSY.includes(before)) reload({ silent: true });
  }
}, { immediate: true });
onBeforeUnmount(stopBusyPoll);

const sectionComponent = computed(() => {
  if (!runName.value || status.value === 'Draft') return UploadSection;
  // Parsed now hosts the editable workbench too: Validate is a pure check that
  // leaves the run at Parsed, so rows are reviewed + fixed here BEFORE the
  // explicit "Ready to Import" arm advances to Validated. (Option A decouple.)
  if (['Parsed', 'Validated', 'Queued', 'Processing'].includes(status.value)) return RowsWorkbench;
  if (['Completed', 'Failed', 'Cancelled', 'Reverting', 'Reverted', 'Revert-Failed'].includes(status.value)) return CompletedSummary;
  return UploadSection;
});

function onParsed(newName) {
  router.replace(`/runs/${newName}`);
}
</script>

<template>
  <div class="flex flex-col">
    <RunHeader :doc="doc" :run-name="runName" :loading="loading" @reload="reload" />
    <StateStepper :status="status" />

    <div class="px-4 py-4 max-w-7xl mx-auto w-full">
      <SkeletonBlock v-if="loading && !doc && runName" class="h-96" />
      <EmptyState
        v-else-if="error && runName"
        illustration="no-data"
        title="Couldn't load this run."
        body="It may have been deleted or you don't have permission to view it."
        :primary="{ label: 'Back to Imports', action: '/runs' }"
      />
      <component
        v-else
        :is="sectionComponent"
        :doc="doc || {}"
        :rows="rows"
        :run-name="runName"
        @reload="reload"
        @parsed="onParsed"
      />
    </div>
  </div>
</template>
