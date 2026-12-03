# c001 standalone-import-row

Covers: 1, 2, 3, 4, 5, 6, 7, 8, 9
Change: refactor
After: none

## Outcome
Cashew Import Row is a standalone DocType with a Link `import_run` to its run, in the same
table `tabCashew Import Row`, with the same row names. Every server path that read
`run.import_rows` or filtered on `parent` reads the rows through one set of row functions
in the Cashew Import Row controller module. A `post_model_sync` patch fills `import_run`
on existing sites. The Cashew Import Run form loses its rows table and gets a Connections
tab.

## Files
- cashew_integration/cashew_integration/doctype/cashew_import_row/cashew_import_row.json: `istable` 0, field `import_run`, read-only DocPerm, `in_create` 1 (refactor)
- cashew_integration/cashew_integration/doctype/cashew_import_row/cashew_import_row.py: the row functions below, module level (refactor)
- cashew_integration/cashew_integration/doctype/cashew_import_run/cashew_import_run.json: remove `section_break_rows` and `import_rows` (refactor)
- cashew_integration/cashew_integration/doctype/cashew_import_run/cashew_import_run.py: `on_trash` deletes the rows (refactor)
- cashew_integration/cashew_integration/doctype/cashew_import_run/cashew_import_run_dashboard.py: the Connections tab (new)
- cashew_integration/patches/v1_1/__init__.py (new)
- cashew_integration/patches/v1_1/backfill_import_row_run.py: the backfill patch (new)
- cashew_integration/patches.txt: register the patch last in `[post_model_sync]` (refactor)
- cashew_integration/api.py: reads and writes through the row functions (refactor)
- cashew_integration/importer/worker.py, reconcile.py, resync.py, idempotency.py, unmapped.py: `parent` to `import_run` (refactor)
- cashew_integration/importer/realtime.py: docstring only, the word "child" (refactor)
- cashew_integration/patches/v1_0/flag_externally_cancelled_rows.py, resync_run_counters.py, backfill_transfer_row_rates.py: `parent` to `import_run` (refactor)
- cashew_integration/scripts/correct_stale_loan_je.py, repost_same_currency_transfers.py: `parent` / `run.import_rows` to `import_run` / `get_run_rows` (refactor)

## Functions
In `cashew_import_row.py`, module level (the one owner of row reads and row creation, DS-2):

- `get_run_rows(run_name: str) -> list[frappe._dict]`: `frappe.get_all("Cashew Import Row",
  filters={"import_run": run_name}, fields=["*"], order_by="row_idx asc")`. No permission
  check: the callers check the run first.
- `insert_run_rows(run_name: str, rows: list[dict]) -> None`: for each row dict,
  `frappe.new_doc("Cashew Import Row")`, copy the keys that do not start with `_` (the rule
  of the old `api._dict_to_child`, which moves here and is deleted from `api.py`), set
  `import_run`, then `doc.insert(ignore_permissions=True)`. `insert()` runs the same field
  checks and link checks that the old run save ran on each child row (data fields, selects,
  non-negative, length, sanitising, links). `ignore_permissions` because the row DocPerm is
  read-only; the caller has already checked write permission on the run.
- `row_to_dict(row) -> dict`: a plain dict of every value field of a row, for the
  validation and posting engines. It accepts a `frappe._dict` from `get_run_rows` and a
  `Document`. It replaces both `api._child_to_dict` and `worker._row_to_dict` (DS-2: one
  helper, not two); both are deleted.
- `delete_run_rows(run_name: str) -> None`: `frappe.db.delete("Cashew Import Row",
  {"import_run": run_name})`.

Changed callers:

- `api.parse_and_preview`: `run.set("import_rows", [])` + `run.append` become
  `delete_run_rows(run.name)` then `insert_run_rows(run.name, rows)`; `run.save()` stays for
  the run fields.
- `api.validate_import`, `api.arm_import`, `api.queue_run`: `run.import_rows` becomes
  `get_run_rows(run.name)`; the `{"parent": run.name, "row_idx": ...}` filters of
  `frappe.db.set_value` become `{"import_run": run.name, "row_idx": ...}`.
- `api._child_to_dict` and `worker._row_to_dict`: deleted; every caller uses `row_to_dict`.
- `api.row_explorer_load`: rows from `get_run_rows`.
- `api.row_explorer_set_party`, `row_explorer_set_account`, `row_explorer_revalidate`: read
  with `get_run_rows`; replace `r.x = v` / `r.set(k, v)` on child docs with a `changes` dict
  per row, written with one `frappe.db.set_value("Cashew Import Row", r.name, changes)`;
  remove `run.save()` (no run field changes there). The return payloads and the realtime
  `emit_row_update_batch` calls stay the same.
- `worker._process` line 102: `[_row_to_dict(r) for r in run.import_rows]` becomes
  `[row_to_dict(r) for r in get_run_rows(run.name)]`. Without this no run posts.
