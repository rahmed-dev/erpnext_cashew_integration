# c002 allocation-api

Covers: 1, 3, 7, 10, 12
Change: extend
After: c001

## Outcome

The SPA gets three whitelisted methods: one lists the open documents of a row with the row's
amount in the party currency, one saves the allocation lines of a row, and one gives the
allocation summary of every row of a run. Revalidate checks allocations too. A change of party
on a row clears its allocations and says so in the response.

## Files

- cashew_integration/api.py: `row_open_documents`, `set_row_allocations`, `run_allocation_summary`; `row_explorer_set_party` clears allocations; `row_explorer_revalidate` checks allocations (extend)
- Layout: CLAUDE.md "SPA API discipline" rule 3 and 4: SPA write and aggregate methods live in `cashew_integration/api.py`.

## Functions

The API stays thin (DS-3): check the caller, parse the input, call `importer/allocation.py` (c001).

- `row_open_documents(row_name: str) -> dict`, `@frappe.whitelist(methods=["GET"])`:
  loads the row and its run; `frappe.has_permission("Cashew Import Run", "read", doc=run, throw=True)`.
  Returns `{"eligible": bool, "party_type", "party", "reference_type", "account_currency",
  "row_amount": float, "documents": [...], "allocations": [...], "editable": bool}`.
  `eligible` False (row type or party missing) returns empty `documents` and a `reason` text.
  `editable` = run status in `_ROW_EXPLORER_MUTATION_ALLOWED_STATUSES` and the row is not posted.
  `documents` from `allocation.list_open_documents` as is (it keeps this row's allocated documents).
- `set_row_allocations(row_name: str, allocations: str | list) -> dict`, `@frappe.whitelist(methods=["POST"])`:
  `frappe.has_permission("Cashew Import Run", "write", doc=run, throw=True)`; refuses when the run status
  is not in `_ROW_EXPLORER_MUTATION_ALLOWED_STATUSES` or the row has `posted_docname` (same message style as
  `row_explorer_set_party`). Parses JSON, keeps only `reference_type`, `reference_name`, `allocated_amount`
  per line, refuses more than 100 lines, then calls `allocation.set_row_allocations(row_name, lines)`.
  An empty list clears.
  Returns c001's result.
- `run_allocation_summary(run_name: str) -> dict`, `@frappe.whitelist(methods=["GET"])`: run read
  permission; returns `allocation.run_allocation_summary(run_name, run.company)` (CLAUDE.md SPA rule 4).
- `row_explorer_revalidate` (extend): calls `allocation.attach_allocations` on the revalidated row dicts,
  then `check_allocations` per row and `check_run_allocations`; errors set `ALLOCATION_INVALID` as in c001.
- `row_explorer_set_party` (extend): reads the allocation parents of the changed rows in one query; for each
  changed row whose party or party type differs from the old value and that has lines, calls
  `allocation.clear_row_allocations(row.name)`. The response gets
  `allocations_cleared: list[int]` (row_idx values) so the SPA can say so.

## Data

none (reads and writes go through c001).

## Hooks

none

## Permissions

- `row_open_documents`, `run_allocation_summary`: run read. ERPNext's helper also checks party read (c001 premise).
- `set_row_allocations`: run write, plus the row-fix status guard and the not-posted guard.
- No `allow_guest`. No `ignore_permissions` in this file; c001 saves the row with it after these checks.

## Errors

- A failed `check_allocations` throws `frappe.ValidationError` with every text (item 7); the SPA shows it.
- A wrong status or a posted row throws with the run status in the text (item 12).
- Bad JSON or a missing field throws `frappe.ValidationError`.
- No state outside the row lines changes, so a repeated save gives the same result.

## Platform premises

- `frappe.whitelist(methods=[...])` refuses another HTTP method: frappe/handler.py:112 and frappe/__init__.py:465.

## Screens

none

## Impact

### Touch points

| Consumer | Where | Breaks if |
|---|---|---|
| BulkPartyModal, InlinePartyEdit | frontend workbench | response shape changes in a breaking way (only a new key is added) |
| cashew-row-explorer page | cashew_integration/page/cashew_row_explorer | same: it reads the old keys only |

### Frappe blast radius

- Server: three new whitelisted methods; two extended methods. No doc_events, no job.
- Client: SPA callers in c003.
- Metadata: none.
- Data: allocation lines deleted on party change only.
- Tests: tests/test_import_row_standalone.py covers `row_explorer_set_party`.

### Migration

none

### Reversibility

reversible

### Not changing

The other row-fix methods; `row_explorer_load`; the Desk row explorer.

## Tests

- tests/test_allocation_api.py (new): item 1 (open Sales Invoices of the row's customer, same company
  only), item 7 (refusals reach the caller), item 10 (party change clears and reports `allocations_cleared`),
  item 12 (status guard and posted-row guard), the 100-line cap, `run_allocation_summary` shape,
  revalidate sets `ALLOCATION_INVALID`, and permission: a user without run write gets
  `frappe.PermissionError` on save; without run read on the list.

## Tasks

- [x] `row_open_documents`
- [x] `set_row_allocations`
- [x] `run_allocation_summary`
- [x] `row_explorer_revalidate` checks allocations
- [x] `row_explorer_set_party` clears allocations and reports them
- [x] call both methods on rahmed.dev as Administrator and as a user without the run roles
