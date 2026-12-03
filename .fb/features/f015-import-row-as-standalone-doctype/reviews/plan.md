# Plan validation — f015 — 2026-12-03

Result: FAIL

## Findings

1. FAIL permissions (data, native §7/§8): plan.md Data line 45-46 says the row DocPerm is
   "System Manager and Accounts Manager ... Same roles as the run". That is false. The run
   gives **System Manager** (all rights) and **Accountant** (read/write/create, no delete):
   `cashew_import_run.json` `permissions`, and `tabDocPerm` on rahmed.dev and pro-rerun.local
   say the same (no Custom DocPerm on either site). c001 Data line 75-76 grants Accounts
   Manager read/write/create/delete on every row. The result: an Accounts Manager who cannot
   read a run gets REST create/write/delete on that run's rows, and an Accountant who can read
   the run sees no rows in its Connections tab. It also conflicts with plan.md Flow line 88-89
   ("The new row DocPerm guards the direct reads only"): write/create/delete open
   `/api/resource/Cashew Import Row` writes that skip the run status guard
   (`_ROW_EXPLORER_MUTATION_ALLOWED_STATUSES`) and the run `has_permission` check. All row
   writes in the specs go through `frappe.db.set_value`, `db_insert` and `frappe.db.delete`,
   and none of these needs a DocPerm. Fix: in plan.md Data and in c001 Data and Permissions,
   give the row DocPerm read, report and export only. Give it to the run's roles, or to the
   roles that Riz chooses (see the question below). Then correct the "same roles" sentence and
   the role list in acceptance item 9 and in the c001 item 9 test.

2. FAIL coverage, item 4 (and DS-2): c001 Changed callers line 59-61 lists `worker` "line
   ~102" only as a `parent` to `import_run` change. Line 102 is
   `rows = [_row_to_dict(r) for r in run.import_rows]`, and
   `worker._row_to_dict` (worker.py:449-451) reads `child_row.meta`. A `frappe._dict` from
   `get_run_rows` has no `meta`: the call returns None and raises AttributeError, so no run
   posts. The two scripts in c001 Files call `worker._row_to_dict` too
   (correct_stale_loan_je.py:37,132, repost_same_currency_transfers.py:32,137), and the spec
   moves them onto `get_run_rows`. The spec changes only `api._child_to_dict` to
   `dict(row)`. That leaves two converters that do the same job. Fix: in c001 Functions,
   `worker._process` reads `get_run_rows(run_name)`. Name one row-to-dict converter: either
   `get_run_rows` returns plain dicts and both `api._child_to_dict` and
   `worker._row_to_dict` are deleted, or one helper lives in `cashew_import_row.py`. List
   every caller, including the two scripts.

3. FAIL premises / coverage, item 4: c001 Functions line 39-40, plan.md Flow line 86-87 and
   the premise on line 122 say that `insert_run_rows` follows "the same SQL path as the old
   child-table save, no per-row validate". The SQL statement is the same, but the old save
   was not free of checks:
   - `parse_and_preview` saves an existing run, so the rows went through `run.save()`, then
     `update_child_table`, then `db_update`, then `db_insert` (document.py:2841-2843). The
     cited document.py:740 is the `insert()` path, which this code does not use.
   - Before that `db_insert`, the save ran Frappe's field checks on each child:
     `_validate_data_fields`, `_validate_selects`, `_validate_length` and `_sanitize_content`
     (document.py:1080-1090), and the link check (document.py:1483-1490).
   A bare `new_doc().db_insert()` skips all of these. After the change, a bad Select value or
   a mapping that names a deleted Account is stored without an error, where before the parse
   failed. HTML in an imported `title` or `note` is also no longer sanitised. This breaks "no
   new behaviour" and item 4 ("parses, validates ... as before"). Fix: `insert_run_rows` runs
   the same per-row checks before `db_insert` (the field checks above, plus
   `get_invalid_links()` with a raise on a hit). Or plan.md records the dropped checks as an
   accepted change. In both cases, correct the premise proof to the save path.

4. note tasks: the c001 Tasks line 202 runs `bench --site work.local migrate`, but work.local
   does not have cashew_integration installed (`tabInstalled Application`; it has no
   `tabCashew Import Row` table). The app is on pro-rerun.local (885 rows, 13 runs) and
   rahmed.dev (1027 rows, 15 runs). Both sites have clean data: no row without `parent`, no
   row whose `parent` names a missing run, and no duplicate (`parent`, `row_idx`) pair. Fix:
   name the dev site that has the app.

5. note premises: c002 premise line 45-47 cites only client.py. In 16.60.2,
   `frappe.get_list` runs `frappe.model.qb_query` (frappe/__init__.py:1380-1382). "0 means no
   limit" is proved at qb_query.py:162-167 and frappe/database/query.py:311. The premise on
   line 48 (`createResource.reload()` returns a promise) has no proof. Its proof is
   `frontend/node_modules/frappe-ui/src/resources/resources.js:46,53` (frappe-ui 0.1.278,
   async `fetch`). Fix: add both proofs.

6. note behaviour: when a run is deleted, Frappe saves `doc.as_json()` as a Deleted Document
   (delete_doc.py:228,246). Before the change, that JSON held the rows. After it, the rows go
   through `frappe.db.delete` in `on_trash`, so a restored run comes back with no rows. Fix:
   one line under c001 Impact, Not changing / Reversibility, that accepts this. Or
   `delete_run_rows` deletes through `frappe.delete_doc` when a backup is wanted.

7. note Flow: plan.md Flow line 84-85 gives "on a fresh install the `parent` column does not
   exist" as the reason to edit the 3 old patches. On a fresh install Frappe marks every patch
   as done and runs none of them (frappe/installer.py:372, `set_all_patches_as_completed`).
   This covers the new backfill patch too. The edit is harmless hygiene, and no reason line
   needs it. `scripts/` holds one-off scripts, which app-layout does not allow in the package.
   This is old code, so it is not a reason to move them now.

## Checks
coverage FAIL (item 4: findings 2, 3) · data FAIL (finding 1) · order PASS · specs PASS ·
DS-1 n/a (one module) · DS-2 1 FAIL (finding 2) · DS-3 PASS (row writers unchanged) ·
DS-4 n/a (no external system; JE drift via reconcile unchanged) · DS-5 PASS (run-scoped delete
behind the on_trash status guard; patch deletes nothing) · DS-6 n/a · DS-7 n/a · DS-8 PASS ·
DS-9 PASS (reads bounded by run; unpaged SPA list accepted, f017) · DS-10 PASS ·
native FAIL (finding 1) · premises FAIL (finding 3), 1 note (finding 5) ·
placement PASS (new files: doctype dashboard, patches/v1_1, tests/; api.py and importer/ allowed
by cashew_integration/cashew_integration/AGENTS.md) · split PASS · review PASS (Review: yes) ·
generic claim PASS (none)

Verified premises: schema.py:26 (child columns only on create) and alter() (it adds columns
and never drops one); delete_doc.py:178 (on_trash) before :185 (link check);
document.py:2773-2775 (hash name in db_insert); `__version__` 16.60.2 (frappe/__init__.py:58).
