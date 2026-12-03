# Transaction Reconciliation (Invoices & Loans)

Review: yes - money calculations (allocation, cross-currency rate, exchange difference) and new whitelisted methods

## Brief

A Cashew row often pays an ERP document that is already open: a customer payment for an open
Sales Invoice, a supplier payment for an open Purchase Invoice, or a loan repayment for an
earlier Loan Receivable / Loan Payable Journal Entry. Today the importer posts such a row to
the income or expense account, so the invoice stays open in AR/AP Aging and the income is
counted twice. With this feature the operator links the row to the documents it pays, in SPA
Run Detail, before the run posts. The run then posts one Journal Entry with a reference line
per document, and ERPNext drops each document's outstanding amount.

User: Riz, the operator who reviews and posts each import run in the Cashew SPA (`/cashew`).
No new role.

Depends on: **f015** (Cashew Import Row as a standalone DocType, stage build). f008 puts a
child table on the row, so f015 must be done and on live first. **f017** (SPA redesign, stage
build) changes the same Run Detail workbench files; the f008 SPA part builds after f017.

1. On an Income row with a Customer, the row action **Allocate** opens a dialog that lists the
   open Sales Invoices of that customer in the run's company, with outstanding amount and
   currency.
2. Allocate the full row amount to one invoice and post the run: the invoice shows
   outstanding 0 and status Paid, and AR Aging no longer lists it. The Journal Entry has
   `Dr bank` and `Cr Debtors (party) ref SINV-xxx`, and no income line.
3. Split: a row of 550 allocated 300 to SINV-001 and 200 to SINV-002 posts one Journal Entry
   with two reference lines and one line of 50 with no reference. Both invoices drop by
   their amounts, and the 50 shows as an unallocated advance for the party in Payment
   Reconciliation.
4. The same works for an Expense row with a Supplier against open Purchase Invoices
   (AP Aging clears).
5. A loan repayment row (Loan Receivable with income, or Loan Payable with expense) lists
   the open loan Journal Entries of its party. After the post, the General Ledger shows
   the repayment line with a reference to the original loan Journal Entry, and the
   Accounts Receivable / Payable report shows no open loan balance for the party.
6. Cross-currency: a row whose bank currency differs from the invoice currency posts. The
   invoice outstanding drops to 0 in the invoice currency, and the exchange difference
   posts in the same Journal Entry to the company's Exchange Gain/Loss account.
7. The dialog refuses an allocation above a document's outstanding amount, and a total above
   the row amount, with a message that names the limit.
8. A row with no allocation posts as today.
9. Revert of a posted run cancels its Journal Entries, and each invoice and loan returns to
   its outstanding amount before the run.
10. A change of party on a row clears its allocations, with a message.
11. Re-import of an edited Cashew transaction whose earlier Journal Entry carries allocations:
    the row gets the error `RESYNC_ALLOCATED`, which names the earlier Journal Entry and says
    to revert that run first. (Riz, 2026-12-03.)
12. Allocations can change only while the run is in a status that allows row fixes (Draft,
    Parsed, Validated, Failed, Cancelled, Revert-Failed). In other statuses the dialog is
    read-only.
13. A document paid elsewhere between the pick and the post: that row fails with the ERPNext
    message, and the other rows post.

## Data

```
[Cashew Import Run] <--import_run-- [Cashew Import Row] --allocations--> [Cashew Row Allocation]
                                                                               |
                                                     reference_type + reference_name (Dynamic Link)
                                                                               v
                                          [Sales Invoice] | [Purchase Invoice] | [Journal Entry]
```

- **Cashew Row Allocation** (new child DocType, `istable`). One line per document that the
  row pays. Owns the operator's pick.
  - `reference_type`: Select (Sales Invoice, Purchase Invoice, Journal Entry).
  - `reference_name`: Dynamic Link on `reference_type`.
  - `allocated_amount`: Currency, in the party account currency.
  - `account_currency`: Link Currency, read only, copied from the document's party account.
- **Cashew Import Row**: new Table field `allocations` (Cashew Row Allocation). The advance
  (row amount minus total allocated) is derived on each read and post. It is not stored, so it
  cannot drift from the lines.
