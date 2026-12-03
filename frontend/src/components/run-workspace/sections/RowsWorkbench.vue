<script setup>
import { reactive, ref, computed, watch, onMounted } from 'vue';
import { frappeRequest, toast } from 'frappe-ui';

import WorkbenchToolbar from '@/components/run-workspace/workbench/WorkbenchToolbar.vue';
import ActiveFilterChips from '@/components/run-workspace/workbench/ActiveFilterChips.vue';
import RowsTable from '@/components/run-workspace/workbench/RowsTable.vue';
import RowsCardList from '@/components/run-workspace/workbench/RowsCardList.vue';
import SelectionFooter from '@/components/run-workspace/workbench/SelectionFooter.vue';
import InlineRowDrawer from '@/components/run-workspace/workbench/InlineRowDrawer.vue';
import ValidationFixModal from '@/components/run-workspace/workbench/ValidationFixModal.vue';
import BulkPartyModal from '@/components/run-workspace/workbench/BulkPartyModal.vue';
import AllocationModal from '@/components/run-workspace/workbench/AllocationModal.vue';
import UnmappedResolverPanel from '@/components/run-workspace/sections/UnmappedResolverPanel.vue';

import {
  COLUMN_PRESETS, SAVED_VIEW, pickInitialPreset, loadSavedView, storeSavedView, clearSavedView,
  loadRunView, storeRunView,
} from '@/components/run-workspace/workbench/registries/columns';
import { applyFilters } from '@/components/run-workspace/workbench/registries/filters';
import { BULK_ACTIONS } from '@/components/run-workspace/workbench/registries/bulkActions';
import { useIsMobile } from '@/state/useIsMobile';

const props = defineProps({
  doc: { type: Object, required: true },
  rows: { type: Array, default: () => [] },
  runName: { type: String, required: true },
});
const emit = defineEmits(['reload']);

const isMobile = useIsMobile();

// Rows are fixed BEFORE arming now: Validate leaves the run at Parsed (Option A),
// so the workbench must be editable at Parsed. Also editable at Validated (armed)
// — queue_run re-validates as the backstop, so a late edit can't post unchecked.
const editable = computed(() => ['Parsed', 'Validated'].includes(props.doc?.status));

const state = reactive({
  search: '',
  filters: {},
  preset: 'Compact',
  visibleColumns: [],
  sort: null,
  selected: new Set(),
});

const recentPatches = ref(new Set());

// Restored before the preset watch below exists, so the restored preset does
// not reset the restored columns.
const restoredView = loadRunView(props.runName);
if (restoredView) {
  state.search = restoredView.search;
  state.filters = restoredView.filters;
  state.sort = restoredView.sort;
  if (restoredView.preset && restoredView.visibleColumns.length) {
    state.preset = restoredView.preset;
    state.visibleColumns = restoredView.visibleColumns;
  }
}

watch(() => state.preset, (p) => {
  if (p === SAVED_VIEW) {
    state.visibleColumns = savedView.value ? [...savedView.value] : state.visibleColumns;
    return;
  }
  state.visibleColumns = COLUMN_PRESETS[p] ? [...COLUMN_PRESETS[p]] : state.visibleColumns;
  // f017 (Riz, manual test): "Validation-focused" also shows only the rows in
  // error, while any row is in error. The filter is a normal chip, so the user
  // can remove it.
  if (p === 'Validation-focused' && props.rows.some((r) => r.validation_status === 'Error')) {
    state.filters = { ...state.filters, validation_status: ['Error'] };
  }
}, { immediate: false });

const savedView = ref(loadSavedView());
function saveView() {
  storeSavedView(state.visibleColumns);
  savedView.value = [...state.visibleColumns];
  presetPickedByUser.value = true;
  state.preset = SAVED_VIEW;
  toast.success('View saved. Each run opens with these columns.');
}
function clearView() {
  clearSavedView();
  savedView.value = null;
  presetPickedByUser.value = false;
  autoPreset();
  toast.success('Saved view removed. The columns follow the rows again.');
}

// Bumped on every row reload so the unmapped-entity panel re-reads its list —
// a mapping added on Desk in another tab then disappears from the panel without
// a page refresh.
const rowsRevision = ref(0);

watch(() => props.rows, () => {
  rowsRevision.value += 1;
  dropEmptyStatusFilter();
  for (const idx of [...state.selected]) {
    if (!props.rows.some((r) => r.row_idx === idx)) state.selected.delete(idx);
  }
}, { deep: false });

