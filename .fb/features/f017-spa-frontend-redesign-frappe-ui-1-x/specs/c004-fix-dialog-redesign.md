# c004 fix-dialog-redesign

Covers: 8, 9, 10, 11, 12
Change: refactor
After: c001, c002, c003

Build after f015 (Import Row as Standalone DocType) is built: f015 c002 changes how Run
Detail loads the rows this dialog reads. The row object keeps its fields, so this spec
does not depend on the load path.

## Outcome
The row fix dialog says which Cashew transaction the row is (title, note, date, category,
amount, account), what is wrong and what to do in plain words, and shows only the control
that fixes the row's code. For a mapping error it says how many rows wait on the same
mapping and takes the user to the Unmapped panel. The workbench table gets a Title column.

## Files
- frontend/src/components/run-workspace/workbench/ValidationFixModal.vue: the new layout (refactor)
- frontend/src/components/run-workspace/sections/RowsWorkbench.vue: pass `editable`, handle `go-unmapped` (refactor)
- frontend/src/components/run-workspace/sections/UnmappedResolverPanel.vue: a root `ref` target for the scroll (refactor)
- frontend/src/components/run-workspace/workbench/registries/columns.js: the Title column and its place in the presets (refactor)

## Functions
- `ValidationFixModal` props: `row`, `runName`, `open` (as today), plus `editable:
  Boolean`. Emits: `update:open`, `saved` (as today),
  plus `go-unmapped`.
- `guide` resource: `createResource({ url:
  'cashew_integration.api.get_validation_error_guide', method: 'GET', cache:
  'cashew-error-guide', auto: true })`. One call per page load; c001 owns the data.
- `entry` computed: `guide.data.codes[row.validation_error_code]` or `guide.data.fallback`.
  While the guide loads, the dialog shows the row facts and the raw
  `validation_error_message`. If the guide call fails, the dialog shows
  `validation_error_message` only. The client keeps no copy of the fallback text (DS-2).
- `control` computed: `entry.control`. Shows:
  - `account`: the GL Account `LinkField` (doctype Account, `filters: { is_group: 0 }`).
  - `external`: the External Account `LinkField`, same filter.
  - `party`: a TabButtons pair Customer / Supplier, preset from `txn_type` (Income and
    Loan Receivable: Customer; Expense and Loan Payable: Supplier), then the party
    `LinkField` for the chosen doctype. The native `<select>` goes.
  - `mapping`: the `waiting` count text and the "Go to Unmapped panel" button (only when
    `editable`). No picker and no Save. Why: `row_explorer_set_account` clears the code,
    and the queue check never reads `resolved_erp_account` or `resolved_external_account`,
    so a row-only pick turned the row Valid with no ERP account and failed mid-post
    (`api.py:769-845`, `importer/validation.py`). A missing category route is not fixed by
    a row account either.
  - `none`: no control and no Save button; only Close.
- `waiting` computed (mapping only): the `row_count` of the matching entry of
  `cashew_integration.api.unmapped_entities(run_name)` (the same call and count as the
  Unmapped panel, `importer/unmapped.py` `collect_unmapped`), minus 1. Match: category and
  sub-category for MAPPING_NOT_FOUND, the Cashew account name for the two account codes.
  No match: the line is hidden. One call when the dialog opens on a mapping row.
- `save()`: as today. Calls `row_explorer_set_party` when the party control has a value,
  then `row_explorer_set_account` with the account and external values (null leaves a
  field unchanged). No new endpoint, no mapping write. Button label "Save and check".
- `goUnmapped()`: `emit('update:open', false)`, then `emit('go-unmapped')`.
- `RowsWorkbench`: passes `:editable="editable"`; on `go-unmapped`,
  `unmappedRef.value?.$el.scrollIntoView({ behavior: 'smooth', block: 'start' })`.
- `columns.js`: new def `{ id: 'title', header: 'Title', field: 'title', renderer:
  'truncated' }` after `txn_date`; added after `txn_date` in each preset that has
  `txn_date`.

## Data
Reads the row fields `title`, `note`, `txn_date`, `category`, `sub_category`, `txn_type`,
`raw_account`, `base_amount`, `company_currency`, `raw_amount`, `source_currency`,
`validation_error_code`, `validation_error_message`, `resolved_*`. Writes through the two
existing row endpoints only.

