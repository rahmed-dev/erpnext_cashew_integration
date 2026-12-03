# Feature review

## Round 1 · 2026-12-03 · fail

Reviewed: c001 c002 c003 c004 c005 c006 c007

Scope: plan.md (revision 2026-12-03, items 1 to 17) and the seven specs against the working
tree. The tree also holds f008 work (allocations in `api.py`, `importer/allocation.py`,
`Cashew Row Allocation`): no f017 spec names it, so this round does not review it.

### R1 · blocker · outcome · open
Component: c006
Trigger: Riz runs the item 14 check (a search of `frontend/src` for native `<button>`, `<select>`, `<input>`) or opens the Unmapped panel on a run with an unmapped category.
Harm: item 14 fails: the "Requires a party" control of each unmapped category is a native `<input type="checkbox">`, not a frappe-ui `Checkbox`. The spec grep does not show it, because the file holds a literal NUL byte (line 58, the `categoryKey` separator), so grep treats the file as binary and skips it.
Checked: `grep -rnaE "<(button|select|input)\b" frontend/src --include=*.vue` (text mode) prints `UnmappedResolverPanel.vue:292` and `CsvDropzone.vue:128`; the spec grep without `-a` prints only `CsvDropzone.vue:128`. `grep -qI .` marks only `UnmappedResolverPanel.vue` as binary.
Location: frontend/src/components/run-workspace/sections/UnmappedResolverPanel.vue:292
Fix: replace the `<label><input type="checkbox" v-model=...>` with `<Checkbox v-model="categoryDrafts[categoryKey(c)].requires_party" label="Requires a party (customer / supplier) on each row" />`, and write the separator at line 58 as the escape `\u0000` (or `'::'`), so the file is text and the item 14 grep reads it.

### R2 · blocker · outcome · open
Component: c007
Trigger: `dashboard_summary` fails (server error, no network, a timeout) when Riz opens the Finance Dashboard, or when he changes Company, Period or granularity after a first load succeeded.
Harm: item 16 and the c007 Errors section fail: no chart has an error state or a Retry. On a first load the page shows only the header and a toast, with no way to retry but a page reload. On a later failed refetch the frappe-ui resource keeps the previous data (`resources.js` `handleError`: `out.data = out.previousData`), so every chart keeps drawing the old period while the selectors show the new one: the figures read as the chosen period, and they are not.
Checked: code read. No chart passes `:loading` or `:error` (`grep -rn ":error\|#error\|Retry" components/finance-dashboard pages/FinanceDashboard.vue` finds nothing); the page branches are `summary.loading && !summary.data` / `isEmpty` / `summary.data` only. `summary.reload()` in `refetch()` is not awaited, so the rejection is also unhandled in the console.
Location: frontend/src/pages/FinanceDashboard.vue:165-176
Fix: render the sections when `summary.data || summary.error`; pass `:loading="summary.loading"` and `:error="summary.error"` to each chart and on to its frappe-ui chart or `ChartContainer`; give each an `#error` slot with a `Button` "Retry" that emits `retry`, which the page maps to `refetch`; while `summary.error` is set, draw no chart from the stale data.

### R3 · advisory · spec · plan
Location: specs/c001-error-guide-and-run-counter.md, the code table; c004 `control` list
Problem: no guide code uses the `external` control, so the c004 External Account picker is dead code. A GROUP_ACCOUNT raised on the external account of a transfer gets the `account` control, which writes `resolved_account`, not `resolved_external_account`, so the dialog cannot fix that row.
Fix: fb-plan either drops `external` from `CONTROLS` and the dialog, or splits the code (for example GROUP_ACCOUNT with a field hint from `validation.py`) so the external case gets the `external` control.

### R4 · advisory · quality · open
Location: frontend/src/components/run-workspace/workbench/ValidationFixModal.vue:93-122
Problem: the "Go to Unmapped panel" button shows only when the client finds the matching Unmapped entry (`waiting !== null`); the spec hides only the count line. For EXTERNAL_ACCOUNT_NOT_MAPPED the match re-implements the server's partner extraction with `note.includes(name)` (DS-2: `importer/unmapped.py` `_partner_account`), so a note that names two unmapped accounts can match the wrong one, or none, and then the button is gone.
Fix: show the button whenever `control === 'mapping' && editable`; keep `waiting` for the count line only. Better still, let `collect_unmapped` return the row indices of each entry, and match on `row_idx` instead of the note.

### R5 · advisory · quality · open
Location: frontend/src/components/shared/EmptyState.vue:37
Problem: `theme="accent"` is not a frappe-ui 1.x Button theme (`gray`, `blue`, `green`, `red`): the button falls back to gray with a console warning on the empty Imports list, the filter-miss state, Run Detail and the dashboard. c005 removed the same invalid theme in ImportsList and left this one.
Fix: `variant="solid"` with the default theme, as in ImportsList.

