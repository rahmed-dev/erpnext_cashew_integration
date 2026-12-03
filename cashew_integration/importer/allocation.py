"""
f008 — Allocation engine: a Cashew row that pays open ERP documents.

An allocation line (Cashew Row Allocation, a child of Cashew Import Row) names one
open Sales Invoice, Purchase Invoice or loan Journal Entry and the amount the row
pays on it, in the party account currency. This module is the one writer of those
lines (``cashew_import_row.delete_run_rows`` deletes them with their rows), and the
one place that knows which rows may allocate, what is still open, and how an
allocated row turns into Journal Entry lines.

Amounts:
  * P = the party account currency. One party has one account currency per company
    (ERPNext ``validate_party_gle_currency``), so every line of a row shares P.
  * A reference line posts at the document's own rate: ERPNext sets it so on submit
    (``journal_entry.py set_exchange_rate``).
  * The rest of the row, if any, posts as an advance with no reference, at the
    party-currency rate of the row date.
  * A JE with reference lines books no exchange gain or loss by itself, so
    ``exchange_difference_line`` adds the line that balances the base totals.

ERPNext checks the outstanding at submit only for invoices; a JE reference gets no
amount check. So ``check_allocations`` also subtracts what other unposted rows
already hold on the same document (``held_elsewhere``).
"""

import frappe
from frappe.query_builder import DocType
from frappe.query_builder.functions import Sum
from frappe.utils import flt

from cashew_integration.importer.errors import set_row_validation_error

ROW_DOCTYPE = "Cashew Import Row"
ALLOCATION_DOCTYPE = "Cashew Row Allocation"
MAX_LINES = 100

# (txn_type, income_flag or None) -> (party_type, reference_type)
ELIGIBLE = {
    ("Income", None): ("Customer", "Sales Invoice"),
    ("Expense", None): ("Supplier", "Purchase Invoice"),
    ("Loan Receivable", "true"): ("Customer", "Journal Entry"),
    ("Loan Payable", "false"): ("Supplier", "Journal Entry"),
}

# Run statuses in which an unposted row can still post. An allocation on a row of
# any other run (Completed, Reverted, ...) holds nothing.
_LIVE_RUN_STATUSES = (
    "Draft", "Parsed", "Validated", "Queued", "Processing", "Failed", "Cancelled",
    "Revert-Failed",
)


class AllocationError(frappe.ValidationError):
    pass


# ── eligibility and accounts ──────────────────────────────────────────────────

def eligibility(row: dict) -> tuple[str, str] | None:
    """``(party_type, reference_type)`` when *row* may allocate, else None."""
    txn_type = row.get("txn_type")
    match = ELIGIBLE.get((txn_type, None)) or ELIGIBLE.get((txn_type, row.get("income_flag")))
    if not match or not row.get("resolved_party"):
        return None
    if row.get("resolved_party_type") != match[0]:
        return None
    return match


def party_account(row: dict, company: str) -> str | None:
    """The receivable or payable account the party lines post to."""
    party_type, reference_type = eligibility(row)
    if reference_type == "Journal Entry":
        return row.get("resolved_account")
    from erpnext.accounts.party import get_party_account

    return get_party_account(party_type, row["resolved_party"], company)


def _account_currency(account: str, company: str) -> str:
    return (
        frappe.get_cached_value("Account", account, "account_currency")
        or frappe.get_cached_value("Company", company, "default_currency")
    )


def _company_currency(company: str) -> str:
    return frappe.get_cached_value("Company", company, "default_currency")


def _precision(fieldname: str) -> int:
    return frappe.get_precision("Journal Entry Account", fieldname) or 2


# ── open documents and holds ─────────────────────────────────────────────────

