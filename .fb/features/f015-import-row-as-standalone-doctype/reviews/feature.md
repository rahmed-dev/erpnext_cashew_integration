# Feature review

## Round 1 · 2026-12-03 · pass

Reviewed: c001 c002

Scope: the uncommitted working tree (`git diff` of 21 app files, plus the untracked
`patches/v1_1/` and `cashew_import_run_dashboard.py`). Lint: `pass, current` (0 ERROR,
0 WARNING after the review's test file, re-run 2026-12-03).

Read-only checks on rahmed.dev (production) on 2026-12-03:
- 1027 rows, 0 with an empty `import_run`, 0 where `import_run <> parent`, 0 orphans (left
  join to the run).
- For every run, `rows_total` equals its count of rows by `import_run` (no run differs).
- 0 duplicate `(import_run, row_idx)` pairs, so the `set_value` filters
  `{"import_run": run, "row_idx": n}` in api.py and worker.py hit one row each.
- Index `import_run_index` exists. DocPerm: System Manager and Accountant, read 1, write /
  create / delete 0. `tabDocType`: `istable` 0, `in_create` 1.
- 0 User Permissions on Company, 0 DocShares on the Cashew doctypes (R3 is not reachable
  today).

No blocker. No cross-component problem: c002 reads `Cashew Import Row` by `import_run`
(the c001 field, indexed), ordered by `row_idx` (the c001 order field); `frappe.client.get_list`
applies the c001 DocPerm, which gives the same roles (System Manager, Accountant) the run
DocPerm gives, so a user who can open a run reads its rows. `useRunRealtime.patchRow` keys on
`row_idx`, which every row carries. frappe-ui 0.1.278 `handleError` re-throws
(`resources.js:173`), so `Promise.allSettled` in `useRun.reload()` sees each failure.

### R1 · advisory · data · open
Location: cashew_integration/patches.txt:10
Problem: the backfill is the last `post_model_sync` line, after the 3 v1_0 patches that now
filter on `import_run`. On a site that has not yet run those patches (an older backup restored
and migrated), `resync_run_counters` runs first, finds 0 rows per run (every `import_run` is
still NULL) and writes `rows_total` / `rows_valid` / `rows_failed` / `rows_skipped` = 0, and for
runs that own no JE also blanks `rows_posted`, `started_on`, `finished_on`. Not reachable on
rahmed.dev: Patch Log has all 3 v1_0 patches, and no other site has the app.
Fix: move `cashew_integration.patches.v1_1.backfill_import_row_run` above the 3 v1_0 lines in
`[post_model_sync]` (Frappe tracks patches by name, so the move does not re-run anything).

### R2 · advisory · security · open
Location: cashew_integration/api.py:122, 191, 368, 452
Problem: `parse_and_preview`, `validate_import`, `arm_import` and `queue_run` check only
`read` on the run at entry (`frappe.has_permission("Cashew Import Run", doc=run, throw=True)`,
default ptype), then write rows with `frappe.db.set_value` (validate / arm / queue) or
`insert_run_rows`. The plan now makes these endpoints the only row writers ("every row write
goes through api.py"). Today the run's read and write roles are the same, so no user reaches a
write with read only; a DocShare with read only would. `parse_and_preview` is covered by its
`run.save(ignore_permissions=False)` before the row writes. Pre-existing, not new in f015.
Fix: `frappe.has_permission("Cashew Import Run", ptype="write", doc=run, throw=True)` in the
three methods, as the `row_explorer_set_*` methods already do.

### R3 · advisory · security · open
Location: cashew_integration/cashew_integration/doctype/cashew_import_row/cashew_import_row.json, permissions
Problem: as a child table, a row inherited every permission of its run. Standalone, a row is
scoped only by its own DocPerm: a User Permission on Company restricts runs (the run has a
`company` Link) but not rows (no `company` field), so a restricted Accountant would list rows of
every company through `/app/cashew-import-row` or `frappe.client.get_list`. Not reachable today
(0 User Permissions on Company; one user).
Fix: when a second user comes, add a `permission_query_conditions` hook for Cashew Import Row
that joins to the permitted runs (`import_run in (select name from tabCashew Import Run where
...)`), or a `company` field fetched from the run.

### R4 · advisory · quality · open
Location: cashew_integration/importer/sqlite_reader.py:245, cashew_integration/tests/test_sqlite_import.py:277
Problem: two comments still name `api._dict_to_child`, which f015 deleted; the next reader looks
for a function that does not exist.
Fix: name `cashew_import_row.insert_run_rows` in both comments.

### Callers
- `Cashew Import Run.import_rows` (removed): api.parse_and_preview, validate_import,
  arm_import, queue_run, row_explorer_load / set_party / set_account / revalidate,
  worker._process, scripts/correct_stale_loan_je.py, scripts/repost_same_currency_transfers.py:
  all moved to `get_run_rows` / `insert_run_rows`. No hit left in Python, Desk JS, the row
  explorer bundle or `frontend/src` (grep `import_rows`).
- `parent` / `parenttype` filters on Cashew Import Row: worker._revert, worker._write_row_result,
  reconcile._stamp_rows and reconcile_run, resync.find_prior_postings (SQL join and select),
  resync._stamp_successor message, idempotency._fetch_posted_hashes (SQL join), unmapped.collect_unmapped,
  the 3 v1_0 patches, the 2 scripts, api validate / arm / queue `set_value` filters: all moved to
  `import_run`. Remaining `parent` hits (dashboard_series.py:793 on Budget Account,
  resync.py:322 on Fiscal Year Company, custom JSON) are other doctypes: still work.
- `api._dict_to_child`, `api._child_to_dict`, `worker._row_to_dict` (removed): no caller left;
  the 2 scripts import `row_to_dict`. Two stale comments (R4).
- `row_to_dict` on a `frappe._dict`: same key set as the old `worker._row_to_dict`
  (`get_fieldnames_with_value`), plus `import_run`; `_write_row_result` still relies on every
  field being present as None: still true.
- `run.save()` removed from row_explorer_set_party / set_account / revalidate: each method keeps
  `has_permission(..., ptype="write")` and the `_ROW_EXPLORER_MUTATION_ALLOWED_STATUSES` guard
  before any write; each target row is written with one `frappe.db.set_value` of the fields the
  old code changed; return payloads and `emit_row_update_batch` unchanged. The run controller
  has no `validate` status guard (only `_force_new_run_to_draft`), so nothing was lost with the
  save.
- `CashewImportRun.on_trash`: rows go after the status guard and before
  `check_if_doc_is_linked` (`frappe/model/delete_doc.py:177-185`); both SPA delete paths
  (`PreviewSection.vue:70`, `RunHeader.vue:97`) use `frappe.client.delete`, so they reach it. No
  code deletes a run with `frappe.db.delete` outside the tests.
- `posted_docname` (Dynamic Link) now on a standalone doctype: the Delete link check on a
  Journal Entry names the row instead of the run; it blocked a JE delete before too (rows are
  docstatus 0 either way). Cancel is unchanged (blocks only on submitted referrers).
- `useRun()` return shape unchanged; RunWorkspace, RowsWorkbench, InlineRowDrawer (filters `_`
  keys; now shows `import_run` in place of `parent`/`parenttype`/`idx`): still work.
- `frappe.get_all` in `get_run_rows` has no page limit (`frappe/__init__.py:1405-1406`), and
  `frappe.client.get_list` with `limit_page_length: 0` has none (`frappe/client.py:33,59`).

Acceptance: 1 confirmed (production counts above; test_get_run_rows_returns_rows_in_row_idx_order,
test_patch_fills_import_run_from_parent_and_is_idempotent) · 2 confirmed by code read
(`in_standard_filter`, `in_list_view`, DocPerm read) · 3 confirmed by code read
(test_run_dashboard_lists_rows_by_import_run) · 4 confirmed by code read
(test_insert_run_rows_rejects_a_select_value_not_in_options,
test_row_to_dict_gives_the_same_keys_for_dict_and_document; existing test_sqlite_import /
test_integration parse-and-post cases moved by fb-build) · 5 confirmed by code read
(worker._revert filter on `import_run`; test_integration revert case) · 6 confirmed by code
read (test_delete_of_a_parsed_run_deletes_its_rows,
test_delete_of_a_completed_run_throws_and_keeps_its_rows) · 7 confirmed by code read
(test_row_explorer_set_party_writes_both_rows) · 8 confirmed by code read (idempotency and resync
joins; test_integration second-import case, test_resync fixtures) · 9 confirmed by DocPerm read
on production (test_user_without_role_cannot_list_rows, test_accountant_reads_a_row,
test_accountant_cannot_save_a_row, test_accountant_cannot_delete_a_row). Boundary: a parse of
0 rows deletes the old rows and inserts none; a run with 0 rows gives `rows = []` in the SPA.

Endpoints: no guest method. Refusal tests written for the 5 `untested` methods of
`fx fb endpoints -f f015` (parse_and_preview, validate_import, arm_import, queue_run,
row_explorer_load) and for row_explorer_set_party / set_account / revalidate; each method calls
`frappe.has_permission(..., throw=True)` before any read or write (code read).

Tests: written 21 · passed 0 · failed 0 · NOT RUN · gaps: none in the c001 Tests section;
c002 has only its manual check (no SPA test runner).
- cashew_integration/tests/test_import_row_standalone.py (new; ruff-formatted by pre-commit)

Why not run: the only site with this app is rahmed.dev, which is production (real books).
`fx fb bench run-tests` and `bench run-tests` write test records into that database, and the
existing app tests use company "Code.Solutions", which rahmed.dev does not have. The new file
uses the first Company of the site and makes its own users, Customer and runs, and holds no
commit, but it still writes inside the production database until rollback. Run it on a dev
site that has the app:
`fx fb bench run-tests --module cashew_integration.tests.test_import_row_standalone`.
Open task left in the specs: the c001 Desk check (Connections count = `rows_total`) and the
c002 SPA check are the user's manual test.