- `worker` (line ~367, ~493), `reconcile` (~65, ~77, ~107), `resync` (~74-76, ~286),
  `idempotency` (~91-92), `unmapped` (~82): `parent` becomes `import_run` in fields,
  filters, raw SQL joins (`p.name = r.import_run`) and messages; `parenttype` filters go.
- The 3 old patches and 2 scripts: the same `parent` to `import_run` change;
  `run.import_rows` becomes `get_run_rows(run.name)`; a call to `worker._row_to_dict`
  becomes `row_to_dict`. The patches already ran on every site and do not run again; the
  edit keeps them correct if one is re-run by hand.
- `CashewImportRun.on_trash`: after the status guard (unchanged), `delete_run_rows(self.name)`.
- `backfill_import_row_run.execute()`: see Data.

## Data
**Cashew Import Row** (module Cashew Integration, naming hash, unchanged):
- `istable` 1 to 0. `in_create` 1: rows come from an import only, so Desk shows no New
  button.
- New `import_run`: Link to Cashew Import Run, `reqd` 1, `read_only` 1, `search_index` 1,
  `in_standard_filter` 1, `in_list_view` 1; first in `field_order`.
- The 45 existing fields do not change. The existing `in_list_view` flags stay.
- `sort_field` `row_idx`, `sort_order` ASC.
- DocPerm: the run's roles, read-only: System Manager and Accountant, each with read,
  report, export. No write, create or delete. (Riz, 2026-12-03.)

**Cashew Import Run**: remove `section_break_rows` and `import_rows` from `fields` and
`field_order`. Nothing else changes.

**Dashboard** `cashew_import_run_dashboard.py`:
`get_data()` returns `{"fieldname": "import_run", "transactions": [{"label": "Rows",
"items": ["Cashew Import Row"]}]}`.

**Patch** `backfill_import_row_run.execute()`:
1. If `tabCashew Import Row` has no `parent` column (`frappe.db.has_column`), return: a fresh
   install has no old rows.
2. Count the rows with `import_run` null.
3. `UPDATE `tabCashew Import Row` SET import_run = parent WHERE (import_run IS NULL OR
   import_run = '') AND parent IS NOT NULL AND parent != ''`.
4. Count the rows still null, and the rows whose `import_run` names no Cashew Import Run.
   Print the three counts. Do not delete any row.
The `parent`, `parentfield` and `parenttype` columns stay in the table; no code reads them.

## Hooks
None new. `doc_events` on Journal Entry (`reconcile.on_document_cancelled`,
`on_document_trashed`) stay; their row lookups move to `import_run` with `reconcile.py`.

## Permissions
- New DocPerm on Cashew Import Row: System Manager and Accountant, read / report / export
  only (see Data). These are the run's roles. A REST `PUT` or `DELETE` on a row is refused,
  so no row write can skip the run status guard in `api.py`.
- Every whitelisted method in `api.py` keeps its `frappe.has_permission("Cashew Import Run",
  ...)` check at entry, unchanged. `get_run_rows` and the row writes run after that check.
- The row writes use `frappe.db.set_value`, as the worker and validate already do, and
  `insert_run_rows` uses `insert(ignore_permissions=True)`. Both run only after the run
  permission check of the calling endpoint, as the old `run.save()` path did.
- Behaviour change: the old Desk grid let an Accountant edit row fields in the run form.
  The row form is now read-only; row fixes go through Run Detail or `cashew-row-explorer`.

## Errors
- The patch is safe to run twice: step 3 only touches rows with no `import_run`.
- A row whose `parent` names a deleted run keeps that value in `import_run`; the patch
  counts it, and the link check does not run on a raw UPDATE.
- `insert_run_rows` runs inside the request transaction of `parse_and_preview`; a failure
  rolls back all rows and the run fields together, as before.
- `on_trash` throws before the row delete for the blocked statuses, so no row goes when the
  run stays.
- A deleted run restored from Deleted Document comes back with no rows: the rows were
  deleted separately. Accepted: only Draft, Parsed, Validated, Failed, Cancelled and
  Reverted runs can be deleted, and a re-parse rebuilds their rows from the source file.
- A row that fails a field check or a link check in `insert_run_rows` stops the parse with
  the Frappe error, as the old run save did.

## Platform premises
- Model sync adds columns and never drops one, so `parent` survives `istable` 1 to 0:
  `frappe/database/mariadb/schema.py:26` adds the child columns only on create, and
  `alter()` (line 71) only adds columns and drops indexes.
- `on_trash` runs before the link check, so the rows go before `check_if_doc_is_linked`:
  `frappe/model/delete_doc.py:178` then `:185`.
- The old run save ran field checks on each child row (`frappe/model/document.py:1080-1090`)
  and link checks on each child row (`document.py:1483-1490`). `insert()` on the row runs
  the same checks on the row itself, so parse keeps them.
- Frappe 16.60.2 (`frappe/__init__.py:58`).

## Screens
None. Desk list view and Connections tab are standard Frappe; c002 covers the SPA.

## Impact