def list_open_documents(row: dict, company: str, row_name: str | None = None) -> list[dict]:
    """Open documents of the row's party, one entry per document.

    Reads ERPNext's Payment Entry helper (Payment Ledger). An invoice with a payment
    terms template comes back split per term; the parts are added back together.
    A document allocated on this row but no longer open stays in the list with
    ``open`` False, so the caller can show why its line fails.
    """
    match = eligibility(row)
    if not match:
        return []
    party_type, reference_type = match
    account = party_account(row, company)
    if not account:
        return []

    from erpnext.accounts.doctype.payment_entry.payment_entry import (
        get_outstanding_reference_documents,
    )

    entries = get_outstanding_reference_documents(
        {
            "party_type": party_type,
            "party": row["resolved_party"],
            "party_account": account,
            "company": company,
            "get_outstanding_invoices": True,
        },
        validate=True,  # no "nothing found" msgprint
    ) or []

    currency = _account_currency(account, company)
    docs: dict[str, dict] = {}
    for e in entries:
        if e.get("voucher_type") != reference_type or flt(e.get("outstanding_amount")) <= 0:
            continue
        doc = docs.get(e["voucher_no"])
        if doc:
            doc["outstanding"] += flt(e["outstanding_amount"])
            continue
        docs[e["voucher_no"]] = {
            "reference_type": reference_type,
            "reference_name": e["voucher_no"],
            "posting_date": e.get("posting_date"),
            "due_date": e.get("due_date"),
            "outstanding": flt(e["outstanding_amount"]),
            "currency": currency,
            "exchange_rate": flt(e.get("exchange_rate")) or 1.0,
            "open": True,
        }

    for line in row.get("_allocations") or []:
        if line["reference_name"] not in docs:
            docs[line["reference_name"]] = {
                "reference_type": line["reference_type"],
                "reference_name": line["reference_name"],
                "posting_date": None,
                "due_date": None,
                "outstanding": 0.0,
                "currency": currency,
                "exchange_rate": 1.0,
                "open": False,
            }

    held = held_elsewhere(
        [(d["reference_type"], d["reference_name"]) for d in docs.values()], row_name
    )
    for d in docs.values():
        d["held"] = held.get((d["reference_type"], d["reference_name"]), 0.0)
        d["available"] = max(d["outstanding"] - d["held"], 0.0)
    return sorted(docs.values(), key=lambda d: (str(d["due_date"] or ""), d["reference_name"]))


def held_elsewhere(docs: list[tuple[str, str]], exclude_row: str | None) -> dict[tuple, float]:
    """Amounts that unposted rows of live runs already allocate, per document.

    The Payment Ledger does not count them yet, and ERPNext checks no amount on a
    JE reference, so a second row could otherwise allocate the same outstanding.
    """
    if not docs:
        return {}
    alloc = DocType(ALLOCATION_DOCTYPE)
    row = DocType(ROW_DOCTYPE)
    run = DocType("Cashew Import Run")
    query = (
        frappe.qb.from_(alloc)
        .join(row).on(alloc.parent == row.name)
        .join(run).on(row.import_run == run.name)
        .select(alloc.reference_type, alloc.reference_name, Sum(alloc.allocated_amount).as_("held"))
        .where(alloc.parenttype == ROW_DOCTYPE)
        .where(alloc.reference_name.isin([name for _, name in docs]))
        .where(row.posted_docname.isnull() | (row.posted_docname == ""))
        .where(run.status.isin(_LIVE_RUN_STATUSES))
        .groupby(alloc.reference_type, alloc.reference_name)
    )
    if exclude_row:
        query = query.where(row.name != exclude_row)
    wanted = set(docs)
    return {
        (r.reference_type, r.reference_name): flt(r.held)
        for r in query.run(as_dict=True)
        if (r.reference_type, r.reference_name) in wanted
    }


def _holders(reference_type: str, reference_name: str, exclude_row: str | None) -> list[str]:
    """"row N of RUN" for each unposted row of a live run that holds the document.

    Same filters as ``held_elsewhere``; read only to explain a refusal.
    """
    alloc = DocType(ALLOCATION_DOCTYPE)
    row = DocType(ROW_DOCTYPE)
    run = DocType("Cashew Import Run")
    query = (
        frappe.qb.from_(alloc)
        .join(row).on(alloc.parent == row.name)
        .join(run).on(row.import_run == run.name)
        .select(row.row_idx, row.import_run)
        .distinct()
        .where(alloc.parenttype == ROW_DOCTYPE)
        .where(alloc.reference_type == reference_type)
        .where(alloc.reference_name == reference_name)
        .where(row.posted_docname.isnull() | (row.posted_docname == ""))
        .where(run.status.isin(_LIVE_RUN_STATUSES))
        .orderby(row.import_run)
        .orderby(row.row_idx)
    )
    if exclude_row:
        query = query.where(row.name != exclude_row)
    return [f"row {r.row_idx} of {r.import_run}" for r in query.run(as_dict=True)]