### R6 · advisory · quality · open
Location: frontend/src/components/shared/PageHeader.vue:39-55
Problem: c005 Functions says the live-update dot moves into the sidebar footer and the mobile page header. On a phone only Run Detail shows it (RunHeader); the Imports list, Dashboard and Settings have none, while those pages also take realtime updates.
Fix: render `<RealtimeStatusIndicator />` in the `PageHeaderMobile` suffix slot of the wrapper.

### Earlier advisories and build decisions
- Advisory 1 (LinkField "No match" with "Could not load"): fixed. On `status === 'error'` the `emptyText` is "Could not load {doctype}." and the footer adds the Retry, with the text only when the kept selection hides the empty line (`LinkField.vue:73-77,143-151`).
- Advisory 3 (CsvDropzone double toast): fixed. A non-2xx answer returns before any local toast; only a 2xx answer with no `file_url` toasts locally; the network error is left to the interceptor (`CsvDropzone.vue:83-95`).
- Advisory 2 is R3 above.
- Native file input in CsvDropzone: accepted. The spec names it, and frappe-ui `FileUploader` hides its input with `display:none`.
- Stretched-button rows (RunsTable, RowsTable, RowCard, drawer backdrop): correct by the frappe-ui list docs. `ListRow` with no click handler renders a static `div`; rows are `position: relative` (`list/style.css:103`); the select Checkbox, InlinePartyEdit, Fix, kebab and posted link carry `relative` (Checkbox and Combobox pass `class` to their root). Select toggle and select all emit the old `select-toggle` / `select-all` events, which `RowsWorkbench.toggleSelect` / `selectAll(value)` read unchanged; the Fix button emits `row-action` `fix`, which opens the dialog with `editable`. Not seen on screen: Riz checks it in the manual test.
- `Progress` for one savings cycle (value clamped 0 to 100) and the custom treemap through `useChart` in `ChartContainer` (names escaped in the tooltip): as the plan decides.
- `vite.config.js` group order and `echarts ^6.1.0`: one echarts and one zrender in `yarn.lock`; the order keeps `frappe-ui/src/charts` out of `vendor-frappe-ui`.
- Design check FAILs in `settings/AccentColorPicker.vue` and `CustomHexInput.vue`: false positives. The colours are the accent presets the picker offers, data rather than decoration. No finding.

### Callers
- `get_validation_error_guide` (new): `ValidationFixModal.vue:29`, shape `{codes, fallback}`: matches.
- `row_explorer_set_account` (guard added): `ValidationFixModal.vue:167` (never sends a mapping-only row: no Save for `mapping`); the Desk `cashew_row_explorer.bundle.js` calls only `row_explorer_set_party`: still works.
- `PeriodFilter` events (`update:modelValue` / `update:range` replaced by `change`): both uses in `FilterBar.vue` (desktop chips and the BottomSheet) listen to `change`.
- `ValidationFixModal` props `editable`, emit `go-unmapped`: `RowsWorkbench.vue:253-259`; `UnmappedResolverPanel` exposes `scrollIntoView` for it.
- `COLUMN_DEFS` `title` and the `track` widths: `RowsTable.vue`, `WorkbenchToolbar.vue`; no column id removed.
- Removed files (`AppSwitcher.vue`, `MobileTopBar.vue`, `NavItems.vue`, `RunRow.vue`, `HelloWorld.vue`, `CsChart.vue`, `charts/echarts.js`, `theme.js`, `palette.js`) and `vue-echarts`: no reference left in `frontend/src`.

No cross-component problem beyond R4 (the c004 dialog copies the c001/f012 partner match). The c001 guard and the c004 dialog agree: a mapping code gets no Save.

Endpoints: `get_validation_error_guide` has its refusal test. `fx fb endpoints` also lists `row_open_documents`, `set_row_allocations` and `run_allocation_summary` as untested: they are f008 methods in the shared `api.py`, not f017 code; f008's review writes their refusal tests. No guest method.

Lint: pass, current (the one WARNING, `set_row_allocations` with no type hint at `api.py:1038`, is f008 code).

Acceptance: 1, 2, 3, 4, 6, 7, 8, 10, 12, 13, 15, 17 confirmed by code read and the build's headless screenshots (manual checks stay with Riz) · 5 confirmed (test_run_series) · 9 confirmed (test_error_guide, the drift scan) · 11 confirmed with R4 · 14 R1 · 16 R2
Tests: written 0 this round, 17 reused · passed 17 · failed 0 · gaps: items 1 to 4, 6 to 8 and 10 to 17 are SPA behaviour with no test runner, covered by the manual checks of the specs · outside the feature: test_unmapped (fails on base 9294706 too), test_budget_sync, test_dashboard_series, test_integration, test_integrity, test_resync, test_sqlite_import, all `DuplicateEntryError: ('Price List', 'Standard Buying', IntegrityError(1062 ...))`
- cashew_integration/tests/test_error_guide.py (13 tests, pass)
- cashew_integration/tests/test_run_series.py (4 tests, pass)
