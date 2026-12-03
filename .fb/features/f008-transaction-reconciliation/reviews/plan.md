# Plan validation — f008 — 2026-12-03

Result: FAIL

## Findings

1. FAIL premises: c001 Platform premises line 126 says that ERPNext refuses a JE reference above
   the outstanding at submit. This is true only for Sales Invoice and Purchase Invoice
   (`erpnext/accounts/doctype/journal_entry/journal_entry.py:927`, `validate_invoices`). For a
   reference to a Journal Entry, ERPNext runs only `validate_against_jv` (journal_entry.py:715-770).
   That check confirms that the loan JE has an unmatched line. It does not check the amount.
   c001 `check_allocations` (Functions lines 52-55) checks each row alone against the Payment
   Ledger, and the Payment Ledger does not count allocations on other rows that are not posted
   yet. So two rows (in one run, or in two runs) can each allocate the full outstanding of one
   loan JE. Both rows validate and both post, the loan JE is over-settled, and its balance goes
   negative. This breaks items 5 and 13 for loans. Fix in c001:
   - `check_allocations` subtracts the allocations that other unposted rows hold on the same
     document. Use one query on Cashew Row Allocation, joined to Cashew Import Row where
     `posted_docname` is not set.
   - The queue-time check adds up the allocations per document across all rows of the run.
   - Restate premise 5: journal_entry.py:927 for SI and PI, and :715 for a JE reference, which
     has no amount check.
   - Add a test to c001 Tests: two rows, one loan JE.

2. FAIL DS-2 (validation path): plan Flow line 141 and c001 Errors line 113 say that the
   allocation check runs at validate, revalidate and queue time. But c001 Functions lines 81-82
   check only rows that carry `_allocations`, and only `worker._process` sets that key (line 86).
   - `validate_import` (api.py:211, 278), `arm_import` (api.py:388, 392), `queue_run`
     (api.py:471, 475) and `row_explorer_set_account` (api.py:822, 833) build their rows with
     `row_to_dict`. `row_to_dict` holds no Table field (`get_fieldnames_with_value`,
     cashew_import_row.py:54-58).
   - `row_explorer_revalidate` (api.py:871) never calls `_validate_single_row`.

   So the error gate in `queue_run` never sees a bad allocation. The row fails in the middle of
   the run, after other rows have committed. validation.py:96-101 warns against exactly this
   kind of half-posted run. Also, line 86 as written calls `load_run_allocations` once for each
   row. Fix in c001:
   - Add `attach_allocations(rows)` to `importer/allocation.py`, with one query per call.
   - Call it at the top of `validate_rows_at_queue_time` (validation.py:68). Every path above,
     and the worker, goes through that function. Remove the separate load in the worker.
   - For revalidate, either call `check_allocations` in `row_explorer_revalidate` (c002), or
     remove "revalidate" from plan line 141 and from c001 line 113.

3. FAIL data (resync): plan Flow lines 121-122 refuse a resync when the prior JE has a reference
   line. c001 Functions lines 83-85 check something narrower: only whether the prior row has
   Cashew Row Allocation lines. The user can later reconcile the advance line in Payment
   Reconciliation. ERPNext then adds a reference row to the submitted JE
   (`erpnext/accounts/utils.py:694-717`, `update_reference_in_journal_entry`), but no allocation
   line is created. A resync of that row posts the new JE and cancels the old one, so the
   reconciled invoice opens again. Fix in c001:
   - Test the prior JE itself, as the plan states:
     `frappe.db.exists("Journal Entry Account", {"parent": docname, "reference_name": ["is", "set"]})`.
   - Add the reconciled-advance case to `tests/test_resync.py`.