- Which document type a row may allocate to:

  | Row `txn_type`             | Party type | Documents listed                    |
  | -------------------------- | ---------- | ----------------------------------- |
  | Income                     | Customer   | open Sales Invoice                  |
  | Expense                    | Supplier   | open Purchase Invoice               |
  | Loan Receivable, income    | Customer   | open Journal Entry on the loan account |
  | Loan Payable, expense      | Supplier   | open Journal Entry on the loan account |

  Other rows show no **Allocate** action.
- Open documents and their outstanding amounts come from ERPNext's own
  `get_outstanding_reference_documents` (Payment Ledger), the same helper as the Payment
  Entry form. Same company, same party, outstanding > 0.
- One party has one account currency per company (ERPNext refuses a GL entry for a party in a
  second currency, `party.py validate_party_gle_currency`). So all allocations of one row share
  one currency. This settles open point 3 of the proposal.
- No ERPNext doctype changes. The posted Journal Entry keeps `cashew_import_run`,
  `cashew_row_hash` and `cashew_row_idx` as today.

## Flow

Pick, before the post:

```
Run Detail row --Allocate--> dialog --list--> open documents (ERPNext helper)
                                |
                                +--save--> server: run status guard, party and company match,
                                           each line <= outstanding, total <= row amount
                                           --> row.allocations
```

Post of an allocated row (Income example):

```
row (bank 550)
  |
  +--> Dr Bank                                550   (row rate)
  +--> Cr Debtors (party) ref SINV-001        300   (invoice rate, set by ERPNext)
  +--> Cr Debtors (party) ref SINV-002        200   (invoice rate)
  +--> Cr Debtors (party) no ref               50   (advance, today's rate)
  +--> Dr/Cr Exchange Gain/Loss            diff     (only when the base totals differ)
```

Resync screen, before the post:

```
row tagged as resync --> prior JE has a reference line? --yes--> row Error RESYNC_ALLOCATED
                                                        --no---> resync as today
```

- Posting document: a Journal Entry with reference lines, not a Payment Entry. Revert,
  idempotency and drift detection stay as they are. (Riz, proposal.)
- Link before the post, in Run Detail. The ledger is right as soon as the run posts.
  (Riz, proposal.)
- Manual pick only. No auto-match. (Riz, proposal.)
- Excess above the allocations posts to the party's receivable or payable account with no
  reference, as an advance. (Riz, proposal.)
- Rates: a reference line posts at the document's own rate, because ERPNext sets it so
  (`journal_entry.py set_exchange_rate`). The advance line posts at the party currency rate on
  the row date. When the party currency is the bank currency, that rate is the row rate. When
  the party currency is the company currency, the rate is 1. In all other cases the f013
  lookup `_lookup_erp_rate` gives the rate. The base difference goes to `Company.exchange_gain_loss_account`
  in the same Journal Entry. A company with no such account and a difference: the row fails
  with a message that names the missing setting.
- A JE with reference lines does not book the exchange gain or loss by itself (ERPNext books
  it only during reconciliation). That is why the importer adds the line.
- Validation runs at save, again at validate, revalidate and queue time, before any row posts.
  The check subtracts what other unposted rows already hold on the same document, because the
  Payment Ledger does not see them and ERPNext checks no amount on a loan JE reference. ERPNext
  checks invoice outstanding a last time at submit (acceptance item 13).
- The SPA reads the per-row allocation summary (eligible, total, advance) from the server, so the
  client computes no money across currencies.
- Resync refuses an allocated prior posting. The f013 order (post first, cancel after) stays
  for every row. A second JE against the same invoice fails while the old one is live.
  (Riz, 2026-12-03.)
- Allocation writes go through `api.py`, behind the existing row-fix status guard, because the
  row DocPerm is read only (f015).

## Screens

- **SPA Run Detail, row:** eligible rows show an **Allocate** button at the row (a primary row
  action, design rule 7). An allocated row shows a chip, for example "2 docs · advance 50".
  The row drawer lists the allocations.
- **SPA Run Detail, Allocate dialog (new):** header with row amount, party and currency. A
  table of open documents: name, date, outstanding, an amount input per line. Footer:
  total allocated, advance remainder, Save. Read-only when the run status allows no row
  fix. Wireframe: `.fb/features/f008-transaction-reconciliation/wireframes/allocate-dialog.html`.
- **Desk, Cashew Import Row form:** a read-only Allocations table. Standard Frappe table, no
  wireframe.
- **`cashew-row-explorer`:** no change. The SPA owns row-level UX (f010 Decision 7).