# ── amounts and rates ────────────────────────────────────────────────────────

def row_base_amount(row: dict) -> float:
    """The row's bank amount in company currency, as the bank JE line books it."""
    return flt(abs(flt(row["raw_amount"])) * flt(row.get("exchange_rate") or 1), _precision("debit"))


def advance_rate(row: dict, party_currency: str, company: str) -> float:
    """Party currency -> company currency rate on the row date."""
    company_currency = _company_currency(company)
    if party_currency == company_currency:
        return 1.0
    if party_currency == row.get("source_currency"):
        return flt(row.get("exchange_rate") or 1)
    from cashew_integration.importer.mapping import _lookup_erp_rate

    rate = _lookup_erp_rate(party_currency, company_currency, str(row["txn_date"]))
    if not rate:
        raise AllocationError(
            f"No exchange rate {party_currency} to {company_currency} on {row['txn_date']}. "
            "Add a Currency Exchange record for that date."
        )
    return flt(rate)


def row_amount_in_party_currency(row: dict, party_currency: str, company: str) -> float:
    precision = _precision("debit_in_account_currency")
    if party_currency == row.get("source_currency"):
        return flt(abs(flt(row["raw_amount"])), precision)
    if party_currency == _company_currency(company):
        return row_base_amount(row)
    return flt(row_base_amount(row) / advance_rate(row, party_currency, company), precision)


def open_documents_view(row: dict, company: str) -> dict:
    """What the Allocate dialog reads for one row: eligibility, the open documents,
    the current lines and the row amount, all in the party account currency.

    *row* carries ``_row_name`` and ``_allocations``. ``reason`` explains a row that
    cannot allocate, or a row amount that cannot be converted.
    """
    view = {
        "eligible": False, "reason": None, "party_type": row.get("resolved_party_type"),
        "party": row.get("resolved_party"), "reference_type": None, "account_currency": None,
        "row_amount": None, "documents": [], "allocations": row.get("_allocations") or [],
    }
    match = eligibility(row)
    if not match:
        view["reason"] = (
            "Only Income with a Customer, Expense with a Supplier, or a loan repayment "
            "with its party can pay open documents."
        )
        return view
    account = party_account(row, company)
    if not account:
        view["reason"] = f"{match[0]} {row.get('resolved_party')} has no receivable or payable account in {company}."
        return view

    currency = _account_currency(account, company)
    view.update(eligible=True, reference_type=match[1], account_currency=currency,
                documents=list_open_documents(row, company, row.get("_row_name")))
    try:
        view["row_amount"] = row_amount_in_party_currency(row, currency, company)
    except AllocationError as exc:
        view["reason"] = str(exc)
    return view


# ── checks ───────────────────────────────────────────────────────────────────

def check_allocations(row: dict, lines: list[dict], company: str) -> list[str]:
    """Error texts for *lines* on *row*; empty when every line is valid."""
    if not lines:
        return []
    if not eligibility(row):
        return [(
            f"Row {row.get('row_idx')} cannot allocate: only Income with a Customer, Expense "
            "with a Supplier, or a loan repayment with its party can pay open documents."
        )]

    errors = []
    probe = dict(row, _allocations=lines)
    docs = {d["reference_name"]: d for d in list_open_documents(probe, company, row.get("_row_name"))}
    seen = set()
    total = 0.0
    for line in lines:
        name = line.get("reference_name")
        amount = flt(line.get("allocated_amount"))
        if name in seen:
            errors.append(f"{name} is allocated twice.")
            continue
        seen.add(name)
        if amount <= 0:
            errors.append(f"{name}: the allocated amount must be more than 0.")
            continue
        doc = docs.get(name)
        if not doc or not doc["open"] or doc["reference_type"] != line.get("reference_type"):
            errors.append(
                f"{line.get('reference_type')} {name} is not an open document of "
                f"{row.get('resolved_party')} in {company}."
            )
            continue
        if amount > doc["available"] + 0.005:
            held = ""
            if doc["held"]:
                where = ", ".join(_holders(doc["reference_type"], name, row.get("_row_name")))
                held = f", after {doc['held']:.2f} held by {where}"
            errors.append(
                f"{name}: {amount:.2f} is more than the {doc['available']:.2f} {doc['currency']} "
                f"still open{held}."
            )
        total += amount

    if not errors:
        currency = next(iter(docs.values()))["currency"]
        try:
            row_amount = row_amount_in_party_currency(row, currency, company)
        except AllocationError as exc:
            return [str(exc)]
        if total > row_amount + 0.005:
            errors.append(
                f"The total {total:.2f} {currency} is more than the row amount "
                f"{row_amount:.2f} {currency}."
            )
    return errors