// f017 (Riz, manual test): the preset follows the rows until the user picks
// one. At mount the rows can still be empty, which chose Compact for a run
// with errors and hid the Party and Error columns.
// A saved view wins over the automatic choice. The automatic choice re-runs
// when the rows change kind (Validate turns Pending rows into Error rows
// without changing their number).
const presetPickedByUser = ref(Boolean(restoredView?.preset && restoredView.visibleColumns.length));
function autoPreset() {
  if (presetPickedByUser.value) return;
  if (savedView.value) {
    state.preset = SAVED_VIEW;
    state.visibleColumns = [...savedView.value];
    return;
  }
  state.preset = pickInitialPreset(props.rows);
  state.visibleColumns = [...COLUMN_PRESETS[state.preset]];
}
onMounted(() => { autoPreset(); dropEmptyStatusFilter(); });

watch(
  () => [state.search, state.filters, state.sort, state.preset, state.visibleColumns],
  () => storeRunView(props.runName, {
    search: state.search,
    filters: state.filters,
    sort: state.sort,
    // The columns are kept only when the user chose them. An automatic
    // choice is made again from the rows on the next load.
    preset: presetPickedByUser.value ? state.preset : null,
    visibleColumns: presetPickedByUser.value ? state.visibleColumns : [],
  }),
  { deep: true },
);
watch(() => pickInitialPreset(props.rows), autoPreset);

const filteredRows = computed(() => applyFilters(props.rows, state.filters, state.search));

const sortedRows = computed(() => {
  if (!state.sort?.column || !state.sort?.dir) return filteredRows.value;
  const { column, dir } = state.sort;
  const copy = [...filteredRows.value];
  copy.sort((a, b) => {
    const av = a[column] ?? '';
    const bv = b[column] ?? '';
    if (av < bv) return dir === 'asc' ? -1 : 1;
    if (av > bv) return dir === 'asc' ? 1 : -1;
    return 0;
  });
  return copy;
});

const selectedRows = computed(() => props.rows.filter((r) => state.selected.has(r.row_idx)));

function toggleSelect(idx) {
  if (state.selected.has(idx)) state.selected.delete(idx);
  else state.selected.add(idx);
}
function selectAll(value) {
  if (value) sortedRows.value.forEach((r) => state.selected.add(r.row_idx));
  else state.selected.clear();
}
function clearSelection() { state.selected.clear(); }

function removeFacet(facetId) {
  const next = { ...state.filters };
  delete next[facetId];
  state.filters = next;
}
function clearAllFilters() { state.filters = {}; }

/**
 * f017 (Riz, manual test): after the last error is fixed, an "Error" status
 * filter hid every row and the table read "No rows match". A status value that
 * no row holds any more leaves the filter.
 */
function dropEmptyStatusFilter() {
  const picked = state.filters.validation_status;
  // No rows yet (first load): nothing to compare a restored filter against.
  if (!picked?.length || !props.rows.length) return;
  const held = new Set(props.rows.map((r) => r.validation_status));
  const kept = picked.filter((v) => held.has(v));
  if (kept.length === picked.length) return;
  const next = { ...state.filters };
  if (kept.length) next.validation_status = kept;
  else delete next.validation_status;
  state.filters = next;
}

const isFiltered = computed(() => Boolean(state.search) || Object.values(state.filters).some((v) => (Array.isArray(v) ? v.length : v)));

const drawerRow = ref(null);
const fixRow = ref(null);
const fixOpen = ref(false);
const unmappedRef = ref(null);

function scrollToUnmapped() {
  unmappedRef.value?.scrollIntoView();
}
const bulkOpen = ref(false);
const bulkBusy = ref(null);
const allocateRow = ref(null);
const allocateOpen = ref(false);

function onRowAction({ action, row }) {
  if (action === 'fix') { fixRow.value = row; fixOpen.value = true; }
  else if (action === 'allocate') { allocateRow.value = row; allocateOpen.value = true; }
  else if (action === 'view-json') { drawerRow.value = row; }
  else if (action === 'open-posted' && row.posted_docname) {
    const slug = (row.posted_doctype || '').toLowerCase().replace(/ /g, '-');
    window.open(`/app/${slug}/${row.posted_docname}`, '_blank');
  } else if (action === 'revalidate') {
    revalidateSelected([row.row_idx]);
  }
}

async function revalidateSelected(indices) {
  try {
    await frappeRequest({
      url: 'cashew_integration.api.row_explorer_revalidate',
      method: 'POST',
      params: { run_name: props.runName, row_indices: indices },
    });
    toast.success(`Re-validated ${indices.length} row${indices.length === 1 ? '' : 's'}.`);
    emit('reload');
  } catch (_e) { /* interceptor toasted */ }
}

