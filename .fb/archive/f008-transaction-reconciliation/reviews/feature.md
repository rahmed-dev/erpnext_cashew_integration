# Feature review

## Round 1 · 2026-12-03 · pass

Reviewed: c001 c002 c003

Scope: plan.md, the three specs, importer/allocation.py, posting.py (`_post_allocated_je`), resync.py
(`_settled_references`), validation.py, cashew_import_row.py `delete_run_rows`, api.py (three new methods,
`row_explorer_set_party`, `row_explorer_revalidate`), the Cashew Row Allocation DocType, and the c003 SPA files.
Lint: pass, current (0 ERROR; the two WARNINGs, allocation.py:277 and :378, reach no actor with harm).
Spec deviations of the build records checked: no `check_run_allocations` (`held_elsewhere` counts the
unposted rows of the same run too; test_second_row_on_the_same_loan_in_one_run_is_invalid shows the
queue-time error), `attach_allocations(rows)` with no run name, posting through `_post_allocated_je`,
the `open_documents_view` helper, the `columns.js` width change. None changes an acceptance item.

Money checks (all by test, on `_Test Company`, INR, with a USD receivable account):
- INR bank 8500, USD invoice at 80, row-date rate 85: the reference line posts 100 USD at 80, the
  Exchange Gain/Loss line credits 500, the invoice outstanding is 0.
- Same row, 60 USD allocated: the advance line posts 40 USD at 85, gain 300 (60 x 5), outstanding 40.
- USD bank 100 at 85 on the USD invoice at 80: gain 500, outstanding 0.
- The run summary for that row: allocated 60, advance 40, currency USD.
- A company with no Exchange Gain / Loss account: `AllocationError` names the setting.
- Supplier side (bank credit, party debit) gives the loss on the debit side by the same sign rule
  (`exchange_difference_line`, allocation.py:514-521); read, not tested.

Permissions: the three new methods check run read or run write before any read or write
(`_load_row_and_run`, api.py; `run_allocation_summary`); `set_row_allocations` also checks the row-fix
status and the posted row. ERPNext's helper checks party read. No `allow_guest`. The one
`ignore_permissions` (allocation.py:391) runs only after the run-write check of its caller.
Guest methods: none.

### R1 · advisory · quality · open
Location: cashew_integration/importer/allocation.py:170-199, 304-309
Problem: the spec's `check_run_allocations` names "the document and the other rows" that hold it. The
build dropped it for `held_elsewhere`, and the text says only "after X held by other unposted rows", so the
operator cannot tell which row or run to change.
Fix: let `held_elsewhere` also return the run and row_idx of the holders (one more select column), and
add them to the text at allocation.py:305.

### R2 · advisory · quality · open
Location: cashew_integration/api.py `set_row_allocations` (api.py:1038-1047)
Problem: a row in `ALLOCATION_INVALID` keeps that code after a valid save of new lines. It reads as Error
in the SPA until the operator runs Revalidate or Validate Import. `row_explorer_set_party` already clears
the code when it clears the lines (api.py:758-766).
Fix: after a successful save, when the row's code is `ALLOCATION_INVALID`, set the row Valid and clear the
code and message, as `row_explorer_set_party` does.

### Callers
- `validate_rows_at_queue_time` (now attaches `_allocations`): api.py validate_import, arm_import,
  queue_run, row_explorer_set_account, importer/worker.py `_process`: signature unchanged; a row with no
  lines skips the check (test_row_without_allocations_posts_the_income_line): still works.
- `post_row` dispatch (`_post_allocated_je` for a row with lines): importer/worker.py:194: still works; a
  row with no lines takes the old route.
- `screen_resyncs` (new `RESYNC_ALLOCATED` refusal before the period check): importer/worker.py:118:
  still works (three resync tests).
- `delete_run_rows` (deletes the lines first): api.py `parse_and_preview`:167,
  cashew_import_run.py `on_trash`:66: still works (test_delete_run_rows_deletes_allocation_lines).