def attach_allocations(rows: list[dict]) -> None:
    """Set ``_allocations`` and ``_row_name`` on every row dict, one query per run."""
    by_run: dict[str, list[dict]] = {}
    for row in rows:
        row.setdefault("_allocations", [])
        if row.get("import_run"):
            by_run.setdefault(row["import_run"], []).append(row)

    for run_name, run_rows in by_run.items():
        names = dict(
            frappe.get_all(ROW_DOCTYPE, filters={"import_run": run_name}, fields=["row_idx", "name"],
                           as_list=True)
        )
        lines_by_parent: dict[str, list[dict]] = {}
        for line in frappe.get_all(
            ALLOCATION_DOCTYPE,
            filters={"parenttype": ROW_DOCTYPE, "parent": ("in", list(names.values()) or [""])},
            fields=["parent", "reference_type", "reference_name", "allocated_amount", "account_currency"],
            order_by="idx asc",
        ):
            lines_by_parent.setdefault(line.pop("parent"), []).append(line)
        for row in run_rows:
            row["_row_name"] = names.get(row.get("row_idx"))
            row["_allocations"] = lines_by_parent.get(row["_row_name"], [])


def validate_row_allocations(row: dict) -> None:
    """Queue-time rule: an allocated row whose lines fail gets ``ALLOCATION_INVALID``."""
    lines = row.get("_allocations")
    if not lines or row.get("posted_docname"):
        return
    company = frappe.get_cached_value("Cashew Import Run", row.get("import_run"), "company")
    errors = check_allocations(row, lines, company)
    if errors:
        set_row_validation_error(row, "ALLOCATION_INVALID", "; ".join(errors))


# ── writes ───────────────────────────────────────────────────────────────────

def set_row_allocations(row_name: str, lines: list[dict]) -> dict:
    """Replace the allocation lines of a row. The caller checks run write first."""
    from cashew_integration.cashew_integration.doctype.cashew_import_row.cashew_import_row import (
        row_to_dict,
    )

    doc = frappe.get_doc(ROW_DOCTYPE, row_name)
    company = frappe.get_cached_value("Cashew Import Run", doc.import_run, "company")
    row = row_to_dict(doc)
    row["_row_name"] = row_name

    errors = check_allocations(row, lines, company)
    if errors:
        frappe.throw("<br>".join(errors), frappe.ValidationError, title="Allocation refused")

    currency = None
    if lines:
        currency = _account_currency(party_account(row, company), company)
    # The lines now pass the same check as validation, so a stale allocation
    # error no longer applies. The allocation rule runs only after every other
    # row rule passed, so the row is Valid.
    if doc.validation_error_code == "ALLOCATION_INVALID":
        doc.validation_status = "Valid"
        doc.validation_error_code = None
        doc.validation_error_message = None
    doc.set("allocations", [])
    for line in lines:
        doc.append("allocations", {
            "reference_type": line["reference_type"],
            "reference_name": line["reference_name"],
            "allocated_amount": flt(line["allocated_amount"]),
            "account_currency": currency,
        })
    doc.save(ignore_permissions=True)

    saved = [
        {k: a.get(k) for k in ("reference_type", "reference_name", "allocated_amount", "account_currency")}
        for a in doc.allocations
    ]
    advance = 0.0
    if lines:
        total = sum(flt(a["allocated_amount"]) for a in saved)
        advance = row_amount_in_party_currency(row, currency, company) - total
    return {"allocations": saved, "advance": flt(advance, _precision("debit_in_account_currency"))}


def clear_row_allocations(row_name: str) -> int:
    count = frappe.db.count(ALLOCATION_DOCTYPE, {"parenttype": ROW_DOCTYPE, "parent": row_name})
    if count:
        frappe.db.delete(ALLOCATION_DOCTYPE, {"parenttype": ROW_DOCTYPE, "parent": row_name})
    return count


# ── summary for the SPA ──────────────────────────────────────────────────────