async function onBulkAction(action) {
  if (action.openModal === 'BulkPartyModal') {
    bulkOpen.value = true;
    return;
  }
  if (action.method) {
    bulkBusy.value = action.id;
    try {
      const params = action.extractParams({ runName: props.runName, selectedRows: selectedRows.value });
      await frappeRequest({
        url: `cashew_integration.api.${action.method}`,
        method: 'POST',
        params,
      });
      toast.success(action.toast({ selectedRows: selectedRows.value }));
      clearSelection();
      emit('reload');
    } catch (_e) { /* interceptor toasted */ }
    finally { bulkBusy.value = null; }
  }
}

async function validateRun() {
  try {
    const m = await frappeRequest({
      url: 'cashew_integration.api.validate_import',
      method: 'POST',
      params: { run_name: props.runName },
    }) || {};
    const failed = m.rows_failed || 0;
    if (failed > 0) {
      toast.warning(`${failed} row${failed === 1 ? '' : 's'} still need fixing.`);
    } else {
      toast.success('All rows valid. Ready to queue.');
    }
    emit('reload');
  } catch (_e) { /* interceptor toasted */ }
}

defineExpose({ markRecentPatch });
function markRecentPatch(idx) {
  recentPatches.value.add(idx);
  setTimeout(() => {
    recentPatches.value.delete(idx);
    recentPatches.value = new Set(recentPatches.value);
  }, 500);
  recentPatches.value = new Set(recentPatches.value);
}
</script>

<template>
  <div class="space-y-3">
    <UnmappedResolverPanel
      v-if="editable"
      ref="unmappedRef"
      :run-name="runName"
      :reload-key="rowsRevision"
      @resolved="emit('reload')"
    />
    <WorkbenchToolbar
      :search="state.search"
      :filters="state.filters"
      :preset="state.preset"
      :visible-columns="state.visibleColumns"
      :rows="rows"
      :editable="editable"
      @update:search="(v) => state.search = v"
      @update:filters="(v) => state.filters = v"
      @update:preset="(v) => { presetPickedByUser = true; state.preset = v; }"
      @update:visible-columns="(v) => { presetPickedByUser = true; state.visibleColumns = v; }"
      @validate="validateRun"
      :has-saved-view="!!savedView"
      @save-view="saveView"
      @clear-view="clearView"
    />
    <ActiveFilterChips
      :filters="state.filters"
      :search="state.search"
      @remove="removeFacet"
      @clear-all="clearAllFilters"
      @clear-search="state.search = ''"
    />

    <RowsCardList
      v-if="isMobile"
      :rows="sortedRows"
      :selected="state.selected"
      :editable="editable"
      :recent-patches="recentPatches"
      @select-toggle="toggleSelect"
      @row-action="onRowAction"
      @row-click="(r) => drawerRow = r"
    />
    <RowsTable
      v-else
      :rows="sortedRows"
      :visible-columns="state.visibleColumns"
      :selected="state.selected"
      :editable="editable"
      :run-name="runName"
      :sort="state.sort"
      :recent-patches="recentPatches"
      @select-toggle="toggleSelect"
      @select-all="selectAll"
      @row-action="onRowAction"
      @row-click="(r) => drawerRow = r"
      @sort="(s) => state.sort = s"
      @row-saved="emit('reload')"
      :filtered="isFiltered"
      @clear-filters="clearAllFilters(); state.search = ''"
    />

    <SelectionFooter
      :count="state.selected.size"
      :actions="BULK_ACTIONS.filter((a) => a.enabledWhen({ selectedRows, editable }))"
      :busy="bulkBusy"
      @action="onBulkAction"
      @clear="clearSelection"
    />

    <InlineRowDrawer
      :row="drawerRow"
      :editable="editable"
      @close="drawerRow = null"
      @fix="(r) => { drawerRow = null; onRowAction({ action: 'fix', row: r }); }"
      @allocate="(r) => { drawerRow = null; onRowAction({ action: 'allocate', row: r }); }"
    />

    <AllocationModal
      :open="allocateOpen"
      :row="allocateRow"
      :run-name="runName"
      @update:open="(v) => allocateOpen = v"
      @saved="emit('reload')"
    />

    <ValidationFixModal
      :row="fixRow"
      :run-name="runName"
      :open="fixOpen"
      :editable="editable"
      @update:open="(v) => fixOpen = v"
      @saved="emit('reload')"
      @go-unmapped="scrollToUnmapped"
    />

    <BulkPartyModal
      :open="bulkOpen"
      :run-name="runName"
      :selected-rows="selectedRows"
      @update:open="(v) => bulkOpen = v"
      @saved="() => { clearSelection(); emit('reload'); }"
    />
  </div>
</template>
