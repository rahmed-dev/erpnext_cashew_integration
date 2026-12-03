// f010 c006-b — column registry (D11).
// Each column def → renderer string; RowsTable maps renderer to cell template.

export const COLUMN_DEFS = [
  // track: the column width in the frappe-ui list grid (f017 c006).
  { id: 'select',          header: '',         field: '_select',          renderer: 'select-checkbox', track: '2rem' },
  { id: 'row_idx',         header: '#',        field: 'row_idx',          renderer: 'text',            align: 'right', tabular: true, sortable: true, track: '3rem' },
  { id: 'validation',      header: 'Status',   field: 'validation_status', renderer: 'validation-pill', sortable: true, track: '6rem' },
  { id: 'txn_date',        header: 'Date',     field: 'txn_date',         renderer: 'date-short',      sortable: true, track: '6.5rem' },
  { id: 'title',           header: 'Title',    field: 'title',            renderer: 'truncated', track: 'minmax(10rem,1.5fr)' },
  { id: 'raw_account',     header: 'Account',  field: 'raw_account',      renderer: 'text', track: '8rem' },
  { id: 'amount',          header: 'Amount',   field: 'base_amount',      renderer: 'amount-signed',  align: 'right', tabular: true, sortable: true, currencyField: 'company_currency', track: '8.5rem' },
  { id: 'txn_type',        header: 'Type',     field: 'txn_type',         renderer: 'type-pill',      sortable: true, track: '8rem' },
  { id: 'category',        header: 'Category', field: 'category',         renderer: 'category-with-sub', subField: 'sub_category', sortable: true, track: '9rem' },
  { id: 'note',            header: 'Note',     field: 'note',             renderer: 'truncated', track: 'minmax(8rem,1fr)' },
  { id: 'resolved_party',  header: 'Party',    field: 'resolved_party',   renderer: 'party-edit', track: '13rem' },
  { id: 'resolved_account',header: 'GL Account', field: 'resolved_account', renderer: 'text', track: '10rem' },
  { id: 'error_message',   header: 'Error',    field: 'validation_error_message', renderer: 'error-text', track: 'minmax(10rem,1.5fr)' },
  { id: 'posted',          header: 'Posted',   field: 'posted_docname',   renderer: 'posted-link', track: '9rem' },
  { id: 'revert',          header: 'Revert',   field: 'revert_status',    renderer: 'revert-pill', errorField: 'revert_error', track: '8rem' },
  { id: 'kebab',           header: '',         field: '_kebab',           renderer: 'row-kebab', track: 'max-content' },
];

export const COLUMN_PRESETS = {
  'Validation-focused': [
    'select', 'row_idx', 'validation', 'txn_date', 'title', 'raw_account',
    'amount', 'txn_type', 'category', 'resolved_party', 'error_message', 'kebab',
  ],
  'Posting-focused': [
    'select', 'row_idx', 'validation', 'txn_date', 'title', 'amount', 'txn_type',
    'category', 'resolved_party', 'resolved_account', 'posted', 'revert', 'kebab',
  ],
  'Compact': [
    'select', 'row_idx', 'validation', 'txn_date', 'title', 'amount', 'txn_type', 'category', 'kebab',
  ],
  'All': COLUMN_DEFS.map((c) => c.id),
};

export function pickInitialPreset(rows = []) {
  if (rows.some((r) => r.validation_status === 'Error')) return 'Validation-focused';
  if (rows.some((r) => r.posted_docname)) return 'Posting-focused';
  return 'Compact';
}

/**
 * f017 (Riz, manual test: "no option to save the view"). The user's own column
 * set, kept in this browser per user. It is a layout choice, not data, so it
 * needs no doctype.
 */
export const SAVED_VIEW = 'My view';
const viewKey = () => `cashew.workbench.view.v1:${window.boot?.session_user || 'Guest'}`;

export function loadSavedView() {
  try {
    const saved = JSON.parse(localStorage.getItem(viewKey()) || 'null');
    const ids = new Set(COLUMN_DEFS.map((c) => c.id));
    const columns = (saved?.columns || []).filter((id) => ids.has(id));
    return columns.length ? columns : null;
  } catch (_e) {
    return null;
  }
}

export function storeSavedView(columns) {
  localStorage.setItem(viewKey(), JSON.stringify({ columns }));
}

export function clearSavedView() {
  localStorage.removeItem(viewKey());
}

// f017 (Riz, manual test: "when I refresh everything goes away"): the search,
// the filters, the sort and the columns of each run stay in this browser, so a
// page reload opens the run as the user left it. One key per user and run.
const runViewKey = (runName) =>
  `cashew.workbench.run.v1:${window.boot?.session_user || 'Guest'}:${runName}`;

export function loadRunView(runName) {
  try {
    const saved = JSON.parse(localStorage.getItem(runViewKey(runName)) || 'null');
    if (!saved || typeof saved !== 'object') return null;
    const ids = new Set(COLUMN_DEFS.map((c) => c.id));
    return {
      search: typeof saved.search === 'string' ? saved.search : '',
      filters: saved.filters && typeof saved.filters === 'object' ? saved.filters : {},
      sort: saved.sort?.column && ids.has(saved.sort.column) ? saved.sort : null,
      preset: typeof saved.preset === 'string' ? saved.preset : null,
      visibleColumns: (saved.visibleColumns || []).filter((id) => ids.has(id)),
    };
  } catch {
    return null;
  }
}

export function storeRunView(runName, view) {
  try {
    localStorage.setItem(runViewKey(runName), JSON.stringify(view));
  } catch {
    /* storage full or blocked: the view is not kept, nothing else breaks */
  }
}

export function colDef(id) {
  return COLUMN_DEFS.find((c) => c.id === id);
}