def run_allocation_summary(run_name: str, company: str) -> dict[str, dict]:
    """Per row name: eligible, count, allocated, advance, currency.

    The SPA shows these figures as they are: it computes no money across
    currencies and no eligibility of its own.
    """
    from cashew_integration.cashew_integration.doctype.cashew_import_row.cashew_import_row import (
        get_run_rows,
        row_to_dict,
    )

    rows = [row_to_dict(r) for r in get_run_rows(run_name)]
    attach_allocations(rows)
    summary = {}
    for row in rows:
        lines = row["_allocations"]
        entry = {"eligible": bool(eligibility(row)), "count": len(lines), "allocated": 0.0,
                 "advance": None, "currency": None}
        if lines:
            currency = lines[0]["account_currency"]
            allocated = sum(flt(line["allocated_amount"]) for line in lines)
            entry.update(currency=currency, allocated=allocated)
            try:
                entry["advance"] = flt(
                    row_amount_in_party_currency(row, currency, company) - allocated,
                    _precision("debit_in_account_currency"),
                )
            except AllocationError:
                entry["advance"] = None
        summary[row["_row_name"]] = entry
    return summary


# ── Journal Entry lines ──────────────────────────────────────────────────────

def cash_side(row: dict) -> str:
    """The side of the bank line: a Customer pays in, a Supplier is paid out."""
    party_type, _ = eligibility(row)
    return "debit" if party_type == "Customer" else "credit"


def build_allocated_lines(row: dict, company: str) -> list[dict]:
    """Party lines of an allocated row: one per document, then the advance, if any."""
    party_type, reference_type = eligibility(row)
    account = party_account(row, company)
    currency = _account_currency(account, company)
    party_side = "credit" if cash_side(row) == "debit" else "debit"
    precision = _precision("debit_in_account_currency")
    company_currency = _company_currency(company)

    def line(amount: float, rate: float, **extra) -> dict:
        return {
            "account": account,
            "party_type": party_type,
            "party": row["resolved_party"],
            "account_currency": currency,
            "exchange_rate": rate,
            f"{party_side}_in_account_currency": flt(amount, precision),
            **extra,
        }

    lines = []
    total = 0.0
    for alloc in row["_allocations"]:
        amount = flt(alloc["allocated_amount"])
        total += amount
        lines.append(line(
            amount,
            _document_rate(alloc, row, account, currency, company_currency),
            reference_type=alloc["reference_type"],
            reference_name=alloc["reference_name"],
        ))

    advance = flt(row_amount_in_party_currency(row, currency, company) - total, precision)
    if advance > 0:
        lines.append(line(advance, advance_rate(row, currency, company), is_advance="Yes"))
    return lines


def _document_rate(alloc: dict, row: dict, account: str, currency: str, company_currency: str) -> float:
    """The rate ERPNext books the reference line at: the document's own rate."""
    if currency == company_currency:
        return 1.0
    if alloc["reference_type"] in ("Sales Invoice", "Purchase Invoice"):
        return flt(frappe.db.get_value(alloc["reference_type"], alloc["reference_name"], "conversion_rate")) or 1.0
    from erpnext.accounts.doctype.payment_entry.payment_entry import get_journal_entry_exchange_rate

    return flt(get_journal_entry_exchange_rate(
        alloc["reference_name"], eligibility(row)[0], row["resolved_party"], currency, account,
    )) or 1.0


def exchange_difference_line(lines: list[dict], company: str) -> dict | None:
    """The line that balances base debits and credits, on the company's
    Exchange Gain / Loss account; None when the totals already agree."""
    precision = _precision("debit")
    debit = credit = 0.0
    for ln in lines:
        rate = flt(ln.get("exchange_rate") or 1)
        debit += flt(flt(ln.get("debit_in_account_currency")) * rate, precision)
        credit += flt(flt(ln.get("credit_in_account_currency")) * rate, precision)
    difference = flt(debit - credit, precision)
    if not difference:
        return None

    account = frappe.get_cached_value("Company", company, "exchange_gain_loss_account")
    if not account:
        raise AllocationError(f"Set Exchange Gain / Loss Account on Company {company}.")
    side = "credit" if difference > 0 else "debit"
    return {
        "account": account,
        "account_currency": _company_currency(company),
        "exchange_rate": 1.0,
        f"{side}_in_account_currency": abs(difference),
    }
