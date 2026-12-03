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
- **Splits: yes.** One row can pay part of one document, or two or more documents.
  (Riz, 2026-12-03: "there can be cases".)
- **Allocations: a child table on Cashew Import Row** (reference_type, reference_name,
  allocated_amount). This needs **f015** first, which makes Cashew Import Row a standalone
  DocType (Frappe has no nested child tables). Riz first chose a standalone allocation
  DocType (B2), then agreed to the child table once f015 was decided. (Riz.)
- **Excess: advance.** When the row amount exceeds the total allocated, the rest posts to
  Debtors/Creditors for the same party with no reference (an unallocated advance, to
  match later in Payment Reconciliation). (Riz.)
- **Currency: cross-currency in scope.** Riz's invoices do go cross-currency. The JE line
  posts in the party account currency with an exchange rate; the gain or loss goes to the
  exchange gain/loss account. Reuse the f013 rate lookup. This is the largest cost of the
  feature. (Riz.)
- f002 Automated Sync is **cancelled** (Riz, 2026-12-03); the current SQL import is enough.

JE shape for a split with an advance (same currency example):

```
Dr  Bank                              550
    Cr  Debtors (DIDO) ref SINV-001   300
    Cr  Debtors (DIDO) ref SINV-002   200
    Cr  Debtors (DIDO) no ref          50   <-- advance
```

## Open

1. ~~**Partial payments / splits.**~~ Resolved: splits allowed, child table on the row.
2. ~~**Row amount > outstanding.**~~ Resolved: excess posts as an advance.
3. ~~**Currency.**~~ Resolved: cross-currency in scope. Still to settle in the plan: the
   rate source (f013 `_lookup_erp_rate` searches backwards only), and an allocation whose
   document currency differs from another allocation on the same row.
4. ~~**f006 first.**~~ Resolved 2026-12-03: f006 closed as done, unreviewed. The f006
   party and loan code is unreviewed; the f008 build must not assume it is correct.
5. **Out of this feature, raised in the same session:** a bug-fix batch (Riz to list the
   bugs) and an SPA UI/UX improvement pass (Riz to list pain points). Plan each one as
   its own feature.
6. ~~**`.fb/` layout.**~~ Resolved 2026-12-03: `.fb/` migrated to layout 5.
7. **Build order.** f015 (Import Row as standalone DocType) must be built and on live
   before f008 builds.
