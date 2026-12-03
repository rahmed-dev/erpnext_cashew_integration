"""
Row Error Guide — plain-language text for every row validation code.

The importer module that sets a code stays the owner of the code and of its
technical message. This module owns only the text the user reads in the SPA
row fix dialog: what is wrong, what to do, and which control (if any) can fix
the row in place.

Served to the SPA by ``api.get_validation_error_guide``. A test scans the
importer for every row code it sets and fails when a code has no entry here.
"""

# Controls the fix dialog can show for a code.
#   account  - the GL Account picker for this row
#   external - the External Account picker for this row
#   party    - the Customer / Supplier party picker
#   mapping  - no picker; the fix is a mapping in the Unmapped panel
#   none     - no control; the fix is elsewhere, the text says where
CONTROLS = ("account", "external", "party", "mapping", "none")

_VALIDATE_AGAIN = "Then Validate again."

ERROR_GUIDE: dict[str, dict] = {
    # ── parser (the Cashew export itself) ────────────────────────────────────
    "MISSING_DATE": {
        "title": "Date missing",
        "what": "The row in the Cashew export has no date, or a date the importer cannot read.",
        "todo": "Set the date of this transaction in the Cashew app, export again and upload "
                "the new file. " + _VALIDATE_AGAIN,
        "control": "none",
    },
    "MISSING_AMOUNT": {
        "title": "Amount missing",
        "what": "The row in the Cashew export has no amount, an amount that is not a number, "
                "or an amount of zero.",
        "todo": "Fix the amount of this transaction in the Cashew app, export again and upload "
                "the new file. " + _VALIDATE_AGAIN,
        "control": "none",
    },
    "MISSING_CATEGORY": {
        "title": "Category missing",
        "what": "The row in the Cashew export has no category, so the importer cannot tell "
                "where it posts.",
        "todo": "Give this transaction a category in the Cashew app, export again and upload "
                "the new file. " + _VALIDATE_AGAIN,
        "control": "none",
    },
    "INVALID_INCOME_FLAG": {
        "title": "Income flag unreadable",
        "what": "The income column of the Cashew export is not 'true' or 'false', so the "
                "importer cannot tell income from expense.",
        "todo": "Export the file again from the Cashew app without editing it, and upload the "
                "new file. " + _VALIDATE_AGAIN,
        "control": "none",
    },
    "SQL_MASTER_UNRESOLVED": {
        "title": "Wallet or category gone",
        "what": "The Cashew backup has this transaction, but its wallet or category no longer "
                "exists in the backup (it was deleted in Cashew).",
        "todo": "In the Cashew app, move this transaction to a wallet and a category that "
                "exist, take a new backup and upload it. " + _VALIDATE_AGAIN,
        "control": "none",
    },
    # ── mapping ──────────────────────────────────────────────────────────────
    "CASHEW_ACCOUNT_NOT_MAPPED": {
        "title": "Cashew account not mapped",
        "what": "The Cashew account (wallet) of this row has no active Cashew Account Mapping, "
                "so the importer does not know which ERP account it is.",
        "todo": "Map it once in the Unmapped panel; every row with the same account is fixed "
                "with it. " + _VALIDATE_AGAIN,
        "control": "mapping",
    },
    "EXTERNAL_ACCOUNT_NOT_MAPPED": {
        "title": "Transfer partner not mapped",
        "what": "This external transfer names a partner account that has no active Cashew "
                "Account Mapping, so the importer does not know the other side of the transfer.",
        "todo": "Map it once in the Unmapped panel; every row with the same account is fixed "
                "with it. " + _VALIDATE_AGAIN,
        "control": "mapping",
    },
    "MAPPING_NOT_FOUND": {
        "title": "Category not mapped",
        "what": "The category of this row has no Cashew Category Mapping, or the row has no "
                "account to post to.",
        "todo": "Map it once in the Unmapped panel; every row with the same category is fixed "
                "with it. " + _VALIDATE_AGAIN,
        "control": "mapping",
    },
    # ── validation ───────────────────────────────────────────────────────────
    "INVALID_ACCOUNT_TYPE": {
        "title": "Wrong account type",
        "what": "The account of this row does not match the row: an Income row needs an "
                "Income account, and an Expense row needs an Expense account.",
        "todo": "Pick an account of the right type for this row, then Save and check.",
        "control": "account",
    },
    "GROUP_ACCOUNT": {
        "title": "Group account picked",
        "what": "One account of this row is a group account. A group account only holds other "
                "accounts and cannot take a posting.",
        "todo": "Pick a posting (leaf) account for this row, then Save and check. If the group "
                "account comes from the Cashew Account Mapping, change the mapping on Desk "
                "instead.",
        "control": "account",
    },
    "CATEGORY_ACCOUNT_CLASS_MISMATCH": {
        "title": "Category mapped to wrong class",
        "what": "The Cashew Category Mapping of this category points to an account of the wrong "
                "class, for example an Income category mapped to an Expense account.",
        "todo": "Open Desk > Cashew Category Mapping for this category and set an account of "
                "the right class (an Income category needs an Income account). "
                + _VALIDATE_AGAIN,
        "control": "none",
    },
    "PARTY_MISSING": {
        "title": "Party missing",
        "what": "The category of this row needs a customer or a supplier, and the row has none.",
        "todo": "Pick the customer or supplier for this row, then Save and check.",
        "control": "party",
    },
    "LOAN_PARTY_MISSING": {
        "title": "Loan party missing",
        "what": "A loan row always needs a party: a customer for money lent, a supplier for "
                "money borrowed. This row has none.",
        "todo": "Pick the customer or supplier for this loan, then Save and check.",
        "control": "party",
    },
    "EXCHANGE_RATE_MISSING": {
        "title": "Exchange rate missing",
        "what": "This row is in a foreign currency, and no exchange rate to the company "
                "currency was found for its date.",
        "todo": "Add a Currency Exchange record for this currency pair and date on Desk. "
                + _VALIDATE_AGAIN,
        "control": "none",
    },
    "EXCHANGE_RATE_INVALID": {
        "title": "Exchange rate invalid",
        "what": "The exchange rate of this row gives an amount of zero or less in the company "
                "currency.",
        "todo": "Correct the Currency Exchange record for this currency pair and date on Desk. "
                + _VALIDATE_AGAIN,
        "control": "none",
    },
    "TRANSFER_PAIR_INCOMPLETE": {
        "title": "Transfer leg unpaired",
        "what": "This row is one leg of a transfer between two of your accounts, and its "
                "other leg is not in this import.",
        "todo": "Widen the date window of the run so that both legs are in it, or exclude "
                "this row. " + _VALIDATE_AGAIN,
        "control": "none",
    },
    # ── posting ──────────────────────────────────────────────────────────────
    "TRANSFER_JV_IMBALANCE": {
        "title": "Transfer does not balance",
        "what": "The two legs of this transfer differ by more than the rounding tolerance after "
                "conversion to the company currency.",
        "todo": "Correct the exchange rate in Currency Exchange, or raise JV Rounding Tolerance "
                "in Cashew Settings. " + _VALIDATE_AGAIN,
        "control": "none",
    },
    "TRANSFER_RATE_UNAVAILABLE": {
        "title": "Transfer rate unavailable",
        "what": "Both legs of this transfer are in a foreign currency, so the importer cannot "
                "work out a rate from the pair.",
        "todo": "Add a Currency Exchange record for this currency pair and date on Desk. "
                + _VALIDATE_AGAIN,
        "control": "none",
    },
    # ── resync ───────────────────────────────────────────────────────────────
    "RESYNC_PERIOD_CLOSED": {
        "title": "Period closed",
        "what": "This transaction was edited in Cashew, but its date is in a closed accounting "
                "period. The ledger still holds the old figure.",
        "todo": "Reopen the Accounting Period on Desk, or post a manual adjustment for the "
                "difference. " + _VALIDATE_AGAIN,
        "control": "none",
    },
    "RESYNC_ALLOCATED": {
        "title": "Edited payment of an invoice or loan",
        "what": "This transaction was edited in Cashew, but its earlier Journal Entry pays an "
                "invoice or a loan. A new entry would pay the same document a second time.",
        "todo": "Revert the earlier run named in the message below, then import again.",
        "control": "none",
    },
    # ── allocations (f008) ───────────────────────────────────────────────────
    "ALLOCATION_INVALID": {
        "title": "Allocation not valid",
        "what": "This row pays open documents, but an allocation no longer fits: a document is "
                "paid or held by another row, or the total is more than the row amount.",
        "todo": "Open Allocate on this row and change the amounts. " + _VALIDATE_AGAIN,
        "control": "none",
    },
    # ── worker ───────────────────────────────────────────────────────────────
    "POSTING_ERROR": {
        "title": "Posting failed",
        "what": "ERPNext refused the document for this row when the import posted it.",
        "todo": "Read the message below for the reason, fix the cause on Desk. "
                + _VALIDATE_AGAIN,
        "control": "none",
    },
}

FALLBACK: dict = {
    "title": "Row error",
    "what": "The importer could not use this row. The message below gives the reason.",
    "todo": "Read the message, fix the cause, then Validate again.",
    "control": "none",
}


def build_error_guide() -> dict:
    """Return the guide in the shape the SPA reads: ``{codes, fallback}``."""
    return {"codes": ERROR_GUIDE, "fallback": FALLBACK}