## Hooks
None.

## Permissions
- Reads: the guide method (c001, read on Cashew Import Run) and `unmapped_entities` (its
  own check, unchanged).
- Writes: `row_explorer_set_party` and `row_explorer_set_account` keep their permission
  checks and run status guard. No change.

## Errors
- A failed save keeps the dialog open; the c002 toast gives the reason.
- A save that leaves the row in error: the dialog closes, the workbench reloads, and the row
  still shows "Needs fix" with its new message (as today).
- An empty `title` or `note` hides that line; it does not show a dash.

## Platform premises
- frappe-ui 1.2.0 Dialog: `title` prop, default slot, `actions` slot:
  `node_modules/frappe-ui/src/components/Dialog/Dialog.api.md:10-107`.
- `createResource` `cache` key shares one result across mounts:
  `node_modules/frappe-ui/src/resources/resources.js` (kept in 1.x, `src/index.ts:11-15`).
- `title` and `note` are fields of Cashew Import Row:
  `cashew_integration/cashew_integration/doctype/cashew_import_row/cashew_import_row.json`.

## Screens
`wireframes/fix-dialog.html`:
- Run Detail head: FrappeUI.PageHeader (as today).
- Workbench table: FrappeUI.ListView, Title column (`columns.js`).
- Fix dialog: FrappeUI.Dialog, `title` "Fix row {row_idx}".
  - Transaction card: FrappeUI.Card. Card title = row `title`; then `Note: {note}`; then
    one line `date · category > sub · type · account · amount`.
  - "What is wrong": FrappeUI.Alert theme red, text `entry.what`.
  - "What to do": FrappeUI.Alert theme blue, text `entry.todo`, plus `waiting` for mapping.
  - Control: FrappeUI.Combobox (the `LinkField`), FrappeUI.TabButtons for party type.
  - Picker error line: FrappeUI.ListEmptyState (c003's state inside `LinkField`).
  - Code line: small grey text `Code: {validation_error_code}`.
  - Footer: Cancel (ghost), "Go to Unmapped panel" (outline, mapping only), "Save and
    check" (solid; hidden for `none` and `mapping`).

## Impact

### Touch points
| Consumer | Where | Breaks if |
|---|---|---|
| Fix action | `RowsWorkbench.onRowAction('fix')` | the new props are not passed |
| Row kebab "Fix" | `RowKebabMenu.vue` | same path, no change |
| Column chooser | `WorkbenchToolbar.vue` reads `COLUMN_DEFS` and presets | a stored column list in `localStorage` lacks `title` (it then stays hidden until picked) |
| Unmapped panel | `UnmappedResolverPanel.vue` | the scroll target is missing |

### Frappe blast radius
- **Server:** none (c001 owns the method).
- **Client:** the SPA Run Detail only.
- **Metadata:** none.
- **Data:** none.
- **Tests:** no SPA tests exist.

### Migration
None.

### Reversibility
reversible.

### Not changing
- `row_explorer_set_party`, `row_explorer_set_account` and their payloads.
- `BulkPartyModal`, `InlineRowDrawer`, `cashew-row-explorer`.
- The mapping logic of `UnmappedResolverPanel`.

## Tests
Manual on the dev site (`~/benches/v16`, site `rahmed.dev`), on a run with failed rows:
- Open Fix on a row with a Cashew note: title, note, date, category, amount and account
  show at the top (item 8).
- Open Fix on rows with `MAPPING_NOT_FOUND`, `LOAN_PARTY_MISSING`, `GROUP_ACCOUNT` and
  `TRANSFER_PAIR_INCOMPLETE`: each shows its own plain text, the code in small print only
  (item 9), and only its control: none for the transfer row (item 10).
- On a mapping row: no picker and no Save; the count matches the Unmapped panel's count; "Go to Unmapped
  panel" closes the dialog and scrolls to the panel (item 11).
- Set a party on a loan row: the row turns valid after save.
- The workbench table shows a Title column after Date (item 12).

## Tasks
- [x] `columns.js` Title column and presets
- [x] guide resource, `entry`, `control`, `waiting` in `ValidationFixModal`
- [x] the new template by the Screens list; party TabButtons
- [x] `RowsWorkbench` props and the `go-unmapped` scroll; panel ref
- [ ] `bench build --app cashew_integration`; run the manual checks
