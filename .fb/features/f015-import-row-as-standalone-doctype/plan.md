# Import Row as Standalone DocType

Review: yes - a patch migrates live rows, a new DocPerm set, raw SQL in idempotency and resync

## Brief

Cashew Import Row stops being a child table of Cashew Import Run and becomes a standalone
DocType that links to its run. This is a data-model fix with no new behaviour: every import,
validate, post, revert, resync and row fix works as before. It also opens the way for f008,
which puts invoice allocations as a child table on the row (Frappe has no nested child
tables). Riz is the only user, through the Cashew SPA and Desk.

1. After `bench migrate` on a site with existing runs, every old run still shows all its
   rows, in the same order, with the same values, in SPA Run Detail.
2. The Cashew Import Row list in Desk (`/app/cashew-import-row`) opens, and a filter on
   **Import Run** shows the rows of that run only.
3. The Cashew Import Run form in Desk shows a **Connections** tab with the count of its rows;
   a click opens the row list filtered to that run. The form has no row table any more.
4. A new SQLite or CSV import parses, validates and posts as before, and its rows appear in
   the row list with **Import Run** set.
5. Revert of a completed run cancels its Journal Entries and marks its rows as before.
6. Discard (delete) of a draft or parsed run deletes the run and all its rows; no row is
   left with an **Import Run** that does not exist.
7. A row fix in Run Detail (party, account, bulk party, revalidate) saves and shows at once,
   as before; the same fix in `cashew-row-explorer` works as before.
8. A second import of the same export finds the earlier postings (idempotency and resync)
   as before.
9. A user without System Manager or Accountant cannot open the row list. A user with
   either role opens a row in Desk read-only: no field is editable, and no New or Delete
   button shows. Row fixes go through Run Detail or `cashew-row-explorer`.

## Data

```
[Cashew Import Run]  (unchanged, minus the Table field)
        ^
        | import_run  (Link, reqd, indexed, standard filter)
        |
[Cashew Import Row]  (istable 1 --> 0; same table tabCashew Import Row, same names)
```

- **Cashew Import Row** owns every row fact, as today (45 fields, unchanged). Changes:
  - `istable: 0`. Naming stays hash. Existing rows keep their names.
  - New field `import_run` (Link to Cashew Import Run, reqd, `search_index`,
    `in_standard_filter`, `in_list_view`, read only), first field of the form.
  - Order of rows in a run: the existing `row_idx` (Int). `idx` is not used.
  - DocPerm: the run's roles, System Manager and Accountant, with read / report / export
    only. Every row write goes through `api.py` behind the run status guard, so a REST
    write on a row cannot skip that guard. This removes the old Desk grid edit of rows.
    (Riz, 2026-12-03.)
- **Cashew Import Run**: the Table field `import_rows` is removed. New
  `cashew_import_run_dashboard.py` with one `links` entry (Cashew Import Row by
  `import_run`) for the Connections tab.
- No ERPNext doctype changes. Journal Entry and the other posted documents link back with
  `cashew_import_run` + `cashew_row_hash`, not with the row name.

## Flow

Migrate on a site with existing runs:

```
bench migrate
  |
  +--> model sync: Cashew Import Row istable=0, column import_run added
  |    (the old parent / parentfield / parenttype columns stay: Frappe never drops them)
  |
  +--> post_model_sync patch: UPDATE tabCashew Import Row SET import_run = parent
       WHERE import_run IS NULL   (skips when the parent column does not exist)
```

Reads and writes in the code:

```
before: run.import_rows                     after: frappe.get_all("Cashew Import Row",
        filters={"parent": run}                    filters={"import_run": run},
        run.append + run.save()                    order_by="row_idx")
                                                   one insert() per row document
```

Delete of a run:

```
delete run --> on_trash: status guard (unchanged) --> delete its rows --> link check passes
```

- Patch in `post_model_sync`: the `import_run` column must exist first. The `parent` column
  survives the model sync, so the data is still there to copy.
- The 3 old patches and 2 scripts move to `import_run` so that no code reads `parent` any
  more. The patches already ran on every site and do not run again; the edit keeps them
  correct if one is ever re-run by hand.
- Rows are created with one `insert(ignore_permissions=True)` per row, after the run
  permission check. The old child-table save ran Frappe's field checks and link checks on
  each row; `insert()` runs the same checks, so parse validates as before.
- The write endpoints keep their run permission check at entry. The new row DocPerm
  guards the direct reads only.
- The SPA loads all rows of a run in one `frappe.client.get_list` call (no page limit),
  because the workbench filters, counts and bulk selects work on the full list. Server
  paging is a behaviour change: f017.

## Screens

- **Desk, Cashew Import Run form:** the rows table goes away; a Connections tab shows
  "Cashew Import Row" with a count. No wireframe: a standard Frappe tab.
- **Desk, Cashew Import Row list:** new standard list view, filter on Import Run. The row
  form is read-only.
- **SPA Run Detail:** no visible change. The rows come from a second call.
- **`cashew-row-explorer`:** no visible change.
