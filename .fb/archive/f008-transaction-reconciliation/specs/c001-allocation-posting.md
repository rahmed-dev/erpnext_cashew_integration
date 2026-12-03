# c001 allocation-posting

Covers: 2, 3, 4, 5, 6, 7, 8, 9, 11, 13
Change: extend
After: none

## Outcome

A Cashew Import Row can carry allocation lines (Cashew Row Allocation), each naming one open
Sales Invoice, Purchase Invoice or loan Journal Entry and the amount the row pays on it. One
engine module lists the open documents of a row, checks allocations, writes them and clears
them. The posting engine turns an allocated row into one Journal Entry with a reference line
per document, an advance line for the rest, and an exchange difference line when the base
totals differ. A re-import that would supersede an allocated posting is refused with
`RESYNC_ALLOCATED`.

## Files

- cashew_integration/cashew_integration/doctype/cashew_row_allocation/cashew_row_allocation.json: the child DocType (new)
- cashew_integration/cashew_integration/doctype/cashew_row_allocation/cashew_row_allocation.py: empty controller class (new)
- cashew_integration/cashew_integration/doctype/cashew_row_allocation/__init__.py (new)
- cashew_integration/cashew_integration/doctype/cashew_import_row/cashew_import_row.json: Table field `allocations` (extend)
- cashew_integration/cashew_integration/doctype/cashew_import_row/cashew_import_row.py: `delete_run_rows` also deletes allocation lines (extend)
- cashew_integration/importer/allocation.py: the allocation engine (new, engine: Cashew Import Row, Cashew Row Allocation)
- cashew_integration/importer/posting.py: allocated JE lines in `_post_journal_entry` and `_post_loan_je` (extend)
- cashew_integration/importer/validation.py: allocation check in the per-row validation (extend)
- cashew_integration/importer/resync.py: `RESYNC_ALLOCATED` refusal in `screen_resyncs` (extend)
- Layout: the app keeps its import engines in `cashew_integration/importer/` (existing layout, f001 onward); `allocation.py` follows it.

## Functions

All in `importer/allocation.py` unless named otherwise. This module is the only writer of
`Cashew Import Row.allocations` (DS-2, DS-3).

- `ELIGIBLE: dict` — the eligibility table of `plan.md` Data: `(txn_type, income_flag) -> (party_type, reference_type)`.
  Income -> (Customer, Sales Invoice); Expense -> (Supplier, Purchase Invoice);
  (Loan Receivable, "true") -> (Customer, Journal Entry); (Loan Payable, "false") -> (Supplier, Journal Entry).
- `eligibility(row: dict) -> tuple[str, str] | None`: `(party_type, reference_type)` when the row's
  `txn_type`, `income_flag` and `resolved_party_type` match `ELIGIBLE` and `resolved_party` is set; else None.
- `party_account(row: dict, company: str) -> str`: for invoices `erpnext.accounts.party.get_party_account(party_type, party, company)`;
  for loans the row's `resolved_account` (the loan account).
- `list_open_documents(row: dict, company: str) -> list[dict]`: calls ERPNext
  `payment_entry.get_outstanding_reference_documents` with `party_type`, `party`, `party_account`,
  `company`, `get_outstanding_invoices=True`; keeps the entries whose `voucher_type` equals the
  row's `reference_type`. Each entry: `reference_type`, `reference_name`, `posting_date`, `due_date`,
  `outstanding`, `held` (`held_elsewhere` for this row), `available` (`outstanding - held`),
  `currency`, `exchange_rate` (the document rate as ERPNext reports it). A document already
  allocated on this row stays in the list.
- `held_elsewhere(docs: list[tuple[str, str]], exclude_row: str | None) -> dict[tuple, float]`: one query
  on Cashew Row Allocation joined to Cashew Import Row, where the row has no `posted_docname` and the row
  is not `exclude_row`: the sum of `allocated_amount` per `(reference_type, reference_name)`. The Payment
  Ledger does not count these unposted holds, and ERPNext checks no amount on a JE reference.
