# c006 frappe-ui-controls-and-lists

Covers: 14, 15
Change: modify
After: c002, c003, c004, c005

## Outcome
Every control on every screen is a frappe-ui component, and the three tables use the
frappe-ui list. A search of `frontend/src` for `<button`, `<select` and `<input` finds one
tag only: the hidden file input of `CsvDropzone.vue` (see Files). The content and the
behaviour of each screen stay.

## Files
Controls (modify):
- Native `<button>` to frappe-ui `Button` (or `Badge` for a removable chip):
  `shared/PageHeader.vue`, `shared/KebabMenu.vue`, `run-workspace/RunHeader.vue`,
  `workbench/ActiveFilterChips.vue`, `workbench/RowKebabMenu.vue`,
  `workbench/InlineRowDrawer.vue`, `workbench/WorkbenchToolbar.vue`,
  `upload/OptionalConfigDisclosure.vue`, `completed/DangerZone.vue`,
  `settings/AccentColorPicker.vue`, `imports-list/FilterBar.vue`,
  `imports-list/Pagination.vue`, `finance-dashboard/DashboardEmptyState.vue`,
  `preview/PreviewTable.vue`.
- `finance-dashboard/ImportCard.vue`: the card opens a run, so it becomes a `RouterLink`, not
  a button.
- `imports-list/StatusFilter.vue`: the hand-made multi-select menu to `MultiSelect`.
- `imports-list/PeriodFilter.vue`: the hand-made menu to `Dropdown` with a `Button` trigger;
  the custom range to `DateRangePicker` in a `Dialog`.
- `finance-dashboard/GranularitySelector.vue`: already a frappe-ui `Dropdown` and `Button`;
  no change.
- `workbench/InlineRowDrawer.vue`: the Fields and JSON toggle to `TabButtons`.
- `workbench/InlinePartyEdit.vue`, `workbench/BulkPartyModal.vue`: native `<select>` to
  `Select`.
- `workbench/RowsTable.vue`, `workbench/RowCard.vue`: native checkbox to `Checkbox`.
- `upload/CsvDropzone.vue`: the remove button to `Button`. The hidden file `<input>` stays
  native: frappe-ui `FileUploader` hides its input with `display:none`, which iOS Safari
  does not open from a script (the f011 c005 finding in the file), and it has no drop
  target. A failed upload shows one toast (the c002 interceptor), not two.
- Date `TextInput type="date"` to `DatePicker`: `sections/UploadSection.vue`,
  `finance-dashboard/PeriodSelector.vue`, `imports-list/PeriodFilter.vue`.
- `shared/StatusPill.vue`, `shared/DeltaChip.vue`: frappe-ui `Badge` with a theme per state.
- `shared/SkeletonBlock.vue`: frappe-ui `Skeleton`.
- `imports-list/FilterBar.vue` mobile filter sheet: frappe-ui `BottomSheet`.
- Field labels in `settings/*`, `UploadSection`, `OptionalConfigDisclosure`, `BulkPartyModal`
  and `ValidationFixModal`: frappe-ui `FormLabel`; text fields stay `TextInput`.
- `components/HelloWorld.vue`: the Vite starter file, not used: delete.

Lists (modify):
- `imports-list/RunsTable.vue`: frappe-ui `List`, `ListHeader`, `ListRows`, `ListRow`,
  `ListCell`. A row click opens the run, as today. `RunRow.vue` merges into it (delete).
- `workbench/RowsTable.vue`: frappe-ui list with the column registry
  (`registries/columns.js`) as the header and cells. Row select and select all use the list
  selection; the inline party edit, the row kebab, the drawer and the row click stay in their
  cells. A row is static with a stretched transparent `Button` that opens the drawer, and
  each control gets `relative` (frappe-ui list docs, "Clickable rows with buttons"). This
  also fixes the old table, whose `@click.stop` on every cell blocked the row click. The
  column widths are a `track` per column in `registries/columns.js`.
- `preview/PreviewTable.vue`: frappe-ui list, read only.
- The phone card lists (`RunsCardList`, `RowsCardList`) stay cards, with frappe-ui controls
  inside.

## Functions
- `statusTheme(status)` in `StatusPill.vue`: maps a run or row status to a `Badge` theme
  (`green`, `orange`, `red`, `blue`, `gray`). One map, used by every pill.
- `RowsTable` selection: the list `v-model:selections` (a Set of `row_idx`) emits the same
  `select-toggle` and `select-all` events the workbench uses today, so `SelectionFooter`
  and `BulkPartyModal` need no change.

## Data
None.

## Hooks
None.

## Permissions
No change.

## Errors
- `FileUploader` failure: the c002 toast; the dropzone shows the file name and a Retry.
- No other new error path.

## Platform premises
- frappe-ui 1.2.0 exports `Badge`, `Checkbox`, `DatePicker`, `FileUploader`, `Select`,
  `TabButtons`, `BottomSheet`, `Progress`, `Skeleton`, `FormLabel`:
  `node_modules/frappe-ui/src/index.ts`, `src/components/`.
- The list family is in `frappe-ui/list` (`List`, `ListHeader`, `ListHeaderCell`, `ListRows`,
  `ListRow`, `ListCell`): `node_modules/frappe-ui/src/molecules/list/index.ts`,
  `list.api.md`.

## Screens
No wireframe. Each control keeps its place on the page; only the component changes.

## Impact

### Touch points
| Consumer | Where | Breaks if |
|---|---|---|
| Workbench bulk actions | `SelectionFooter.vue`, `BulkPartyModal.vue` | the selection events change shape |
| Fix dialog (c004) | `RowsTable` row click | the click no longer opens the dialog |
| Imports filters | `ImportsList.vue` filter state, `localStorage` | a filter control emits another value |
| CSV upload | `UploadSection.vue` | the uploaded file URL does not reach the run |

### Frappe blast radius
- **Server:** none.
- **Client:** the SPA only.
- **Metadata:** none.
- **Data:** none.
- **Tests:** no SPA tests exist.

### Migration
None.

### Reversibility
reversible.

### Not changing
- `LinkField` (c003), `ValidationFixModal` (c004), the column registry content, the filter
  shapes, the API calls.

## Tests
- `grep -rnE "<(button|select|input)\b" frontend/src --include=*.vue` prints only the `CsvDropzone.vue` file input (item 14).
- Manual: each page on desktop and at phone width. Filters, pagination, upload, date fields,
  status pills, the bulk party flow, select all, the inline party edit, the drawer and the
  row click on the workbench list all work (items 14, 15).

## Tasks
- [x] Buttons, chips and segment controls to frappe-ui
- [x] Select, Checkbox, DatePicker, FileUploader
- [x] Badge pills, Skeleton, BottomSheet, FormLabel; delete HelloWorld.vue
- [x] RunsTable, RowsTable, PreviewTable on the frappe-ui list
- [ ] grep check; `bench build --app cashew_integration`; run the manual checks