- `row_explorer_set_party` response (new key `allocations_cleared`): BulkPartyModal.vue:45,
  InlinePartyEdit.vue:53 read it with a `|| []` default; ValidationFixModal.vue:155 and
  public/js/cashew_row_explorer.bundle.js:256/348/457 ignore it: still work. ValidationFixModal shows the
  party control only for PARTY_MISSING / LOAN_PARTY_MISSING rows, which have no party and so no lines.
- `row_explorer_revalidate` (adds `validate_row_allocations`): SPA and Desk revalidate callers read
  `revalidated` only: still work.
- Cashew Import Row `allocations` Table: InlineRowDrawer.vue no longer reads `r.allocations` (get_list never
  returned it); the drawer reads `row_open_documents`.

No cross-component problem: c003 reads `eligible`, `count`, `allocated`, `advance`, `currency` from
c002's `run_allocation_summary` and `documents`, `allocations`, `row_amount`, `editable`, `run_status`,
`reason` from `row_open_documents`; each key exists in c001/c002. One writer of the lines
(allocation.py), plus `delete_run_rows` by design (spec DS-3 note).

Acceptance: 1 confirmed (test_row_open_documents_lists_this_customers_invoices_in_the_run_company) ·
2 confirmed (test_full_allocation_pays_the_invoice_and_books_no_income) ·
3 confirmed (test_split_posts_two_reference_lines_and_an_advance, test_set_row_allocations_saves_and_returns_the_advance) ·
4 confirmed (test_expense_row_pays_a_purchase_invoice) ·
5 confirmed for Loan Receivable (test_loan_repayment_references_the_loan_journal_entry); Loan Payable runs the same code, not tested ·
6 confirmed (test_cross_currency_full_allocation_books_the_exchange_gain, test_cross_currency_partial_allocation_posts_advance_at_the_row_date_rate, test_usd_bank_row_on_usd_invoice_books_the_rate_difference, test_missing_exchange_gain_loss_account_names_the_setting) ·
7 confirmed (test_refuses_more_than_the_document_outstanding, test_refuses_a_total_above_the_row_amount, test_refuses_zero_negative_duplicate_and_foreign_documents, test_set_row_allocations_refusal_names_the_limit, the two loan-hold tests) ·
8 confirmed (test_row_without_allocations_posts_the_income_line) ·
9 confirmed at the JE cancel that the f004 revert calls (test_cancel_of_the_posted_entry_restores_the_outstanding) ·
10 confirmed on the server (test_party_change_clears_allocations_and_reports_the_rows, test_same_party_keeps_allocations); the toast is for the manual test ·
11 confirmed (test_resync_refuses_a_prior_entry_that_pays_documents, test_resync_refuses_an_advance_reconciled_later, test_resync_of_an_entry_with_no_reference_still_supersedes) ·
12 confirmed on the server (test_set_row_allocations_refuses_a_run_status_without_row_fixes, test_set_row_allocations_refuses_a_posted_row); the read-only dialog is for the manual test ·
13 confirmed at `post_row` (test_invoice_paid_elsewhere_fails_that_row_only); the worker loop that continues is unchanged code.

Tests: written 40 · passed 40 · failed 0 · gaps: item 5 Loan Payable direction; the SPA side of items 1, 3, 7, 10, 12 (no SPA suite; manual test)
- cashew_integration/tests/test_allocation.py (24 tests; holds the c001 resync and discard tests, because tests/test_resync.py and the other baseline modules fail on base commit 9294706 with the Price List "Standard Buying" error)
- cashew_integration/tests/test_allocation_api.py (16 tests, incl. a refusal test for row_open_documents, set_row_allocations, run_allocation_summary; the set_party and revalidate tests mock `frappe.db.commit` and the realtime emit)
Outside the feature: importer/resync.py:357 `_period_closed` filters Period Closing Voucher on `posting_date`, a column ERPNext v16 does not have (it has transaction_date, period_start_date, period_end_date): OperationalError 1054 whenever a resync reaches the period check (code of 297f1d1, not changed by f008; the test mocks it).