- `row_amount_in_party_currency(row: dict, party_currency: str, company: str) -> float`: P == source currency:
  `abs(raw_amount)`; P == company currency: `base_amount`; else `base_amount / advance_rate(...)`. Rounded to the currency precision.
- `advance_rate(row: dict, party_currency: str, company: str) -> float`: P == source: row `exchange_rate`;
  P == company: 1; else `mapping._lookup_erp_rate(P, company_currency, txn_date)`; None -> raises `AllocationError`.
- `check_allocations(row: dict, lines: list[dict], company: str) -> list[str]`: returns error texts, empty when valid:
  row not eligible; a line with amount <= 0; the same document twice; a document not in `list_open_documents`
  (not submitted, other company, other party, or fully paid); a line above the document's `available`
  amount (outstanding minus `held_elsewhere`); total above `row_amount_in_party_currency`. Each text names the document and the limit.
- `set_row_allocations(row_name: str, lines: list[dict]) -> dict`: loads the row, runs `check_allocations`,
  throws `frappe.ValidationError` with all texts on failure, else replaces the child lines
  (`account_currency` filled from the open-document entry) and saves the row with `ignore_permissions`
  (the caller checks run write). Returns `{"allocations": [...], "advance": float}`.
- `clear_row_allocations(row_name: str) -> int`: deletes the row's lines; returns the count.
- `attach_allocations(rows: list[dict], run_name: str) -> None`: one `frappe.get_all` on Cashew Row
  Allocation with `parent` in the run's row names; sets `row["_allocations"]` on every row dict (`[]` when
  none), matched by `import_run` + `row_idx`.
- `check_run_allocations(rows: list[dict], company: str) -> None`: adds the allocations per document across
  all unposted rows of the run, plus `held_elsewhere` outside the run; each row whose document total passes
  the outstanding gets `ALLOCATION_INVALID` naming the document and the other rows.
- `run_allocation_summary(run_name: str, company: str) -> dict[str, dict]`: per row name: `eligible` (bool),
  `count`, `allocated`, `advance`, `currency` (party currency). Uses `eligibility` and
  `row_amount_in_party_currency`, so the SPA never computes money or eligibility.
