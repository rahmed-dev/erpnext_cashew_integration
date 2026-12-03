# c003 linkfield-states-and-period-filter

Covers: 6, 7
Change: fix
After: c002

## Outcome
Every link picker shows what is happening: loading, the results, "No match", or "Could not
load" with a Retry. It never shows a blank list. On the Imports list, each Period choice
filters the list, because the period and its range reach the page in one update.

## Files
- frontend/src/components/shared/LinkField.vue: the four states (fix)
- frontend/src/components/imports-list/PeriodFilter.vue: one `change` event (fix)
- frontend/src/components/imports-list/FilterBar.vue: one patch per period change (fix)

## Functions
- `LinkField` state: `status` ref, one of `idle`, `loading`, `ok`, `error`; `lastQuery`
  ref.
  - `fetchOptions(txt)`: sets `status = 'loading'` and `lastQuery = txt`; on success
    `status = 'ok'`; on a failed call `status = 'error'` and `options` keeps only the selected option (or is
    empty when nothing is selected). The sequence
    guard (`seq`) stays: only the newest call writes `status` and `options`.
  - `retry()`: `fetchOptions(lastQuery)`.
  - Combobox `emptyText` (or its empty slot, whichever 1.2.0 offers):
    - `loading`: "Loading…"
    - `ok` with no options: `No match for "{lastQuery}"`, or `No {doctype} found` when
      `lastQuery` is empty
    - `error`: "Could not load {doctype}." plus a `Retry` button (subtle Button,
      `@click.stop="retry"`)
  - The selected value stays in `options` (as today), so the label still shows while a
    search fails.
- `PeriodFilter`: replaces the two emits in `pick()` and `saveCustom()` with one
  `emit('change', { period, period_range })`. `period_range` is null for a preset.
  `update:modelValue` and `update:range` are removed.
- `FilterBar`: `@change="setPeriodChange"` on both `PeriodFilter` uses (desktop chips and
  the mobile sheet); `setPeriodChange(v)` calls `patch({ period: v.period, period_range:
  v.period_range })`. `setPeriod` and `setPeriodRange` are removed.

## Data
None.

## Hooks
None.

## Permissions
No change. `LinkField` still calls `frappe.desk.search.search_link` (SPA API rule 2).

## Errors
- A failed search shows "Could not load" in the list and the c002 toast. Retry repeats the
  last query.
- Period: no error path.

## Platform premises
- frappe-ui 1.2.0 `Combobox` has `emptyText`, `loading`, `:filterable="false"`, and emits
  `update:query` and `focus`: `node_modules/frappe-ui/src/components/Combobox/Combobox.api.md:134-135,247-285`.
- The root cause of item 7: `FilterBar.patch()` spreads `props.filters`, and
  `ImportsList.patchFilters` replaces `state.filters` whole
  (`frontend/src/pages/ImportsList.vue:122-124`). Two emits in one tick both spread the old
  props, so the second (`period_range`) writes back the old `period`:
  `frontend/src/components/imports-list/FilterBar.vue:17-22`,
  `PeriodFilter.vue:25-41`.

## Screens
No wireframe. The three state lines show inside the open picker list, in the list's own
text style.

## Impact

### Touch points
| Consumer | Where | Breaks if |
|---|---|---|
| Party pickers | `BulkPartyModal.vue`, `InlinePartyEdit.vue`, `ValidationFixModal.vue` | a state line covers a result, or the value stops emitting |
| Company and account pickers | the 4 files moved to `LinkField` by c002 | same |
| Imports list | `FilterBar.vue` desktop and mobile `PeriodFilter` | one of the two uses keeps the old events |
| Saved filters | `localStorage` `cashew:imports:filters` | the stored shape changes (it does not) |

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
- `search_link` params, the debounce (250 ms) and the page length.
- `StatusFilter`, `CompanyFilter`, the filter array in `ImportsList.vue`.
- `PeriodSelector.vue` on the dashboard (it has its own events).

## Tests
Manual on the dev site (`~/benches/v16`, site `rahmed.dev`):
- Open a Customer picker: "Loading…", then the list. Type `zzzz`: `No match for "zzzz"`.
  Stop the bench web worker, type again: "Could not load Customer." with Retry; start it
  again, click Retry: the list shows (item 6).
- Imports list: pick This month, Last month, Last 3 months, then Custom with two dates: the
  list changes each time and the chip shows the choice. Reload the page: the choice stays.
  Repeat on a phone-width window through the Filters sheet (item 7).

## Tasks
- [x] `LinkField` status, retry and empty text
- [x] `PeriodFilter` single `change` event
- [x] `FilterBar` `setPeriodChange` on both uses
- [ ] `bench build --app cashew_integration`; run the manual checks
