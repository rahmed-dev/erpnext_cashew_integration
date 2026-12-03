# f008 proposal — Transaction Reconciliation (Invoices & Loans)

Source: fb-explore session with Riz, 2026-12-03. This proposal refines the existing
backlog `feature.yaml` of f008. Where the two disagree, this proposal wins.

## Need

A Cashew row often pays an ERP document that is already open. Example: a DIDO Internet
payment arrives in Cashew, and Sales Invoice SINV-xxxx for DIDO is open in ERPNext.
Today the importer posts an Income row as `Dr bank / Cr income account`
(`importer/posting.py` `_post_journal_entry`). The party is on the income line only.
The posting never touches the invoice, so the invoice stays open in AR Aging, and the
income is counted twice: once on the invoice and once on the import.

The same problem applies to three cases:

1. An Income row that pays an open **Sales Invoice** (receivable).
2. An Expense row that pays an open **Purchase Invoice** (payable).
3. A loan repayment row that settles the original **Loan Receivable / Loan Payable JE**.
   Today both loan legs stay open for the party.

## Users

Riz, as the operator who reviews and posts each import run in the Cashew SPA
(`/cashew`, Run Detail). One user; no new role.

## What the app has

- Posting routes in `importer/posting.py`: Journal Entry (income/expense), Transfer JV,
  External Transfer JE, Adjustment JE, Loan Receivable JE, Loan Payable JE.
- Loan JEs already post with `party_type` + `party` on the receivable/payable line
  (`_post_loan_je`). That is the JE shape this feature reuses.
- Party resolution on rows (`resolved_party_type`, `resolved_party`) comes from
  **f006**. Riz closed f006 as done on 2026-12-03 without a review of c001-c009
  (see `.fb/archive/f006-*/legacy-feature.yaml`).
- Revert path (f004) cancels the posted JE. A JE with a reference row cancels the same
  way, and ERPNext restores the invoice outstanding on cancel.
- SPA Run Detail owns the row-level UX (f010 Decision 7). Link pickers must use the
  shared `<LinkField>` (CLAUDE.md SPA rule 2).

## Options

**Posting document**

- A. JE with a reference row: on the Debtors/Creditors line set `party_type`, `party`,
  `reference_type` (Sales Invoice / Purchase Invoice / Journal Entry) and
  `reference_name`. Cost: small — same JE shape as loans, no change to revert or
  idempotency.
- B. Payment Entry against the invoice. Cost: a new posting path, a new revert path and
  a new idempotency check. Cleaner AR report reading, nothing else gained here.

**When the link is made**

- 1. Before posting: the operator picks the document on the row in Run Detail; the run
  then posts the JE with the reference. Cost: a picker on the row plus new fields on
  Cashew Import Row. Ledger is right as soon as the run posts.
- 2. After posting: post to Debtors/Creditors with the party but no reference, then
  reconcile in ERPNext Payment Reconciliation. Cost: little code, but a manual step on
  every run, and AR shows an open invoice plus an unallocated credit until then.

**Matching**

- Manual pick only, or auto-match suggestions (same party + amount + near date).

## Choice

- **Posting: Option A** — JE with a reference row. Not a Payment Entry. (Riz.)
- **Timing: Option 1** — link before posting, in SPA Run Detail. (Riz.)
- **Scope: all three cases** — Sales Invoice from Income, Purchase Invoice from Expense,
  loan settlement from a loan repayment row. (Riz.)
- **Matching: manual pick only.** No auto-match in this feature. (Riz.)
- The picker lists open documents for the row's party (outstanding > 0, same company).
- f002 Automated Sync stays in the backlog; the current SQL import is enough. (Riz.)

## Open

1. **Partial payments.** Can one row pay part of an invoice (row amount < outstanding)?
   Can one row pay two or more invoices (split)? The backlog note defers splits; not
   confirmed with Riz.
2. **Row amount > outstanding.** Block, or post the excess to the party as an advance?
3. **Currency.** Invoice currency different from the wallet currency — the backlog note
   defers cross-currency; not confirmed with Riz.
4. ~~**f006 first.**~~ Resolved 2026-12-03: f006 closed as done, unreviewed. The f006
   party and loan code is unreviewed; the f008 build must not assume it is correct.
5. **Out of this feature, raised in the same session:** a bug-fix batch (Riz to list the
   bugs) and an SPA UI/UX improvement pass (Riz to list pain points). Plan each one as
   its own feature.
6. ~~**`.fb/` layout.**~~ Resolved 2026-12-03: `.fb/` migrated to layout 5.