- `build_allocated_lines(row: dict, company: str, cash_side: str) -> list[dict]`: the party lines for the JE:
  one reference line per allocation (account = `party_account`, `party_type`, `party`,
  `reference_type`, `reference_name`, amount in P, `exchange_rate` = the document rate:
  SI/PI `conversion_rate` when P != company currency else 1; loan JE: the `exchange_rate` of the
  referenced JE's line on that account and party), plus one advance line with no reference when
  `row_amount_in_party_currency - total > 0` at precision (rate = `advance_rate`, `is_advance: "Yes"`). `cash_side` is
  "debit" or "credit" for the bank line; party lines take the other side.
- `exchange_difference_line(lines: list[dict], company: str) -> dict | None`: sums base debit and base
  credit of all lines (`amount * exchange_rate`, rounded at company precision); a non-zero difference
  returns one line on `Company.exchange_gain_loss_account`, company currency, rate 1, on the side that
  balances. No account set and a difference: raises `AllocationError` with
  "Set Exchange Gain / Loss Account on Company {company}".
- `class AllocationError(frappe.ValidationError)`.
- posting.py `_post_journal_entry`: when `row["_allocations"]` is non-empty, the income/expense line is
  replaced by `build_allocated_lines(...)`; the bank line stays; `exchange_difference_line` is appended;
  `multi_currency` is 1 when any line currency differs from company currency.
- posting.py `_post_loan_je`: when `row["_allocations"]` is non-empty, the single loan line is replaced by
  `build_allocated_lines(...)` (party account = loan account); the rest as above.
- validation.py `validate_rows_at_queue_time`: first calls `attach_allocations(rows, run_name)`. Every path
  goes through it: `validate_import`, `arm_import`, `queue_run`, `row_explorer_set_account` and the worker.
  `_validate_single_row` then runs `check_allocations` on a row with `_allocations`; on errors
  `_error(row, "ALLOCATION_INVALID", "; ".join(texts))`. After the per-row pass, `check_run_allocations(rows, company)`.
  The run name and company come from the rows (`import_run`) and the run; fb-build adds the parameter if the
  function has none.
- resync.py `screen_resyncs`: after the live-prior check, a prior JE that has any reference line
  (`frappe.db.exists("Journal Entry Account", {"parent": docname, "reference_name": ["is", "set"]})`) is
  refused. This covers allocations and an advance reconciled later in Payment Reconciliation, which adds a
  reference row to the JE but no allocation line. Refusal:
  `_refuse_pair(rows, row, "RESYNC_ALLOCATED", "{doctype} {docname} pays {docs}. Revert run {run} first, then import again.")`.
- worker.py `_process`: no separate load; `validate_rows_at_queue_time` attaches `_allocations` before the post loop.
- cashew_import_row.py `delete_run_rows`: deletes Cashew Row Allocation lines whose `parent` is a row of the run, before the rows.
  This is the second writer of the lines, by design: the row owner deletes its children with the row (DS-3).

## Data

- **Cashew Row Allocation** (new, `istable: 1`, module Cashew Integration, naming hash):
  - `reference_type`: Select, `Sales Invoice\nPurchase Invoice\nJournal Entry`, reqd, in list view.
  - `reference_name`: Dynamic Link (options `reference_type`), reqd, in list view.
  - `allocated_amount`: Currency (options `account_currency`), reqd, in list view.
  - `account_currency`: Link Currency, read only.
- **Cashew Import Row**: new field `allocations`, Table (Cashew Row Allocation), read only, in a new
  section "Allocations" after the party fields. The row DocPerm stays read only (f015).
- Advance: derived, never stored.

## Hooks

none

## Permissions

No whitelisted method in this component. `set_row_allocations` and `clear_row_allocations` save with
`ignore_permissions`; their only callers are c002 endpoints, which check run write first. The child
DocType has no DocPerm of its own (child of Cashew Import Row).

## Errors

- `check_allocations` texts reach the user through c002 (save) or as row error `ALLOCATION_INVALID`
  (validate, revalidate, queue time).
- At submit ERPNext checks the outstanding again. A failure raises inside `post_row`; the worker marks
  that row Failed with the ERPNext message and continues with the next row (existing loop, item 13).
- `AllocationError` (missing rate, missing exchange gain/loss account) fails the row the same way.
- Revert is unchanged: f004 cancels the JE, ERPNext restores the outstanding (item 9).
- Idempotency unchanged: the JE keeps `cashew_import_run`, `cashew_row_hash`, `cashew_row_idx`.

## Platform premises

- ERPNext sets the reference line rate of a JE to the invoice `conversion_rate`: erpnext/accounts/doctype/journal_entry/journal_entry.py:1038.
- A JE with reference lines books no exchange gain/loss by itself; only reconciliation args trigger it: erpnext/controllers/accounts_controller.py:2053.
- Open documents and outstanding come from the Payment Ledger through `get_outstanding_reference_documents`: erpnext/accounts/doctype/payment_entry/payment_entry.py:2493; it checks party read permission itself (line 2502).
- One party, one account currency per company: erpnext/accounts/party.py:635 `validate_party_gle_currency`.
- ERPNext refuses a JE reference above the outstanding at submit for Sales and Purchase Invoices only: journal_entry.py:927 `validate_invoices`. A JE reference gets no amount check (journal_entry.py:715), so `held_elsewhere` and `check_run_allocations` guard loans.
- A JE may reference another JE on the same party account when an Asset account is credited or a Liability account is debited, which fits both loan directions: journal_entry.py:715-770 `validate_against_jv`.
- Payment Reconciliation adds a reference row to a submitted JE: erpnext/accounts/utils.py:694-717 `update_reference_in_journal_entry`.
- An unreferenced party line not marked `is_advance` gets a warning, and Get Advances lists only `Yes` lines: journal_entry.py:684-696.

## Screens

none

## Impact

### Touch points

| Consumer | Where | Breaks if |
|---|---|---|
| worker posting loop | importer/worker.py `_process` (not edited) | `_allocations` missing on a row dict (default `[]` keeps old path) |
| `_post_journal_entry`, `_post_loan_je` | importer/posting.py | a row without allocations posts differently (must be byte-identical lines) |
| `post_transfer_pair`, external transfer, adjustment | importer/posting.py | none: not changed |
| validate_import, arm_import, queue_run, row_explorer_set_account, worker | api.py, importer/validation.py `validate_rows_at_queue_time` | `ALLOCATION_INVALID` blocks a row with no allocations |
| `screen_resyncs` | importer/resync.py | a non-allocated resync is refused |
| `delete_run_rows` (discard, re-parse) | doctype/cashew_import_row/cashew_import_row.py | allocation lines left orphaned |
| revert worker | importer/worker.py `_revert` | none: cancels the JE as before |
| drift sweep | importer/reconcile.py | none: reads `posted_docname` only |

### Frappe blast radius

- Server: no new doc_events; controllers of the new child DocType empty; no scheduled job; no report.
- Client: Desk Cashew Import Row form shows the read-only table; no client script.
- Metadata: new DocType JSON; no custom field, no property setter, no fixture.
- Data: existing rows get an empty `allocations` table; no backfill.
- Tests: tests/test_integration.py, tests/test_resync.py, tests/test_import_row_standalone.py cover the touched paths.

### Migration

Schema only (new child DocType, new Table field). No patch.

### Reversibility

reversible

### Not changing

Transfer, external transfer and adjustment routes; idempotency; the drift sweep; `cashew-row-explorer`;
Payment Entry; the Sales Invoice / Purchase Invoice / Journal Entry doctypes.

## Tests

- tests/test_allocation.py (new): item 2 (full allocation, invoice Paid), item 3 (split with advance, JE
  line shape and Payment Reconciliation unallocated amount), item 4 (Purchase Invoice), item 5 (loan JE
  reference), item 6 (USD invoice, PKR bank: invoice outstanding 0, gain/loss line amount), item 7
  (each `check_allocations` refusal), two rows allocating the full outstanding of one loan JE (the second
  row gets `ALLOCATION_INVALID`, in one run and across two runs), `run_allocation_summary` amounts for a
  cross-currency row, item 8 (row without allocations: JE lines unchanged), item 9
  (revert restores outstanding), item 13 (document paid between pick and post: row Failed, next row posts).
- tests/test_resync.py: item 11 (`RESYNC_ALLOCATED`), the advance reconciled later in Payment
  Reconciliation is also refused, and a JE with no reference line still supersedes.
- The item 6 test creates its Currency Exchange records first, so no rate lookup calls the network.
- tests/test_import_row_standalone.py: discard of a run deletes its allocation lines.
- The missing exchange gain/loss account case fails the row with the named setting.

## Tasks

- [x] Cashew Row Allocation DocType (JSON, controller, `__init__.py`)
- [x] `allocations` Table field and section on Cashew Import Row
- [x] `delete_run_rows` deletes allocation lines
- [x] importer/allocation.py: eligibility, party account, open documents, amounts and rates, `check_allocations`
- [x] importer/allocation.py: `held_elsewhere`, `set_row_allocations`, `clear_row_allocations`
- [x] importer/allocation.py: `attach_allocations`, `check_run_allocations`, `run_allocation_summary`
- [x] importer/allocation.py: `build_allocated_lines`, `exchange_difference_line`
- [x] posting.py: allocated path in `_post_journal_entry` and `_post_loan_je`
- [x] validation.py: `attach_allocations` in `validate_rows_at_queue_time`, `ALLOCATION_INVALID`, run totals
- [x] resync.py: `RESYNC_ALLOCATED`
- [x] bench migrate; post a run on rahmed.dev with one allocated Income row and check the invoice outstanding
