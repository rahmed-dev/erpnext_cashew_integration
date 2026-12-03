# c002 spa-row-reads

Covers: 1, 7
Change: refactor
After: c001

## Outcome
SPA Run Detail loads the rows of a run with `frappe.client.get_list` on Cashew Import Row,
filtered by `import_run`, in the same call cycle as the run document. The composable keeps
its return shape, so no page or component changes. All rows load in one call, as before:
the workbench filters, counts and bulk selects work on the full list. Server paging is
f017.

## Files
- frontend/src/composables/useRun.js: a second resource for the rows (refactor)

## Functions
- `useRun(runName)`: unchanged signature and return
  `{ doc, rows, loading, error, reload, patchDoc, patchRow, replaceAllRows }`.
  - `docResource`: `frappe.client.get` on Cashew Import Run (as today); `onSuccess` sets
    `doc` only. It no longer reads `data.import_rows`.
  - `rowsResource` (new): `createResource({ url: 'frappe.client.get_list', makeParams: () =>
    ({ doctype: 'Cashew Import Row', filters: { import_run: runName.value }, fields: ['*'],
    order_by: 'row_idx asc', limit_page_length: 0 }) })`; `onSuccess` sets `rows`.
  - `reload()`: reloads both resources at once (`Promise.all`); `loading` goes false when
    both finish; `error` takes the first error of either.
  - `patchDoc`, `patchRow`, `replaceAllRows`: unchanged.

## Data
Reads Cashew Import Row (all fields, c001) and Cashew Import Run (as today). Writes none.

## Hooks
None.

## Permissions
`frappe.client.get_list` applies the Cashew Import Row DocPerm of c001 (System Manager and
Accountant, read): SPA API rule 1, no custom read endpoint. The same DocPerm already guards
the run read (`frappe.client.get` on Cashew Import Run), so a user who can open a run can
read its rows. The `/cashew` route gate (`www/cashew.py:43`, System Manager or Accounts
Manager) does not change here.

## Errors
A failed rows call sets `error` and leaves `rows` empty; RunWorkspace shows its existing
error state. The run document still shows when only the rows call fails.

## Platform premises
- `frappe.client.get_list` with `limit_page_length: 0` returns all rows (no page limit):
  `frappe/client.py:27,34,59` (`get_list`, default 20, passed on to `frappe.get_list`),
  where 0 means no limit.
- frappe-ui `createResource` `reload` is the async `fetch` function, so it returns a
  promise: `frontend/node_modules/frappe-ui/src/resources/resources.js:30-32, 46, 53`
  (frappe-ui 0.1.278).

## Screens
None. Run Detail looks the same.

## Impact

### Touch points
| Consumer | Where | Breaks if |
|---|---|---|
| Run Detail page | `src/pages/RunWorkspace.vue` (`useRun`, `reload` on route change) | `rows` stays empty |
| Realtime | `src/composables/useRunRealtime.js` (`patchRow` by `row_idx`) | rows lack `row_idx` |
| Preview table, workbench, bulk party | components fed by `rows` | row objects lose a field they read |

### Frappe blast radius
- **Server:** none (c001 owns the server).
- **Client:** `useRun.js` only; its callers are unchanged.
- **Metadata:** none.
- **Data:** none.
- **Tests:** no SPA unit tests exist for `useRun`.

### Migration
None.

### Reversibility
reversible.

### Not changing
- Every component and page under `frontend/src`.
- `useRunRealtime.js` and the realtime event shape.
- Client-side paging in `PreviewTable.vue`.

## Tests
A manual check, because the SPA has no test runner for composables:
- open an old run (migrated by c001) in `/cashew`: the row count equals `rows_total`, the
  first row is `row_idx` 1 (item 1);
- set a party on two rows with the bulk party modal: both rows update at once and keep the
  value after a page reload (item 7).

## Tasks
- [ ] split the run and row resources in `useRun.js`
- [ ] `reload()` waits for both; `loading` and `error` as above
- [ ] `bench build --app cashew_integration`
- [ ] open an old run and a new run in `/cashew`; check the row count and a bulk party change