4. FAIL specs (Screens): c003 Screens lines 72-73, plan Screens line 152 and the drawer
   (c003 line 83) show the advance ("2 docs · advance 50"). The advance needs the row amount in
   the party currency, which is c001 `row_amount_in_party_currency` and uses `_lookup_erp_rate`
   for a third currency. The c003 read (Functions lines 27-31) gives only `allocated_amount`,
   which is in the party currency, and the row's `raw_amount`, which is in the bank currency.
   For a cross-currency row (item 6), the client can only subtract one currency from another,
   so it shows a wrong money figure. Also, the client `isAllocatable` is written twice
   (RowsTable, RowCard) and copies c001 `ELIGIBLE`. That is a DS-2 copy. Fix:
   - c002 adds one GET aggregate endpoint, `run_allocation_summary(run_name)` (CLAUDE.md SPA
     rule 4). For each row it returns `eligible`, the line count, the total, the advance and the
     currency, all from `importer/allocation.py`.
   - c003 `useRun.js` uses this endpoint in place of the chunked `frappe.client.get_list`, and
     drops `isAllocatable`.

5. note Frappe practice 15: c002 line 22, `row_open_documents` only reads. Use
   `@frappe.whitelist(methods=["GET"])` (frappe/__init__.py:454).

6. note Frappe practice 18: c002 `set_row_allocations` takes a list with no cap. Refuse a list
   with more lines than the row has open documents, or more than a fixed cap
   (frappe/desk/reportview.py:797).

7. note premises: these premise lines have no proof yet. Add the proof given for each:
   - c001 line 127: journal_entry.py:715-770. A JE reference is allowed when an Asset account
     is credited or a Liability account is debited, which fits both loan directions.
   - c002 line 63: frappe/handler.py:112 and frappe/__init__.py:465.
   - c003 line 64: frappe/client.py:52.

8. note ERPNext: give the advance line `is_advance: "Yes"` in c001 `build_allocated_lines`.
   journal_entry.py:684-696 warns on an unreferenced party credit (or debit) that is not marked
   as an advance, and the invoice's Get Advances lists only lines marked `Yes`.

9. note Frappe practice 20: the item 6 test in c001 (USD invoice, PKR bank) must create its
   Currency Exchange records first. Otherwise `_lookup_erp_rate` falls back to online providers
   (mapping.py:270), and ERPNext `get_exchange_rate` can also call the network.

10. note DS-3:
    - c001 lines 33-34 call `allocation.py` the only writer of the lines, but `delete_run_rows`
      deletes them too. That is acceptable for the owner of the row; say so in c001.
    - In c002 lines 28-29, the API merges allocated documents into the open list. That is
      logic in the API file. Move it into `allocation.list_open_documents`.
    - The party-change clear in c002 `row_explorer_set_party` loads the lines once per call,
      not one `exists` per row (Frappe practice 9).

11. note Frappe-native: Payment Entry is ERPNext's standard document for paying an invoice. The
    plan posts a Journal Entry instead, and Riz recorded that decision (plan Flow line 125,
    proposal). The importer's own exchange-difference line follows from that decision.
    Accepted as planned.

12. note placement: the c001 Layout line cites precedent, not a written rule. `importer/` is
    where this app keeps its engines (budgets, mapping, resync, reconcile), so
    `importer/allocation.py` passes under app-layout "An app's own layout", point 3.

## Design standard

DS-1  pass: allocation.py writes only this app's row and allocation doctypes; dependencies run c001 -> c002 -> c003.
DS-2  finding: #2 (one place attaches allocations), #4 (client copy of ELIGIBLE).
DS-3  pass, with note #10.
DS-4  not applicable: ERPNext is on the same site; FX lookup is existing f013 code.
DS-5  pass: no bulk destructive job; a clear touches only the edited rows.
DS-6  not applicable: no new vendor.
DS-7  not applicable: internal SPA payloads only, no signed or hashed format.
DS-8  pass: each check_allocations refusal and the unchanged JE lines of item 8 have a test.
DS-9  pass: one allocation query per run; ERPNext helper once per allocated row.
DS-10 pass: JE not PE, link before post, manual pick and resync refusal are recorded decisions.

## Checks
coverage PASS · data 1 FAIL · order PASS · specs 1 FAIL · DS-1..DS-10 1 FAIL, 1 note · native PASS, 4 notes · premises 1 FAIL, 1 note · placement PASS · split PASS · review PASS · generic PASS
