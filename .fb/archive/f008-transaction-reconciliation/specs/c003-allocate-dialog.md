# c003 allocate-dialog

Covers: 1, 3, 7, 10, 12
Change: extend
After: c002

## Outcome

SPA Run Detail shows an **Allocate** button on each eligible row, a chip with the allocation
state, and the allocation lines in the row drawer. The button opens a dialog that lists the
row's open documents, takes an amount per document, shows the total and the advance, and saves
through c002. Builds after f017 (SPA redesign), which changes the same workbench files.

## Files

- frontend/src/components/run-workspace/workbench/AllocationModal.vue: the dialog (new)
- frontend/src/components/run-workspace/workbench/RowsTable.vue: Allocate button and chip per row (extend)
- frontend/src/components/run-workspace/workbench/RowCard.vue: same on the mobile card (extend)
- frontend/src/components/run-workspace/workbench/InlineRowDrawer.vue: allocation lines list (extend)
- frontend/src/components/run-workspace/sections/RowsWorkbench.vue: `allocate` row action opens the dialog, reload on save (extend)
- frontend/src/composables/useRun.js: load allocation lines of the run's rows (extend)
- frontend/src/components/run-workspace/workbench/BulkPartyModal.vue, InlinePartyEdit.vue: toast when `allocations_cleared` is non-empty (extend)
- Layout: CLAUDE.md "SPA API discipline" and "SPA Design Philosophy" (`.fb/system-arch/design-philosophy.md`).

## Functions

- `useRun.js`: a third resource, `cashew_integration.api.run_allocation_summary` (GET), loaded with the rows.
  Exposes `allocationSummary` (row name -> `eligible`, `count`, `allocated`, `advance`, `currency`). The client
  computes no money and no eligibility: RowsTable and RowCard show the button when `eligible` is true.
- The drawer's allocation lines come from `row_open_documents` (`allocations`), loaded when the drawer opens.
- `AllocationModal.vue` props `row`, `runName`; on open calls `cashew_integration.api.row_open_documents`;
  holds one amount per document (prefilled from current lines); computes total and advance
  (`row_amount - total`, both in the party currency from `row_open_documents`) live; Save calls `cashew_integration.api.set_row_allocations` with the non-zero lines;
  Clear all sets every amount to 0. Emits `saved`.

## Data

none (reads `Cashew Row Allocation` through `frappe.client.get_list`; writes through c002).

## Hooks

none

## Permissions

The SPA role gate is unchanged (`www/cashew.py`). The server checks each call (c002).

## Errors

- A save refusal (item 7) shows the server text in the dialog, inside a frappe-ui Alert (theme red); the
  dialog stays open with the entered amounts.
- Client-side hint, not a gate: an amount above a document's outstanding, or a total above the row amount,
  marks the input and disables Save, with the limit in the help text.
- `eligible` False: the dialog shows the `reason` text and no table.
- `editable` False (item 12): inputs read only, no Save, a note with the run status.
- Party change (item 10): a toast "Allocations cleared on row N" for each row in `allocations_cleared`.

## Platform premises

- frappe-ui Dialog renders with no z-index; the global rule in `src/index.css` sets overlays to z-50
  (design philosophy #2).

## Screens

- allocate-dialog (wireframe `wireframes/allocate-dialog.html`):
  - Run Detail page head = FrappeUI.PageHeader (unchanged, built by RowsWorkbench's page).
  - rows list = FrappeUI.ListView (RowsTable); per row: allocation chip = FrappeUI.Badge
    ("2 docs · advance 50", "None" gray when eligible and empty, no chip when not eligible);
    Allocate = FrappeUI.Button variant subtle, visible at the row next to Fix (design rule 7).
  - dialog = FrappeUI.Dialog (AllocationModal); title "Allocate row #N · Party (Type) · amount currency".
  - info line = FrappeUI.Alert theme blue: document type, party, company, party currency.
  - documents table = FrappeUI.ListView: Document, Date, Outstanding, Allocate; amount input per line =
    FrappeUI.TextInput (type number, `rounded`).
  - no documents = FrappeUI.ListEmptyState: "{party} has no open {reference_type} in {company}."
  - footer: totals = FrappeUI.Badge gray "Allocated X · Advance Y"; Clear all = FrappeUI.Button subtle;
    Save = FrappeUI.Button solid.
- Row drawer (InlineRowDrawer): an "Allocations" block, one line per allocation (document as a link to
  `/app/{doctype}/{name}`, amount, currency) and the advance from `allocationSummary`. No wireframe: a list in an existing drawer.

## Impact

### Touch points

| Consumer | Where | Breaks if |
|---|---|---|
| Run Detail workbench | RowsWorkbench, RowsTable, RowCard | row actions or columns shift for non-eligible rows |
| useRun consumers | run-workspace sections | the extra resource delays or fails the rows load |
| party edits | BulkPartyModal, InlinePartyEdit | toast code throws on a response with no `allocations_cleared` |

### Frappe blast radius

- Server: none.
- Client: the files above only; `bench build --app cashew_integration`.
- Metadata: none.
- Data: none.
- Tests: no SPA test suite in the app; the manual test covers it.

### Migration

none

### Reversibility

reversible

### Not changing

Imports list, dashboard, settings, the Desk row explorer, ValidationFixModal.

## Tests

No SPA unit test suite exists in the app. Items 1, 3, 7, 10 and 12 are checked in the manual test on
`http://rahmed.100.64.86.37.nip.io:8001/cashew`; the server side of each is tested in c001 and c002.

## Tasks

- [x] useRun.js: `run_allocation_summary` resource and `allocationSummary`
- [x] AllocationModal.vue
- [x] RowsTable.vue and RowCard.vue: chip and Allocate button
- [x] RowsWorkbench.vue: `allocate` action, reload on `saved`
- [x] InlineRowDrawer.vue: allocations block
- [x] BulkPartyModal.vue and InlinePartyEdit.vue: cleared toast
- [x] bench build --app cashew_integration; open a run in the SPA and allocate one row
