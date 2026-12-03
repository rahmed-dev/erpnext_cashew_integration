// f010 c006 — reactive Cashew Import Run + its rows.
// f015 c002 — rows are a standalone DocType linked by `import_run`, so they load
// with their own frappe.client.get_list call (all rows, no page limit: the
// workbench filters, counts and bulk selects work on the full list).
// f008 c003 — a third resource reads the allocation summary of the run's rows.
// Each row gets it as `_allocation` (eligible, count, allocated, advance,
// currency). The client computes no money and no eligibility. A failed summary
// leaves `_allocation` null and does not fail the rows load.
import { ref } from 'vue';
import { createResource } from 'frappe-ui';

export function useRun(runName) {
  const doc = ref(null);
  const rows = ref([]);
  const allocationSummary = ref({});
  const loading = ref(true);
  const error = ref(null);

  const docResource = createResource({
    url: 'frappe.client.get',
    cache: false,
    makeParams: () => ({
      doctype: 'Cashew Import Run',
      name: runName.value,
    }),
    auto: false,
    onSuccess: (data) => {
      doc.value = data;
    },
    // reload() sets `error`; a handler here keeps frappe-ui's fallback toast off.
    onError: () => {},
  });

  const rowsResource = createResource({
    url: 'frappe.client.get_list',
    cache: false,
    makeParams: () => ({
      doctype: 'Cashew Import Row',
      filters: { import_run: runName.value },
      fields: ['*'],
      order_by: 'row_idx asc',
      limit_page_length: 0,
    }),
    auto: false,
    onSuccess: (data) => {
      rows.value = data || [];
    },
    onError: () => {},
  });

  const summaryResource = createResource({
    url: 'cashew_integration.api.run_allocation_summary',
    method: 'GET',
    cache: false,
    makeParams: () => ({ run_name: runName.value }),
    auto: false,
    onSuccess: (data) => {
      allocationSummary.value = data || {};
    },
    onError: () => {},
  });

  function applySummary() {
    rows.value = rows.value.map((r) => ({ ...r, _allocation: allocationSummary.value[r.name] || null }));
  }

  /** `silent` skips the loading flag: the busy-run poll must not flash the header. */
  async function reload({ silent = false } = {}) {
    if (!runName.value) {
      doc.value = null;
      rows.value = [];
      allocationSummary.value = {};
      loading.value = false;
      return;
    }
    if (!silent) loading.value = true;
    error.value = null;
    const results = await Promise.allSettled([
      docResource.reload(), rowsResource.reload(), summaryResource.reload(),
    ]);
    const failed = results.slice(0, 2).find((r) => r.status === 'rejected');
    if (failed) {
      error.value = failed.reason;
      if (results[1].status === 'rejected') rows.value = [];
    }
    if (results[2].status === 'rejected') allocationSummary.value = {};
    applySummary();
    loading.value = false;
  }

  function patchDoc(patch) {
    if (!doc.value || !patch) return;
    doc.value = { ...doc.value, ...patch };
  }

  function patchRow(rowIdx, patch) {
    if (!patch) return;
    const i = rows.value.findIndex((r) => r.row_idx === rowIdx);
    if (i === -1) return;
    rows.value.splice(i, 1, { ...rows.value[i], ...patch });
  }

  function replaceAllRows(newRows) {
    rows.value = newRows || [];
  }

  return { doc, rows, allocationSummary, loading, error, reload, patchDoc, patchRow, replaceAllRows };
}
