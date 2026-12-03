# f015 proposal — Import Row as Standalone DocType

Source: fb-explore session with Riz, 2026-12-03.

## Need

`Cashew Import Row` is a child table (`istable: 1`) of `Cashew Import Run`, field
`import_rows`. Riz calls this a flawed data model from the start: a run can hold
hundreds of rows (one live export had 652 transactions), each row has 45 fields and its
own life cycle (validate, post, revert, resync, fix), and a row cannot carry a child
table of its own. The fix is a design fix, not a speed fix: make `Cashew Import Row` a
standalone DocType that links to its run.

This is a refactor with no new behaviour. It must come before f008, because f008 puts
its invoice allocations as a child table on the row (Frappe has no nested child tables).

## Users

Riz, as the only operator, through the Cashew SPA (`/cashew`, Run Detail) and Desk.
No new role.

## What the app has

- `Cashew Import Row`: child table, 45 fields. `Cashew Import Run.import_rows` is the
  only Table field on the run.
- 20 files touch the rows (28 refs to `import_rows`): `importer/` (worker, idempotency,
  resync, reconcile, unmapped, realtime, field_guide, sqlite_reader), `api.py`, `hooks.py`,
  patches `backfill_transfer_row_rates`, `flag_externally_cancelled_rows`,
  `resync_run_counters`, scripts `correct_stale_loan_je`,
  `repost_same_currency_transfers`, tests `test_integration`, `test_sqlite_import`, and
  SPA `frontend/src/composables/useRun.js`.
- Writes are already per row: `frappe.db.set_value("Cashew Import Row", row["name"], ...)`
  in `worker.py` and `api.py`. These keep working.
- Reads go through the parent: `run.import_rows` in `worker.py:102` and `api.py`
  (lines ~200, ~377, ~460). Row creation is `run.append("import_rows", ...)` +
  `run.save()` in `api.py:143-156`.
- The SPA loads the whole run with `frappe.client.get` and reads `data.import_rows`
  (`useRun.js:21`) — every row in one response, no paging.
- ERPNext documents link back through custom fields `cashew_import_run` +
  `cashew_row_hash` (e.g. `custom/sales_invoice.json`), not through the row `name`. No
  posted document needs a change.

## Options

- A. **Standalone DocType, data stays in place.** Set `istable: 0` on Cashew Import Row,
  add Link `import_run` (indexed), patch `UPDATE tabCashew Import Row SET import_run =
  parent`, drop the Table field from the run. Row names stay the same. Cost: the code
  changes above plus one patch; no data copy.
- B. **New DocType, copy the data.** Create a new DocType and copy every row across.
  Cost: a data copy on live, new row names, and the old table to remove. Gains nothing
  over A.
- C. **Keep the child table, add paged reads only.** Cost: small, but leaves the flawed
  model and blocks the f008 allocations child table. Rejected by Riz.

## Choice

- **Option A.** Standalone DocType; existing rows stay in `tabCashew Import Row`; the
  patch fills `import_run` from `parent`. (Riz agreed.)
- Own feature, built before f008. (Riz agreed.)
- Cashew Import Row gets its own DocPerm for System Manager and Accounts Manager — the
  same roles as the run.
- `Cashew Import Run.on_trash` deletes its rows. f004 revert is unchanged (it cancels
  the posted documents, not the rows).
- Code moves from `run.import_rows` to
  `frappe.get_all("Cashew Import Row", filters={"import_run": run.name}, order_by="row_idx")`;
  row creation becomes bulk inserts of row documents.
- The SPA reads rows with `frappe.client.get_list` on Cashew Import Row, with paging
  (SPA API rule 1 — no custom read endpoint).
- **Row order: `row_idx`** (the existing Int field). Reads use `order_by="row_idx"`;
  `idx` means nothing on a standalone DocType.
- **Row names:** existing rows keep their hash names; new rows also get hash names.
  No `{run}-{row_idx}` naming. (Proposed default; Riz did not object.)
- **Desk: Connections tab (Option A).** One `links` entry in the run's `_dashboard.py`
  opens the filtered Cashew Import Row list. No inline table, no custom button. (Riz.)
- `cashew-row-explorer` loads only through `api.row_explorer_load` (`api.py:681`), so the
  change stays on the server; the Page bundle does not change.

## Open

1. ~~Row order.~~ Resolved: `row_idx`.
2. ~~Desk inline view.~~ Resolved: Connections tab.
3. ~~`cashew-row-explorer`.~~ Resolved: server-side change in `api.row_explorer_load`.
4. **Patch order on live:** the schema change and the `import_run` backfill must run in
   one migrate, before any import runs against the new code. Settle the patch timing
   (`pre_model_sync` vs `post_model_sync`) in the plan.