### Touch points
| Consumer | Where | Breaks if |
|---|---|---|
| Parse | `api.parse_and_preview` | rows not inserted or old rows not deleted |
| Validate / arm / queue | `api.validate_import`, `arm_import`, `queue_run` | `set_value` filter still on `parent` |
| Row explorer and SPA row fixes | `api.row_explorer_load`, `_set_party`, `_set_account`, `_revalidate` | changes kept in memory and never written |
| Worker post / revert | `importer/worker.py` (`_process` line 102, `_row_to_dict`) | `.meta` on a `_dict` raises, nothing posts |
| Drift detection | `importer/reconcile.py`, JE `doc_events`, daily job | rows of a cancelled JE not found |
| Resync / idempotency | `importer/resync.py`, `idempotency.py` raw SQL | join on `r.parent` fails on a fresh site |
| Unmapped entities | `importer/unmapped.py` | filter on `parenttype` |
| Field guide | `importer/field_guide.py` | none: reads meta labels only |
| Desk run form | `cashew_import_run.js` | none: no code reads the grid |
| SPA | `frontend/src/composables/useRun.js` | reads `import_rows`: c002 |
| Old patches, scripts | `patches/v1_0/*`, `scripts/*` | fail on a fresh install |

### Frappe blast radius
- **Server:** `doc_events` Journal Entry on_cancel / on_trash (reconcile) · run controller
  `on_trash` · 14 whitelisted methods in `api.py`, of which 8 touch rows · daily
  `reconcile_all_runs` · no query report, print format, notification or server script.
- **Client:** `cashew_import_run.js` (no grid code) · `cashew_row_explorer.bundle.js` (calls
  `api.row_explorer_*` only, unchanged) · SPA `useRun.js` (c002).
- **Metadata:** no custom field or property setter on these doctypes · no fixture · list
  view settings as above · new dashboard file · no workspace link change.
- **Data:** all existing rows on live get `import_run` from `parent` · naming hash unchanged
  · no `permission_query_conditions`.
- **Tests:** `tests/test_integration.py`, `test_sqlite_import.py`, `test_resync.py` use
  `parent` / `import_rows` and must move.

### Migration
Patch `cashew_integration.patches.v1_1.backfill_import_row_run`, last line of
`[post_model_sync]`. It prints the counts of Data, step 4.

### Reversibility
needs-patch. The rows and their names stay; `parent` stays filled. A rollback restores the
old JSON and code; rows created after the change have an empty `parent` and need a patch
`parent = import_run, parenttype = 'Cashew Import Run', parentfield = 'import_rows'`.

### Not changing
- The 45 row fields, their labels and the field guide text.
- Run statuses, counters and the `validate` guard.
- f004 revert logic, posting logic, the JE shape.
- The realtime event shape (`emit_row_update`, `emit_row_update_batch`).
- `cashew_row_explorer.bundle.js` and the SPA (c002).
- Row naming. No `{run}-{row_idx}` names.

## Tests
- `tests/test_import_row_standalone.py` (new):
  - the patch fills `import_run` from `parent` on a row inserted with `parent` set and
    `import_run` null, and a second run changes nothing (item 1);
  - `get_run_rows` returns rows in `row_idx` order (item 1);
  - delete of a Parsed run deletes its rows; delete of a Completed run throws and keeps them
    (item 6);
  - `frappe.get_list("Cashew Import Row")` as a user with no Accountant or System Manager
    role raises a permission error; an Accountant can read a row and cannot `save()` it
    (item 9);
  - `insert_run_rows` with a row whose Select field holds a value not in its options raises
    a validation error (item 4);
  - `row_to_dict` returns the same keys for a `frappe._dict` and a `Document` (item 4);
  - the run dashboard lists Cashew Import Row by `import_run` (item 3).
- `tests/test_integration.py`, `tests/test_sqlite_import.py`: move to `get_run_rows` /
  `import_run`; their parse, post, revert and second-import cases prove items 4, 5, 8.
- `tests/test_resync.py`: fixtures use `import_run` instead of `parent` (item 8).
- A row-explorer case: `row_explorer_set_party` on two rows writes both rows to the
  database (read back with `frappe.db.get_value`) (item 7).

## Tasks
- [ ] Cashew Import Row JSON: `istable` 0, `in_create` 1, `import_run`, sort, read-only DocPerm
- [ ] `get_run_rows`, `insert_run_rows`, `delete_run_rows`, `row_to_dict` in `cashew_import_row.py`
- [ ] Cashew Import Run JSON: remove the rows section and table
- [ ] `cashew_import_run_dashboard.py`
- [ ] `on_trash` row delete
- [ ] the backfill patch and its `patches.txt` line
- [ ] `api.py`: parse, validate, arm, queue, row explorer load / set party / set account / revalidate
- [ ] `importer/`: worker (`_process` line 102, delete `_row_to_dict`), reconcile, resync, idempotency, unmapped, realtime docstring
- [ ] the 3 old patches and the 2 scripts
- [ ] `bench --site rahmed.local migrate` (the dev site with a restored copy of live data), and check the patch counts in the output
- [ ] open an old run in Desk: Connections tab count = `rows_total`; open the row list filtered by it
