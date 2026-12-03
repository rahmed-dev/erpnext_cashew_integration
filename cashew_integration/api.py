"""
Public whitelisted API for the Cashew Import workflow.

Endpoints:
  parse_and_preview(run_name)     — parse the uploaded CSV, apply mappings,
                                    save rows to the child table, return preview
  validate_import(run_name)       — run strict validation on imported rows
  queue_run(run_name)             — validate at queue time, enqueue the worker
  cancel_run(run_name)            — cancel a queued/processing run
  revert_run(run_name)            — cancel all posted ERP docs for a completed run
  get_run_progress(run_name)      — return live counters for the progress bar
  setup_from_csv(company, file_url) — seed Cashew Settings from a Cashew CSV export
"""

import json

import frappe
from frappe import _
from frappe.query_builder.functions import Count, Sum
from frappe.utils import cint, flt, now

from cashew_integration.importer.parser import (
    parse_csv,
    _assign_txn_type,
    _classify_transfer_rows,
)
from cashew_integration.importer.sqlite_reader import read_sqlite
from cashew_integration.importer.category_lookup import build_category_type_map
from cashew_integration.importer.mapping import (
    apply_mappings,
    apply_exchange_rates,
    _build_account_map,
    _resolve_erp_account,
)
from cashew_integration.importer.validation import (
    validate_run_config,
    validate_rows_at_queue_time,
    get_run_config_errors,
    validate_party_present,
    check_category_account_class,
)
from cashew_integration.importer import allocation
from cashew_integration.importer.idempotency import apply_idempotency_guard
from cashew_integration.importer.realtime import emit_row_update_batch, emit_run_progress
from cashew_integration.importer.worker import enqueue_run, enqueue_revert
from cashew_integration.cashew_integration.doctype.cashew_import_row.cashew_import_row import (
    ROW_DOCTYPE,
    delete_run_rows,
    get_run_rows,
    insert_run_rows,
    row_to_dict,
)


_REALTIME_ROW_PATCH_FIELDS = (
    "validation_status", "validation_error_code", "validation_error_message",
    "posted_doctype", "posted_docname", "posted_gl_date",
    "is_duplicate", "exchange_rate", "base_amount",
    "transfer_pair_row_idx", "resolved_party", "resolved_party_type",
    "party_source", "resolved_route", "resolved_account",
    "resolved_external_account", "revert_status", "revert_error",
    "txn_type", "requires_party",
)


def _row_patch(row) -> dict:
    """Build a compact realtime patch dict from a row dict or child doc."""
    if isinstance(row, dict):
        get = row.get
    else:
        get = row.get  # frappe child docs also expose .get(fieldname)
    patch = {"row_idx": get("row_idx")}
    for field in _REALTIME_ROW_PATCH_FIELDS:
        value = get(field)
        if value is not None:
            patch[field] = value
    return patch


# ── row-explorer mutation gating ───────────────────────────────────────────────

_ROW_EXPLORER_MUTATION_ALLOWED_STATUSES = {
    "Draft", "Parsed", "Validated", "Failed", "Cancelled", "Revert-Failed",
}

# Row codes that only a mapping clears (at Validate Import). The queue-time
# validator never reads resolved_erp_account / resolved_external_account, so a
# row-level account override must not reset these codes: the row would turn
# Valid with no ERP account and fail mid-post (f017 c001, q1).
_MAPPING_ONLY_CODES = {"CASHEW_ACCOUNT_NOT_MAPPED", "EXTERNAL_ACCOUNT_NOT_MAPPED"}


def _coerce_row_indices(value):
    """Frappe routes list/dict args through ``frappe.form_dict`` which JSON-
    encodes them — the handler receives a string like ``"[1,2,3]"`` or
    ``"null"`` rather than a Python list / None. Normalize to a list of ints
    or None.
    """
    import json as _json
    if value is None:
        return None
    if isinstance(value, str):
        s = value.strip()
        if not s or s.lower() == "null":
            return None
        try:
            value = _json.loads(s)
        except Exception:
            frappe.throw(_("row_indices must be a JSON array of integers."))
    if isinstance(value, (list, tuple, set)):
        return [int(i) for i in value]
    frappe.throw(_("row_indices must be a JSON array of integers."))


# ── parse + preview ────────────────────────────────────────────────────────────

@frappe.whitelist()
def parse_and_preview(run_name: str) -> dict:
    """
    1. Load the attached source file (CSV or SQLite) from the run.
    2. Parse and normalise all rows.
    3. Apply account/category/exchange-rate/party mappings.
    4. Replace the run's Cashew Import Row documents with the parsed rows.
    5. Update run counters and status → Parsed.
    6. Return a summary dict suitable for the frontend preview.

    Permission: Accountant or System Manager.
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", doc=run, throw=True)

    if run.status not in ("Draft", "Parsed", "Validated"):
        frappe.throw(
            f"Cannot re-parse a run with status '{run.status}'. "
            "Only Draft, Parsed, or Validated runs can be re-parsed.",
            frappe.PermissionError,
        )

    # Load the file bytes
    file_content = _read_attached_file(run.source_file)

    company_currency = frappe.get_cached_value("Company", run.company, "default_currency")

    # Parse — dispatch on the run's source_type (CSV parser vs SQLite reader).
    # Both return the same normalized row-dict list, so everything below is shared.
    if run.source_type == "SQLite":
        rows = read_sqlite(
            file_content, company_currency,
            from_date=run.import_from_date, to_date=run.import_to_date,
        )
    else:
        rows = parse_csv(file_content, company_currency)

    # Map
    apply_mappings(rows, run)
    run.rows_total = len(rows)
    run.rows_valid = sum(1 for r in rows if r.get("validation_status") == "Valid")
    run.rows_failed = sum(1 for r in rows if r.get("validation_status") == "Error")
    run.rows_skipped = 0
    run.rows_posted = 0
    run.rows_resynced = 0
    run.period_start, run.period_end = _compute_txn_period(rows)
    run.status = "Parsed"
    run.save(ignore_permissions=False)
    # Replace the run's rows. After run.save, so write permission on the run is
    # checked before any row is written; one transaction covers both.
    delete_run_rows(run.name)
    insert_run_rows(run.name, rows)
    frappe.db.commit()

    return {
        "status": "ok",
        "rows_total":  run.rows_total,
        "rows_valid":  run.rows_valid,
        "rows_failed": run.rows_failed,
        "period_start": run.period_start,
        "period_end":   run.period_end,
        "run_status":  run.status,
        "run_config_errors": [],
    }


def _compute_txn_period(rows: list[dict]) -> tuple[str | None, str | None]:
    dates = [r["txn_date"] for r in rows if r.get("txn_date")]
    if not dates:
        return None, None
    return min(dates), max(dates)


@frappe.whitelist()
def validate_import(run_name: str) -> dict:
    """
    Run strict validation on imported rows.

    - Status transitions Parsed -> Validated as long as there are no run-level
      config blockers; row-level errors are surfaced and fixed in the workbench
      (which is editable only at 'Validated'). queue_run is the gate that blocks
      posting while any row error remains.
    - If run-level config errors exist, status stays Parsed (they can't be fixed
      row-by-row). Details are returned either way.
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", doc=run, throw=True)

    if run.status not in ("Parsed", "Validated"):
        frappe.throw(
            f"Run must be in Parsed or Validated status to validate "
            f"(current: '{run.status}').",
            frappe.ValidationError,
        )

    rows = [row_to_dict(r) for r in get_run_rows(run.name)]

    # Reset queue-time errors so re-validation sees the current state of each row.
    # Only file-structure errors are permanent — they genuinely cannot be fixed
    # without a CSV re-upload. Everything else must be re-evaluated, because the
    # user may have fixed the issue since the last validate: set a party, added a
    # currency exchange record, or — see Step 0a below — added/activated a Cashew
    # Account Mapping. Account-not-mapped is therefore NOT permanent.
    _PARSE_STAGE_ERRORS = {
        "FILE_WRONG_EXPORT_TYPE",
        "FILE_MISSING_COLUMNS",
    }
    for row in rows:
        if (row.get("validation_status") == "Error"
                and row.get("validation_error_code") not in _PARSE_STAGE_ERRORS):
            row["validation_status"] = "Valid"
            row["validation_error_code"] = None
            row["validation_error_message"] = None

    # Step 0-transfer: re-derive Transfer/External Transfer/Adjustment classification
    # AND transfer-pair links from the freshly reset rows. Parse runs this once, but
    # a transfer leg that errored at parse (e.g. a same-day/same-note group that
    # looked like an over-sized pair) is reset above and must be re-paired here —
    # otherwise it stays txn_type "Transfer" with transfer_pair_row_idx unset, goes
    # Valid, and the worker later parks it forever ("partner never encountered").
    # This is the transfer analogue of the c012 re-validate route heal.
    _classify_transfer_rows(rows)

    # Step 0a: re-resolve account mappings from the current Cashew Account Mapping
    # so a mapping added/activated between parse and validate is picked up without
    # a CSV re-upload — parity with the category re-resolution in Step 0.
    # _resolve_erp_account re-flags rows still unmapped (CASHEW_ACCOUNT_NOT_MAPPED /
    # EXTERNAL_ACCOUNT_NOT_MAPPED) and fills resolved_erp_account for now-mapped rows.
    acct_map = _build_account_map(frappe.get_single("Cashew Settings"))
    for row in rows:
        if row.get("validation_status") in ("Skipped", "Error"):
            continue
        _resolve_erp_account(row, acct_map)

    # Step 0 (f006 c002 option-b): re-apply txn_type AND re-resolve
    # resolved_account from the current Cashew Category Mapping. Captures
    # mapping edits (category_type, default_account, requires_party) made
    # between parse and validate without requiring a CSV re-upload. Skips
    # Error rows + Transfer-family rows that already went through
    # _classify_transfer_rows at parse time.
    category_map = build_category_type_map()
    for row in rows:
        if row.get("validation_status") == "Error":
            continue
        if row.get("txn_type") in ("Transfer", "External Transfer", "Adjustment"):
            continue
        _assign_txn_type(row, category_map)
        cat = (
            category_map.get((row.get("category"), row.get("sub_category") or ""))
            or category_map.get((row.get("category"), ""))
        )
        if cat:
            row["resolved_account"] = cat.get("default_account")
            row["requires_party"]   = 1 if cat.get("requires_party") else 0

    # Step 1: Fetch exchange rates (ERP local → online providers).
    # This is the deliberate trigger point — rates are fetched only when the
    # user clicks Validate Import, not at parse time.
    company_currency = frappe.get_cached_value("Company", run.company, "default_currency")
    fx_summary = apply_exchange_rates(rows, company_currency)

    # Step 2: Strict row validation (uses freshly filled rates).
    validate_rows_at_queue_time(rows)

    # Step 3: Idempotency is deliberately NOT run here. The guard stamps
    # posted_doctype / posted_docname + Skipped onto every row that matches an
    # already-posted document, and this method used to persist those fields — so
    # clicking Validate made overlapping rows render as "posted" even though no
    # GL entry was created (import state bleeding into a pure check; the source
    # of the "validate is posting" report). Duplicates are surfaced and skipped
    # at queue_run, and re-checked by the worker at post time, so nothing can
    # double-post. Validate now only checks rows and reports errors.
    run_config_errors = get_run_config_errors(run, rows)

    for row in rows:
        frappe.db.set_value(
            "Cashew Import Row",
            {"import_run": run.name, "row_idx": row["row_idx"]},
            {
                "validation_status":        row.get("validation_status"),
                "validation_error_code":    row.get("validation_error_code"),
                "validation_error_message": row.get("validation_error_message"),
                "exchange_rate":            row.get("exchange_rate"),
                "base_amount":              row.get("base_amount"),
                # posted_doctype / posted_docname / is_duplicate are NOT written
                # here — Validate is a pure check and must never stamp posting
                # state onto rows (see Step 3 note above). Those fields are owned
                # by the idempotency guard at queue time and the worker at post
                # time.
                # f006 c002 option-b — persist re-evaluated routing + mapping.
                "txn_type":                 row.get("txn_type"),
                "resolved_route":           row.get("resolved_route"),
                "resolved_account":         row.get("resolved_account"),
                # Persist the re-derived transfer pair link so the worker can match
                # both legs at post time. Re-validate re-runs _classify_transfer_rows
                # (Step 0-transfer); without writing this back, a leg healed from an
                # over-sized same-day/same-note group would keep its parse-time 0 and
                # the worker would park it forever ("partner never encountered").
                "transfer_pair_row_idx":    row.get("transfer_pair_row_idx") or 0,
                # Step 0a — persist re-resolved account mapping so a mapping added
                # between parse and validate reaches the worker at post time.
                "resolved_erp_account":     row.get("resolved_erp_account"),
                "resolved_external_account": row.get("resolved_external_account"),
                "requires_party":           row.get("requires_party", 0),
            },
        )
    emit_row_update_batch(run.name, [_row_patch(r) for r in rows])

    valid_count = sum(1 for r in rows if r.get("validation_status") == "Valid")
    failed_count = sum(1 for r in rows if r.get("validation_status") == "Error")
    skipped_count = sum(1 for r in rows if r.get("validation_status") == "Skipped")
    error_code_counts = _count_error_codes(rows)
    fx_error_count = sum(
        error_code_counts.get(code, 0)
        for code in ("EXCHANGE_RATE_MISSING", "EXCHANGE_RATE_INVALID")
    )

    run.db_set("rows_valid", valid_count, notify=True)
    run.db_set("rows_failed", failed_count, notify=True)
    run.db_set("rows_skipped", skipped_count, notify=True)

    # Validate NEVER advances the run status (Option A — validation is decoupled
    # from import). It is a pure check: row errors live on the rows (the
    # rows_failed counter + per-row pills), and the run stays exactly where it
    # is. The explicit "Ready to Import" step (arm_import) is the ONLY thing that
    # moves Parsed -> Validated, and it refuses while any row is in error. This
    # is what stops Validate from ever pulling a run down the import path.
    frappe.db.commit()

    # The payload `status` describes the validation OUTCOME (clean vs issues) so
    # Desk's _validate_import callback can pick the "Validation Passed" vs
    # "Validation Issues" dialog. `run_status` is the UNCHANGED current status.
    payload_status = "validated" if (failed_count == 0 and not run_config_errors) else "invalid"
    return {
        "status": payload_status,
        "run_status": run.status,
        "rows_valid": valid_count,
        "rows_failed": failed_count,
        "error_code_counts": error_code_counts,
        "fx_error_count": fx_error_count,
        "fx_summary": fx_summary,
        "run_config_errors": run_config_errors if run_config_errors else [],
    }


# ── arm for import ──────────────────────────────────────────────────────────────

@frappe.whitelist()
def arm_import(run_name: str) -> dict:
    """Explicit "Ready to Import" step: transition Parsed -> Validated.

    Validate is a pure check that never advances the run (Option A). This is the
    deliberate gesture that arms the run for posting — the separation the user
    asked for: validating reports, arming commits.

    Runs config + queue-time row validation and refuses (RUN_BLOCKED_BY_ROW_ERRORS)
    while any row is in error. The idempotency guard runs HERE — surfacing
    duplicates (and stamping posted_docname) as import prep, which is expected at
    this step and is exactly what was removed from the pure Validate check.

    Permission: Accountant or System Manager.
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", doc=run, throw=True)

    if run.status != "Parsed":
        frappe.throw(
            f"Run must be in Parsed status to arm for import (current: '{run.status}'). "
            "Validate and fix any errored rows first.",
            frappe.ValidationError,
        )

    rows = [row_to_dict(r) for r in get_run_rows(run.name)]

    # Run-level config (raises RUN_CONFIG_MISSING) + strict row validation.
    validate_run_config(run, rows)
    validate_rows_at_queue_time(rows)
    # Idempotency: surface + skip already-posted duplicates (import prep — this is
    # the right place to stamp posted linkage, never during the Validate check).
    apply_idempotency_guard(rows, run)

    for row in rows:
        frappe.db.set_value(
            "Cashew Import Row",
            {"import_run": run.name, "row_idx": row["row_idx"]},
            {
                "validation_status":        row.get("validation_status"),
                "validation_error_code":    row.get("validation_error_code"),
                "validation_error_message": row.get("validation_error_message"),
                "is_duplicate":             row.get("is_duplicate", 0),
                "posted_doctype":           row.get("posted_doctype"),
                "posted_docname":           row.get("posted_docname"),
            },
        )
    emit_row_update_batch(run.name, [_row_patch(r) for r in rows])

    valid_count = sum(1 for r in rows if r.get("validation_status") == "Valid")
    failed_count = sum(1 for r in rows if r.get("validation_status") == "Error")
    skipped_count = sum(1 for r in rows if r.get("validation_status") == "Skipped")

    if failed_count > 0:
        frappe.throw(
            f"Import is blocked: {failed_count} row(s) still have errors. "
            "Fix every errored row before arming for import.",
            frappe.ValidationError,
            title="RUN_BLOCKED_BY_ROW_ERRORS",
        )
    if valid_count == 0:
        frappe.throw(
            "No valid rows to import. Resolve the row-level errors before arming.",
            frappe.ValidationError,
        )

    run.db_set("status",       "Validated",  notify=True)
    run.db_set("rows_valid",   valid_count,   notify=True)
    run.db_set("rows_failed",  failed_count,  notify=True)
    run.db_set("rows_skipped", skipped_count, notify=True)
    frappe.db.commit()
    emit_run_progress(run.name, {
        "status":       "Validated",
        "rows_valid":   valid_count,
        "rows_skipped": skipped_count,
        "rows_failed":  failed_count,
    })

    return {
        "status": "armed",
        "run_status": "Validated",
        "rows_valid": valid_count,
        "rows_skipped": skipped_count,
    }


# ── queue run ──────────────────────────────────────────────────────────────────

@frappe.whitelist()
def queue_run(run_name: str) -> dict:
    """
    Run queue-time validation and enqueue the async worker.

    Raises ValidationError with a structured message if config is missing or
    all rows are blocked.  On success sets run.status = Queued and returns
    the job ID.

    Permission: Accountant or System Manager.
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", doc=run, throw=True)

    if run.status != "Validated":
        frappe.throw(
            f"Run must be in Validated status to queue (current: '{run.status}').",
            frappe.ValidationError,
        )

    rows = [row_to_dict(r) for r in get_run_rows(run.name)]

    # Queue-time validation
    validate_run_config(run, rows)
    validate_rows_at_queue_time(rows)

    # Idempotency pre-check
    apply_idempotency_guard(rows, run)

    # Persist queue-time validation results back to rows
    for row in rows:
        frappe.db.set_value(
            "Cashew Import Row",
            {"import_run": run.name, "row_idx": row["row_idx"]},
            {
                "validation_status":        row.get("validation_status"),
                "validation_error_code":    row.get("validation_error_code"),
                "validation_error_message": row.get("validation_error_message"),
                "is_duplicate":             row.get("is_duplicate", 0),
                "posted_doctype":           row.get("posted_doctype"),
                "posted_docname":           row.get("posted_docname"),
            },
        )
    emit_row_update_batch(run.name, [_row_patch(r) for r in rows])

    valid_count = sum(1 for r in rows if r.get("validation_status") == "Valid")
    failed_count = sum(1 for r in rows if r.get("validation_status") == "Error")
    skipped_count = sum(1 for r in rows if r.get("validation_status") == "Skipped")

    if failed_count > 0:
        frappe.throw(
            f"Import is blocked: {failed_count} row(s) still have errors after queue-time "
            "validation. Fix all errored rows before queueing.",
            frappe.ValidationError,
            title="RUN_BLOCKED_BY_ROW_ERRORS",
        )

    if valid_count == 0:
        frappe.throw(
            "No valid rows to import after queue-time validation. "
            "Check the row-level errors before retrying.",
            frappe.ValidationError,
        )

    job_id = enqueue_run(run_name)
    run.db_set("status",         "Queued",  notify=True)
    run.db_set("queued_job_id",  job_id,    notify=True)
    run.db_set("rows_valid",     valid_count, notify=True)
    run.db_set("rows_skipped",   skipped_count, notify=True)
    run.db_set("rows_failed",    failed_count,  notify=True)
    frappe.db.commit()
    emit_run_progress(run.name, {
        "status":       "Queued",
        "rows_valid":   valid_count,
        "rows_skipped": skipped_count,
        "rows_failed":  failed_count,
    })

    return {"status": "queued", "job_id": job_id, "rows_valid": valid_count}


@frappe.whitelist()
def revert_run(run_name: str) -> dict:
    """
    Cancel all posted ERP documents for a completed or partially-posted run.

    Allowed on: Completed, Failed, Cancelled, Revert-Failed.
    Sets status → Reverting and enqueues the async revert worker.
    The worker cancels each posted SI/PI/JE and tracks per-row revert status.

    Permission: Accountant or System Manager.
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", doc=run, throw=True)

    if run.status not in ("Completed", "Failed", "Cancelled", "Revert-Failed"):
        frappe.throw(
            f"Only Completed, Failed, Cancelled, or Revert-Failed runs can be reverted "
            f"(current: '{run.status}').",
            frappe.ValidationError,
        )

    job_id = enqueue_revert(run_name)
    run.db_set("status", "Reverting", notify=True)
    frappe.db.commit()
    emit_run_progress(run.name, {"status": "Reverting"})

    return {"status": "reverting", "job_id": job_id}


@frappe.whitelist()
def cancel_run(run_name: str) -> dict:
    """
    Cancel a queued/processing run.

    - If status is Queued, it is marked Cancelled immediately.
    - If status is Processing, worker loop will stop on next cancellation check.
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", doc=run, throw=True)

    if run.status not in ("Queued", "Processing"):
        frappe.throw(
            f"Only Queued or Processing runs can be cancelled (current: '{run.status}').",
            frappe.ValidationError,
        )

    run.db_set("status", "Cancelled", notify=True)
    run.db_set("finished_on", str(run.finished_on or now()), notify=True)
    frappe.db.commit()
    emit_run_progress(run.name, {"status": "Cancelled", "finished_on": str(run.finished_on)})
    return {"status": "cancelled", "run_status": "Cancelled"}


# ── progress polling ───────────────────────────────────────────────────────────

@frappe.whitelist()
def get_run_progress(run_name: str) -> dict:
    """
    Return lightweight counters for frontend progress polling.
    Permission: Accountant or System Manager (read access suffices).
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", ptype="read", doc=run, throw=True)

    return {
        "status":       run.status,
        "rows_total":   run.rows_total or 0,
        "rows_posted":  run.rows_posted or 0,
        "rows_failed":  run.rows_failed or 0,
        "rows_skipped": run.rows_skipped or 0,
        "rows_resynced": run.rows_resynced or 0,
        "rows_valid":   run.rows_valid or 0,
        "started_on":   str(run.started_on or ""),
        "finished_on":  str(run.finished_on or ""),
        "diagnostics_file": run.diagnostics_file or "",
    }


# ── setup wizard ──────────────────────────────────────────────────────────────

@frappe.whitelist()
def setup_from_csv(file_url: str, company: str | None = None) -> dict:
    """
    Seed Cashew Settings from a Cashew CSV export file.

    Finds or creates Chart of Accounts entries for each category and cashew
    account found in the CSV, then populates the account/category mapping
    tables in Cashew Settings.  Already-mapped entries are skipped.

    Permission: System Manager only.
    """
    frappe.has_permission("Cashew Import Run", ptype="create", throw=True)
    if company:
        frappe.has_permission("Company", ptype="read", doc=company, throw=True)
    frappe.only_for("System Manager")

    from cashew_integration.setup import run_setup_from_csv
    csv_bytes = _read_attached_file(file_url)
    return run_setup_from_csv(company, csv_bytes)


# ── internal helpers ───────────────────────────────────────────────────────────

def _read_attached_file(file_url: str) -> bytes:
    if not file_url:
        frappe.throw("No source file is attached to this run.", frappe.ValidationError)
    # Use get_full_path() + raw read to avoid get_content()'s encode/decode
    # chain (Frappe 16 decodes through FILE_ENCODING_OPTIONS before returning,
    # which can corrupt non-ASCII content when re-encoded).  The parser's own
    # _decode() handles UTF-8 / UTF-8-BOM detection from raw bytes.
    file_doc = frappe.get_doc("File", {"file_url": file_url})
    file_path = file_doc.get_full_path()
    with open(file_path, "rb") as f:
        content = f.read()
    return content


def _count_error_codes(rows: list[dict]) -> dict:
    counts = {}
    for row in rows:
        if row.get("validation_status") != "Error":
            continue
        code = row.get("validation_error_code") or "UNKNOWN_ERROR"
        counts[code] = counts.get(code, 0) + 1
    return counts


# ── f006 c006 — Row Explorer API ───────────────────────────────────────────────

_ROW_EXPLORER_FIELDS = (
    "row_idx", "txn_date", "raw_amount", "source_currency", "company_currency",
    "exchange_rate", "base_amount", "income_flag", "txn_type", "category",
    "sub_category", "title", "note", "raw_account", "resolved_route",
    "requires_party", "resolved_account", "resolved_erp_account",
    "resolved_external_account", "resolved_party_type", "resolved_party",
    "validation_status", "validation_error_code", "validation_error_message",
    "posted_doctype", "posted_docname", "posted_gl_date", "is_duplicate",
    "revert_status", "revert_error",
)


@frappe.whitelist()
def row_explorer_load(run_name: str) -> dict:
    """Read-only payload for the Cashew Row Explorer Vue page.

    Returns rows + run-level counters + a ``mutation_allowed`` gate the UI uses
    to enable / disable inline edits.
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", ptype="read", doc=run, throw=True)

    rows = [
        {f: r.get(f) for f in _ROW_EXPLORER_FIELDS}
        for r in get_run_rows(run.name)
    ]

    return {
        "run_name":          run.name,
        "status":            run.status,
        "company":           run.company,
        "company_currency":  frappe.get_cached_value("Company", run.company, "default_currency"),
        "rows_total":        run.rows_total,
        "rows_valid":        run.rows_valid,
        "rows_posted":       run.rows_posted,
        "rows_failed":       run.rows_failed,
        "rows_skipped":      run.rows_skipped,
        "rows_resynced":     run.rows_resynced,
        "mutation_allowed":  run.status in _ROW_EXPLORER_MUTATION_ALLOWED_STATUSES,
        "rows":              rows,
        "enums": {
            "txn_type":          ["Income", "Expense", "Transfer", "External Transfer",
                                  "Adjustment", "Loan Receivable", "Loan Payable"],
            "validation_status": ["", "Valid", "Error", "Skipped"],
        },
    }


@frappe.whitelist()
def row_explorer_set_party(
    run_name: str,
    row_indices,
    party_type: str,
    party: str,
) -> dict:
    """Set ``resolved_party`` + ``resolved_party_type`` on the given row_idxs
    and re-evaluate party-presence validation. Returns the updated row payloads
    so the UI can patch local state without a full reload.
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", ptype="write", doc=run, throw=True)

    if run.status not in _ROW_EXPLORER_MUTATION_ALLOWED_STATUSES:
        frappe.throw(_("Cannot edit rows when run status is {0}.").format(run.status))
    if party_type not in ("Customer", "Supplier"):
        frappe.throw(_("party_type must be Customer or Supplier."))
    if not party or not frappe.db.exists(party_type, party):
        frappe.throw(_("{0} '{1}' does not exist.").format(party_type, party))

    parsed = _coerce_row_indices(row_indices) or []
    target = set(parsed)
    if not target:
        frappe.throw(_("row_indices must not be empty."))

    rows = [
        r for r in get_run_rows(run.name)
        if r.row_idx in target and not r.posted_docname and r.revert_status != "Reverted"
    ]  # posted / reverted rows are read-only
    # f008: a row's allocation lines name documents of its old party; one query
    # finds the rows that hold lines.
    allocated = set(frappe.get_all(
        allocation.ALLOCATION_DOCTYPE,
        filters={"parenttype": ROW_DOCTYPE, "parent": ("in", [r.name for r in rows] or [""])},
        pluck="parent",
        distinct=True,
    ))

    updated = []
    allocations_cleared = []
    for r in rows:
        party_changed = (r.resolved_party_type, r.resolved_party) != (party_type, party)
        r.resolved_party_type = party_type
        r.resolved_party      = party
        if party_changed and r.name in allocated:
            allocation.clear_row_allocations(r.name)
            allocations_cleared.append(r.row_idx)
        # Clear any prior party-missing error (and, with the lines gone, an
        # allocation error) before re-evaluating
        cleared_codes = ("LOAN_PARTY_MISSING", "PARTY_MISSING")
        if r.row_idx in allocations_cleared:
            cleared_codes += ("ALLOCATION_INVALID",)
        if r.validation_error_code in cleared_codes:
            r.validation_status        = "Valid"
            r.validation_error_code    = None
            r.validation_error_message = None
        # Re-run party-presence check (no-op when party now set; sets Error if not)
        row_dict = row_to_dict(r)
        validate_party_present(row_dict)
        for k in ("validation_status", "validation_error_code", "validation_error_message"):
            r[k] = row_dict.get(k)
        frappe.db.set_value(ROW_DOCTYPE, r.name, {
            k: r.get(k) for k in (
                "resolved_party_type", "resolved_party", "validation_status",
                "validation_error_code", "validation_error_message",
            )
        })
        updated.append({f: r.get(f) for f in _ROW_EXPLORER_FIELDS})

    frappe.db.commit()
    emit_row_update_batch(run.name, [_row_patch(r) for r in updated])
    return {"updated": updated, "allocations_cleared": allocations_cleared}


@frappe.whitelist()
def row_explorer_set_account(
    run_name: str,
    row_indices,
    account: str = None,
    external_account: str = None,
) -> dict:
    """Set ``resolved_account`` / ``resolved_external_account`` overrides on the
    given rows, then re-run the REAL queue-time validator over the full row set
    so the same rules that gate posting decide pass/fail.

    This is what makes the workbench "Fix" modal's account pickers actually take
    effect: it clears MAPPING_NOT_FOUND (account-missing), GROUP_ACCOUNT and
    INVALID_ACCOUNT_TYPE when the override resolves them — and re-raises them if
    it does not. ``account`` / ``external_account`` left ``None`` are unchanged;
    the revalidation still runs, so this doubles as an authoritative re-gate.

    A row whose code is in ``_MAPPING_ONLY_CODES`` keeps its status, code and
    message: only a mapping plus Validate Import clears it. Its override is
    still written.
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", ptype="write", doc=run, throw=True)

    if run.status not in _ROW_EXPLORER_MUTATION_ALLOWED_STATUSES:
        frappe.throw(_("Cannot edit rows when run status is {0}.").format(run.status))

    parsed = _coerce_row_indices(row_indices) or []
    target = set(parsed)
    if not target:
        frappe.throw(_("row_indices must not be empty."))
    if account and not frappe.db.exists("Account", account):
        frappe.throw(_("Account '{0}' does not exist.").format(account))
    if external_account and not frappe.db.exists("Account", external_account):
        frappe.throw(_("Account '{0}' does not exist.").format(external_account))

    # 1. Apply the overrides on the editable target rows (in memory; written in 3).
    rows = get_run_rows(run.name)
    for r in rows:
        if r.row_idx not in target:
            continue
        if r.posted_docname or r.revert_status == "Reverted":
            continue  # posted / reverted rows are read-only
        if account is not None:
            r.resolved_account = account
        if external_account is not None:
            r.resolved_external_account = external_account

    # 2. Re-run the authoritative queue-time validator over the WHOLE row set
    #    (transfer-pair propagation needs every leg). Reset only the target rows
    #    so they are re-evaluated; rows already in Error are otherwise preserved
    #    by validate_rows_at_queue_time.
    dicts = []
    target_dicts = {}
    kept_names = set()  # target rows whose mapping-only code stays as is
    for r in rows:
        d = row_to_dict(r)
        if r.row_idx in target and not r.posted_docname:
            if r.validation_error_code in _MAPPING_ONLY_CODES:
                kept_names.add(r.name)
                dicts.append(d)
                continue
            d["validation_status"] = ""
            d["validation_error_code"] = None
            d["validation_error_message"] = None
            target_dicts[r.row_idx] = d
        dicts.append(d)
    validate_rows_at_queue_time(dicts)

    # 3. Write back the validation outcome for the target rows. The queue-time
    #    validator only *downgrades* to Error on failure; it never stamps Valid,
    #    so a row that cleared all rules comes back with an empty status — promote
    #    it to Valid (mirrors row_explorer_revalidate).
    updated = []
    for r in rows:
        if r.name in kept_names:
            frappe.db.set_value(ROW_DOCTYPE, r.name, {
                k: r.get(k) for k in ("resolved_account", "resolved_external_account")
            })
            updated.append({f: r.get(f) for f in _ROW_EXPLORER_FIELDS})
            continue
        if r.row_idx not in target_dicts:
            continue
        d = target_dicts[r.row_idx]
        if not d.get("validation_status"):
            d["validation_status"] = "Valid"
        for k in ("validation_status", "validation_error_code", "validation_error_message"):
            r[k] = d.get(k)
        frappe.db.set_value(ROW_DOCTYPE, r.name, {
            k: r.get(k) for k in (
                "resolved_account", "resolved_external_account", "validation_status",
                "validation_error_code", "validation_error_message",
            )
        })
        updated.append({f: r.get(f) for f in _ROW_EXPLORER_FIELDS})

    frappe.db.commit()
    emit_row_update_batch(
        run.name,
        [_row_patch(r) for r in rows if r.row_idx in target_dicts or r.name in kept_names],
    )
    return {"updated": updated}


@frappe.whitelist()
def row_explorer_revalidate(
    run_name: str,
    row_indices=None,
) -> dict:
    """Re-run c002 routing + c003 party-presence validation against current
    Cashew Settings. If ``row_indices`` is None, revalidates all non-Skipped,
    non-Posted rows.
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", ptype="write", doc=run, throw=True)

    if run.status not in _ROW_EXPLORER_MUTATION_ALLOWED_STATUSES:
        frappe.throw(_("Cannot revalidate when run status is {0}.").format(run.status))

    cat_map = build_category_type_map()
    parsed = _coerce_row_indices(row_indices)
    target = set(parsed) if parsed is not None else None

    rows = [
        r for r in get_run_rows(run.name)
        if (target is None or r.row_idx in target)
        and not r.posted_docname and r.validation_status != "Skipped"
    ]
    row_dicts = {r.name: row_to_dict(r) for r in rows}
    allocation.attach_allocations(list(row_dicts.values()))  # f008: one query per run

    revalidated = []
    for r in rows:
        row_dict = row_dicts[r.name]
        # Reset prior validation state before re-evaluation
        row_dict["validation_status"]        = ""
        row_dict["validation_error_code"]    = None
        row_dict["validation_error_message"] = None
        # c002: re-route txn_type from current category_type
        _assign_txn_type(row_dict, cat_map)
        # c003: re-check party requirement
        validate_party_present(row_dict)
        # c001: account-class predicate (only when route present + non-transfer)
        if row_dict.get("txn_type") not in ("Transfer", "External Transfer", "Adjustment"):
            mapping_hit = cat_map.get(
                (row_dict.get("category"), row_dict.get("sub_category") or "")
            ) or cat_map.get((row_dict.get("category"), ""))
            if mapping_hit:
                msg = check_category_account_class(
                    mapping_hit.get("category_type"),
                    row_dict.get("resolved_account") or mapping_hit.get("default_account"),
                )
                if msg and row_dict.get("validation_status") != "Error":
                    from cashew_integration.importer.errors import set_row_validation_error
                    set_row_validation_error(row_dict, "CATEGORY_ACCOUNT_CLASS_MISMATCH", msg)

        # A paired internal Transfer needs its partner leg. This single-row surface
        # cannot re-pair — pairing needs the whole file (validate_import's
        # Step 0-transfer). So if the stored pair link is missing, keep the row
        # errored instead of stamping it Valid-but-unpaired, which the worker would
        # later park forever ("partner never encountered"). Run Validate Import to
        # re-pair both legs (e.g. a same-day/same-note group — see f006 c013).
        if (row_dict.get("txn_type") == "Transfer"
                and not row_dict.get("transfer_pair_row_idx")
                and row_dict.get("validation_status") != "Error"):
            from cashew_integration.importer.errors import set_row_validation_error
            set_row_validation_error(
                row_dict, "TRANSFER_PAIR_INCOMPLETE",
                "Transfer leg is unpaired on this row-level surface; run "
                "Validate Import to re-pair both legs across the file.",
            )

        # f008: the allocation lines must still fit the open documents.
        if row_dict.get("validation_status") != "Error":
            allocation.validate_row_allocations(row_dict)

        # If no validator fired, the row is clean — stamp Valid so the UI pill
        # doesn't show "Pending" for re-validated rows that previously read Valid.
        if not row_dict.get("validation_status"):
            row_dict["validation_status"] = "Valid"
        changes = {
            k: row_dict.get(k) for k in (
                "txn_type", "resolved_route",
                "validation_status", "validation_error_code", "validation_error_message",
            )
        }
        r.update(changes)
        frappe.db.set_value(ROW_DOCTYPE, r.name, changes)
        revalidated.append({f: r.get(f) for f in _ROW_EXPLORER_FIELDS})

    frappe.db.commit()
    emit_row_update_batch(run.name, [_row_patch(r) for r in revalidated])
    return {"revalidated": revalidated}


# ---------------------------------------------------------------------------
# f008 — allocations: a row pays open invoices or loan entries. The engine is
# importer/allocation.py; these methods check the caller and parse the input.
# ---------------------------------------------------------------------------

def _load_row_and_run(row_name: str, ptype: str):
    if not row_name or not frappe.db.exists(ROW_DOCTYPE, row_name):
        frappe.throw(_("Import row {0} does not exist.").format(row_name), frappe.DoesNotExistError)
    row = frappe.get_doc(ROW_DOCTYPE, row_name)
    run = frappe.get_doc("Cashew Import Run", row.import_run)
    frappe.has_permission("Cashew Import Run", ptype=ptype, doc=run, throw=True)
    return row, run


def _parse_allocation_lines(allocations) -> list[dict]:
    if isinstance(allocations, str):
        try:
            allocations = json.loads(allocations or "[]")
        except ValueError:
            frappe.throw(_("allocations must be a JSON array."))
    if not isinstance(allocations, list):
        frappe.throw(_("allocations must be a JSON array."))
    if len(allocations) > allocation.MAX_LINES:
        frappe.throw(_("A row takes at most {0} allocation lines.").format(allocation.MAX_LINES))

    lines = []
    for line in allocations:
        if not isinstance(line, dict):
            frappe.throw(_("Each allocation line must be an object."))
        missing = [k for k in ("reference_type", "reference_name", "allocated_amount") if not line.get(k)]
        if missing:
            frappe.throw(_("An allocation line has no {0}.").format(", ".join(missing)))
        lines.append({
            "reference_type": str(line["reference_type"]),
            "reference_name": str(line["reference_name"]),
            # flt reads a non-number as 0; check_allocations refuses an amount of 0
            "allocated_amount": flt(line["allocated_amount"]),
        })
    return lines


@frappe.whitelist(methods=["GET"])
def row_open_documents(row_name: str) -> dict:
    """The open documents a row can pay, its current lines and its amount, all in
    the party account currency. ``editable`` says whether the row takes a save."""
    row, run = _load_row_and_run(row_name, "read")
    row_dict = row_to_dict(row)
    row_dict["_row_name"] = row.name
    row_dict["_allocations"] = [
        {k: a.get(k) for k in ("reference_type", "reference_name", "allocated_amount", "account_currency")}
        for a in row.allocations
    ]
    view = allocation.open_documents_view(row_dict, run.company)
    view["editable"] = run.status in _ROW_EXPLORER_MUTATION_ALLOWED_STATUSES and not row.posted_docname
    view["run_status"] = run.status
    return view


@frappe.whitelist(methods=["POST"])
def set_row_allocations(row_name: str, allocations: str | list) -> dict:
    """Replace the allocation lines of a row. An empty list clears them."""
    row, run = _load_row_and_run(row_name, "write")
    if run.status not in _ROW_EXPLORER_MUTATION_ALLOWED_STATUSES:
        frappe.throw(_("Cannot edit rows when run status is {0}.").format(run.status))
    if row.posted_docname:
        frappe.throw(_("Row {0} is already posted as {1} {2}.").format(
            row.row_idx, row.posted_doctype, row.posted_docname))
    return allocation.set_row_allocations(row.name, _parse_allocation_lines(allocations))


@frappe.whitelist(methods=["GET"])
def run_allocation_summary(run_name: str) -> dict:
    """Per row name of the run: eligible, count, allocated, advance, currency."""
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", ptype="read", doc=run, throw=True)
    return allocation.run_allocation_summary(run.name, run.company)


# ---------------------------------------------------------------------------
# c009 — Finance Dashboard summary (D5 rule 4, D9 GL-derived).
# Sole consumer: SPA Finance Dashboard (c007). Read-only; idempotent.
# ---------------------------------------------------------------------------

@frappe.whitelist()
def dashboard_summary(
    period_start: str | None = None,
    period_end: str | None = None,
    company: str | None = None,
    granularity: str | None = None,
) -> dict:
    """Headline numbers for the SPA landing dashboard for a (period, company).

    `granularity` is the bucket width the surface is asking the time series for
    — "daily", "weekly", "monthly", "yearly", or "auto"/omitted to let the
    server pick from the period length. It is a request, not a command: see
    `dashboard_series.resolve_granularity` for when it is widened, and the
    `granularity_*` keys the series returns so the control can say so.
    """
    if not period_start or not period_end:
        frappe.throw(_("period_start and period_end are required"))
    if not company:
        company = frappe.defaults.get_user_default("Company")
    if not company:
        frappe.throw(_("company is required"))

    frappe.has_permission("GL Entry", "read", throw=True)
    frappe.has_permission("Account", "read", throw=True)
    frappe.has_permission("Company", "read", doc=company, throw=True)

    currency = frappe.db.get_value("Company", company, "default_currency") or "PKR"

    income_total, expense_total, income_cats, expense_cats = _period_pnl(
        company, period_start, period_end
    )

    balance_tiles = _balance_tiles(
        company, period_start, period_end, income_total - expense_total
    )

    assets_by_account = _top_assets(company, period_end, n=10)

    recent_runs = _recent_runs(company)

    # f012 c002 — three additive time-series blocks. Every key above keeps its
    # name and meaning, so the tiles that shipped with f010 are untouched.
    from cashew_integration import dashboard_series

    return {
        "period": {"start": period_start, "end": period_end},
        "company": company,
        "currency": currency,
        "income_total": _r(income_total),
        "expense_total": _r(expense_total),
        "income_by_account": income_cats,
        "expense_by_account": expense_cats,
        "assets_by_account": assets_by_account,
        "balance_tiles": balance_tiles,
        "recent_runs": recent_runs,
        "invoices": _invoice_kpis(company, period_start, period_end),
        "daily_spend": dashboard_series.daily_spend(company, period_start, period_end),
        "series": dashboard_series.period_series(
            company, period_start, period_end, granularity
        ),
        "budget_cycles": dashboard_series.budget_cycles(company, period_start, period_end),
        # f012 c008 — sankey money flow. Additive like the blocks above.
        "money_flow": dashboard_series.money_flow(company, period_start, period_end),
    }


def _r(x: float) -> float:
    return round(float(x or 0.0), 2)


# f012 c003 — invoice KPIs. D3.c, confirmed by the user: "invoice" here means the
# VOLUME AND VALUE OF INVOICES POSTED IN THE PERIOD, not outstanding AR/AP. The
# importer's auto_settle_cash defaults to true, so open receivables and payables
# are empty by construction and an outstanding-balance KPI would read zero on a
# site that is invoicing normally — which looks like a broken tile, not a fact.
_INVOICE_DOCTYPES = {"sales": "Sales Invoice", "purchase": "Purchase Invoice"}


def _invoice_kpis(company: str, start: str, end: str) -> dict:
    """Count and base-currency value of submitted invoices posted in the period.

    A doctype the user cannot read is reported as ``None`` rather than zero: a
    permission gap and a genuinely empty period must not look the same. The SPA
    hides the tile on None and shows a zero on 0.

    Returns are included at their own (negative) value rather than filtered out,
    so the figure matches what the period actually booked.
    """
    out: dict[str, dict | None] = {}
    for key, doctype in _INVOICE_DOCTYPES.items():
        if not frappe.has_permission(doctype, "read"):
            out[key] = None
            continue
        inv = frappe.qb.DocType(doctype)
        row = (
            frappe.qb.from_(inv)
            .select(Count(inv.name).as_("count"), Sum(inv.base_grand_total).as_("amount"))
            .where(
                (inv.company == company)
                & (inv.docstatus == 1)
                & (inv.posting_date[start:end])
            )
        ).run(as_dict=True)
        agg = row[0] if row else {}
        out[key] = {"count": cint(agg.get("count")), "amount": _r(agg.get("amount"))}
    return out


def _period_pnl(company: str, start: str, end: str):
    """Returns (income_total, expense_total, top_income_accounts, top_expense_accounts).

    Breakdown buckets by Chart-of-Accounts `account_name` — GL Entry's
    `account` Link → Account.account_name. Falls back to the account
    name field when account_name is empty.
    """
    gl = frappe.qb.DocType("GL Entry")
    acc = frappe.qb.DocType("Account")
    pnl_rows = (
        frappe.qb.from_(gl)
        .inner_join(acc).on(gl.account == acc.name)
        .select(
            gl.account, acc.account_name, acc.root_type,
            gl.debit, gl.credit,
        )
        .where(
            (gl.company == company)
            & (gl.posting_date[start:end])
            & (gl.is_cancelled == 0)
            & (acc.root_type.isin(["Income", "Expense"]))
        )
    ).run(as_dict=True)

    income_total = 0.0
    expense_total = 0.0
    income_by_acc: dict[str, float] = {}
    expense_by_acc: dict[str, float] = {}

    for r in pnl_rows:
        label = r.account_name or r.account or "(Uncategorized)"
        if r.root_type == "Income":
            amt = (r.credit or 0.0) - (r.debit or 0.0)
            if amt <= 0:
                continue
            income_total += amt
            income_by_acc[label] = income_by_acc.get(label, 0.0) + amt
        else:
            amt = (r.debit or 0.0) - (r.credit or 0.0)
            if amt <= 0:
                continue
            expense_total += amt
            expense_by_acc[label] = expense_by_acc.get(label, 0.0) + amt

    return (
        income_total,
        expense_total,
        _top_n_with_other(income_by_acc, 10),
        _top_n_with_other(expense_by_acc, 10),
    )


def _top_n_with_other(by_label: dict, n: int) -> list[dict]:
    items = sorted(by_label.items(), key=lambda kv: kv[1], reverse=True)
    head = items[:n]
    tail = items[n:]
    out = [{"account": c, "amount": _r(a)} for c, a in head]
    if tail:
        other_amt = sum(a for _, a in tail)
        out.append({
            "account": "(Other)",
            "amount": _r(other_amt),
            # The accounts behind the fold, largest first. Same reasoning as the
            # fold in dashboard_series: an amount the reader cannot attribute to
            # anything is a question the dashboard raises and refuses to answer.
            "members": [{"account": c, "amount": _r(a)} for c, a in tail],
        })
    return out


def _balance_tiles(company: str, period_start: str, period_end: str,
                   net_for_period: float) -> dict:
    prior_end = _date_minus_1(period_start)

    def _balance(account_filters: dict, as_of: str) -> float:
        gl = frappe.qb.DocType("GL Entry")
        acc = frappe.qb.DocType("Account")
        rows = (
            frappe.qb.from_(gl)
            .inner_join(acc).on(gl.account == acc.name)
            .select(acc.root_type, gl.debit, gl.credit)
            .where(
                (gl.company == company)
                & (gl.posting_date <= as_of)
                & (gl.is_cancelled == 0)
                & _account_qb_filter(acc, account_filters)
            )
        ).run(as_dict=True)
        total = 0.0
        for r in rows:
            if r.root_type == "Asset":
                total += (r.debit or 0.0) - (r.credit or 0.0)
            else:
                total += (r.credit or 0.0) - (r.debit or 0.0)
        return total

    cash_bank_amount  = _balance({"account_type": ["in", ["Bank", "Cash"]]}, period_end)
    cash_bank_prior   = _balance({"account_type": ["in", ["Bank", "Cash"]]}, prior_end) if prior_end else None
    receivable_amount = _balance({"account_type": "Receivable"}, period_end)
    receivable_prior  = _balance({"account_type": "Receivable"}, prior_end) if prior_end else None
    payable_amount    = _balance({"account_type": "Payable"}, period_end)
    payable_prior     = _balance({"account_type": "Payable"}, prior_end) if prior_end else None

    return {
        "cash_bank":      {"amount": _r(cash_bank_amount),
                           "prior_amount": _r(cash_bank_prior) if cash_bank_prior is not None else None},
        "receivable":     {"amount": _r(receivable_amount),
                           "prior_amount": _r(receivable_prior) if receivable_prior is not None else None},
        "payable":        {"amount": _r(payable_amount),
                           "prior_amount": _r(payable_prior) if payable_prior is not None else None},
        "net_for_period": {"amount": _r(net_for_period)},
    }


def _date_minus_1(date_str: str) -> str | None:
    from datetime import datetime, timedelta
    if not date_str:
        return None
    return (datetime.strptime(date_str, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")


def _top_assets(company: str, as_of: str, n: int = 10) -> list[dict]:
    """Top Asset accounts by absolute closing balance as of `as_of`.

    Each row reports balance in its own account currency AND the equivalent
    in the company's base currency (so cross-currency sort / totalling is
    meaningful). Sort key = abs(base_amount).
    """
    company_currency = frappe.db.get_value("Company", company, "default_currency") or ""
    gl = frappe.qb.DocType("GL Entry")
    acc = frappe.qb.DocType("Account")
    rows = (
        frappe.qb.from_(gl)
        .inner_join(acc).on(gl.account == acc.name)
        .select(
            gl.account, acc.account_name, acc.account_currency,
            gl.debit_in_account_currency, gl.credit_in_account_currency,
            gl.debit, gl.credit,
        )
        .where(
            (gl.company == company)
            & (gl.posting_date <= as_of)
            & (gl.is_cancelled == 0)
            & (acc.root_type == "Asset")
        )
    ).run(as_dict=True)

    by_acc: dict = {}
    for r in rows:
        key = (r.account, r.account_name or r.account, r.account_currency or company_currency)
        acct_delta = (r.debit_in_account_currency or 0.0) - (r.credit_in_account_currency or 0.0)
        base_delta = (r.debit or 0.0) - (r.credit or 0.0)
        agg = by_acc.get(key, (0.0, 0.0))
        by_acc[key] = (agg[0] + acct_delta, agg[1] + base_delta)

    items = [
        {
            "account": name,
            "amount": _r(acct_bal),
            "currency": curr,
            "base_amount": _r(base_bal),
            "base_currency": company_currency,
        }
        for (_acc, name, curr), (acct_bal, base_bal) in by_acc.items()
        if abs(base_bal) > 0.005
    ]
    items.sort(key=lambda x: abs(x["base_amount"]), reverse=True)
    return items[:n]


@frappe.whitelist()
def balance_tile_detail(
    company: str | None = None,
    tile: str | None = None,
    as_of: str | None = None,
) -> dict:
    """Drill-down for Cash/Bank, Receivable, Payable balance tiles.

    - `cash_bank`  → list of accounts (account_type Cash or Bank) with closing balance
    - `receivable` → list of {party_type, party, balance} for Receivable accounts
    - `payable`    → same shape, sign flipped (open payables shown positive)

    All balances returned in each account's own currency.
    """
    if not company or not tile:
        frappe.throw(_("company and tile are required"))
    if tile not in ("cash_bank", "receivable", "payable"):
        frappe.throw(_("invalid tile id"))
    if not as_of:
        as_of = frappe.utils.today()

    frappe.has_permission("GL Entry", "read", throw=True)
    frappe.has_permission("Account", "read", throw=True)
    frappe.has_permission("Company", "read", doc=company, throw=True)

    company_currency = frappe.db.get_value("Company", company, "default_currency") or "PKR"

    if tile == "cash_bank":
        items = _detail_cash_bank(company, as_of, company_currency)
    else:
        account_type = "Receivable" if tile == "receivable" else "Payable"
        items = _detail_party_balance(company, as_of, account_type, company_currency)

    return {
        "tile": tile,
        "as_of": as_of,
        "company": company,
        "company_currency": company_currency,
        "items": items,
    }


def _detail_cash_bank(company: str, as_of: str, company_currency: str) -> list[dict]:
    gl = frappe.qb.DocType("GL Entry")
    acc = frappe.qb.DocType("Account")
    rows = (
        frappe.qb.from_(gl)
        .inner_join(acc).on(gl.account == acc.name)
        .select(
            gl.account, acc.account_name, acc.account_currency, acc.account_type,
            gl.debit_in_account_currency, gl.credit_in_account_currency,
            gl.debit, gl.credit,
        )
        .where(
            (gl.company == company)
            & (gl.posting_date <= as_of)
            & (gl.is_cancelled == 0)
            & (acc.account_type.isin(["Bank", "Cash"]))
        )
    ).run(as_dict=True)

    by_acc: dict = {}
    for r in rows:
        key = (r.account, r.account_name or r.account, r.account_currency or company_currency, r.account_type)
        acct_delta = (r.debit_in_account_currency or 0.0) - (r.credit_in_account_currency or 0.0)
        base_delta = (r.debit or 0.0) - (r.credit or 0.0)
        agg = by_acc.get(key, (0.0, 0.0))
        by_acc[key] = (agg[0] + acct_delta, agg[1] + base_delta)

    items = [
        {
            "account": name,
            "account_type": atype,
            "balance": _r(acct_bal),
            "currency": curr,
            "base_balance": _r(base_bal),
            "base_currency": company_currency,
        }
        for (_acc, name, curr, atype), (acct_bal, base_bal) in by_acc.items()
        if abs(base_bal) > 0.005
    ]
    items.sort(key=lambda x: abs(x["base_balance"]), reverse=True)
    return items


def _detail_party_balance(company: str, as_of: str, account_type: str,
                          company_currency: str) -> list[dict]:
    """Group open balances by party. Receivable = positive when customer owes you,
    Payable = positive when you owe the supplier."""
    sign = 1 if account_type == "Receivable" else -1

    gl = frappe.qb.DocType("GL Entry")
    acc = frappe.qb.DocType("Account")
    rows = (
        frappe.qb.from_(gl)
        .inner_join(acc).on(gl.account == acc.name)
        .select(
            gl.party_type, gl.party, gl.account, acc.account_currency,
            gl.debit_in_account_currency, gl.credit_in_account_currency,
            gl.debit, gl.credit,
        )
        .where(
            (gl.company == company)
            & (gl.posting_date <= as_of)
            & (gl.is_cancelled == 0)
            & (acc.account_type == account_type)
            & (gl.party.notnull())
            & (gl.party != "")
        )
    ).run(as_dict=True)

    by_party: dict = {}
    for r in rows:
        key = (r.party_type, r.party, r.account_currency or company_currency)
        acct_delta = ((r.debit_in_account_currency or 0.0) - (r.credit_in_account_currency or 0.0)) * sign
        base_delta = ((r.debit or 0.0) - (r.credit or 0.0)) * sign
        agg = by_party.get(key, (0.0, 0.0))
        by_party[key] = (agg[0] + acct_delta, agg[1] + base_delta)

    items = [
        {
            "party_type": pt,
            "party": p,
            "balance": _r(acct_bal),
            "currency": curr,
            "base_balance": _r(base_bal),
            "base_currency": company_currency,
        }
        for (pt, p, curr), (acct_bal, base_bal) in by_party.items()
        if abs(base_bal) > 0.005
    ]
    items.sort(key=lambda x: abs(x["base_balance"]), reverse=True)
    return items


def _account_qb_filter(acc_qb, filters: dict):
    pred = None
    for k, v in filters.items():
        if isinstance(v, list) and len(v) == 2 and v[0] == "in":
            p = getattr(acc_qb, k).isin(v[1])
        else:
            p = getattr(acc_qb, k) == v
        pred = p if pred is None else (pred & p)
    return pred


def _recent_runs(company: str) -> list[dict]:
    return frappe.get_all(
        "Cashew Import Run",
        filters={"company": company},
        fields=[
            "name", "status", "company",
            "period_start", "period_end",
            "rows_total", "rows_valid", "rows_failed", "rows_posted", "rows_skipped",
            "rows_resynced", "modified",
        ],
        order_by="modified desc",
        limit=5,
        ignore_permissions=False,
    )


@frappe.whitelist(methods=["GET"])
def get_validation_error_guide() -> dict:
    """Plain-language guide for every row validation code: what is wrong, what
    to do, and which control of the SPA fix dialog fixes it.

    Static text (no document data), gated on read access to Cashew Import Run
    like ``get_import_row_field_guide``. Text lives in
    cashew_integration/importer/error_guide.py.
    """
    frappe.has_permission("Cashew Import Run", "read", throw=True)
    from cashew_integration.importer.error_guide import build_error_guide
    return build_error_guide()


@frappe.whitelist()
def get_import_row_field_guide() -> list[dict]:
    """Plain-language definition of every Import Row field, grouped by purpose.

    Static reference documentation (no document data), so it only requires a
    logged-in session — read access to the Cashew Import Run doctype is the
    natural gate. Shared verbatim by the Desk "Field Guide" button and the SPA
    so help text stays in one place (cashew_integration/importer/field_guide.py).
    """
    frappe.has_permission("Cashew Import Run", "read", throw=True)
    from cashew_integration.importer.field_guide import build_field_guide
    return build_field_guide()


# ── f012 c014: inline unmapped-entity resolution ───────────────────────────────

@frappe.whitelist()
def unmapped_entities(run_name: str) -> dict:
    """Every Cashew account / category this run references with no active mapping.

    An aggregate over the run's rows, so it is one purpose-built endpoint rather
    than a client-side scan (SPA API discipline rule 4). Read-only.

    ``can_write`` tells the SPA whether to render editable pickers or a
    read-only list with a Desk link: the mapping tables are child tables of the
    Cashew Settings single, so write access is governed by permission on
    Cashew Settings, not by a per-child-doctype permission (child doctypes have
    no DocPerms of their own).
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", doc=run, throw=True)

    from cashew_integration.importer.unmapped import (
        CATEGORY_TYPE_ROOT_TYPES,
        collect_unmapped,
    )

    result = collect_unmapped(run)
    result["company"] = run.company
    result["can_write"] = bool(frappe.has_permission("Cashew Settings", "write"))
    result["category_type_root_types"] = CATEGORY_TYPE_ROOT_TYPES
    return result


@frappe.whitelist()
def resolve_unmapped_entities(
    run_name: str,
    accounts=None,
    categories=None,
    revalidate: bool = True,
) -> dict:
    """Write mappings for the entities the user just resolved, then re-validate.

    *accounts*  — [{cashew_account_name, erp_account, account_currency}, ...]
    *categories* — [{cashew_category, cashew_sub_category, category_type,
                     default_account, requires_party}, ...]

    Re-validating is part of the same action on purpose: validate_import already
    re-resolves both mapping tables from scratch, so it is what actually clears
    the CASHEW_ACCOUNT_NOT_MAPPED / MAPPING_NOT_FOUND errors off the rows. Making
    the user press Validate separately would leave the panel reporting entities
    it had just fixed.

    Mapping validation errors (notably the category account-class predicate) are
    allowed to propagate — the user needs to see why the account was rejected.
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", doc=run, throw=True)
    frappe.has_permission("Cashew Settings", "write", throw=True)

    from cashew_integration.importer.unmapped import apply_resolutions, collect_unmapped

    accounts = frappe.parse_json(accounts) if isinstance(accounts, str) else (accounts or [])
    categories = frappe.parse_json(categories) if isinstance(categories, str) else (categories or [])

    written = apply_resolutions(accounts, categories)

    revalidated = False
    if revalidate and run.status in ("Parsed", "Validated"):
        validate_import(run_name)
        revalidated = True

    run.reload()
    remaining = collect_unmapped(run)
    return {
        "written": written,
        "revalidated": revalidated,
        "accounts": remaining["accounts"],
        "categories": remaining["categories"],
    }


# ── f012 c015: budgets-only sync ───────────────────────────────────────────────

@frappe.whitelist()
def sync_budgets(file_url: str, company: str | None = None) -> dict:
    """Read ONLY the budgets out of a Cashew backup and upsert them.

    This is a configuration fetch that happens to read a `.sql` file. It creates
    no Cashew Import Run, no Cashew Import Row, no Journal Entry and no GL Entry,
    and it never looks at the transactions table — so running it against a backup
    whose transactions are already imported behaves identically to running it
    against one that was never imported at all.

    It is idempotent and meant to be re-run: budgets upsert on `budget_pk`, so
    this is how an edit made in Cashew reaches ERPNext without touching the
    ledger. A budget deleted in Cashew is NOT deleted here — matching f002 D9's
    insert-only stance on deletions; Cashew's `archived` flag is the inactive
    signal and it does carry across.

    Returns ``{"created", "updated", "unchanged", "skipped", "total"}`` where the
    first three are counts and `skipped` lists the budgets the Decision 6 mapping
    gate refused, with the unresolved members that caused it.
    """
    if not file_url:
        frappe.throw(_("Select a Cashew backup file first."))
    if not company:
        company = frappe.db.get_single_value("Cashew Settings", "company")
    if not company:
        company = frappe.defaults.get_user_default("Company")
    if not company:
        frappe.throw(_("company is required"))

    # Budgets are written with ignore_permissions (the operator's right to run
    # the sync is the authorisation), so the gate has to be here. Cashew Settings
    # write is the right gate: budget scope is resolved entirely through its
    # mapping child tables, and anyone who may edit those already decides what a
    # budget resolves to.
    frappe.has_permission("Cashew Settings", "write", throw=True)
    frappe.has_permission("Cashew Budget", "create", throw=True)
    frappe.has_permission("Company", "read", doc=company, throw=True)

    from cashew_integration.importer.budgets import import_budgets
    from cashew_integration.importer.sqlite_reader import read_budgets

    budgets = read_budgets(_read_attached_file(file_url))
    if not budgets:
        return {"created": 0, "updated": 0, "unchanged": 0, "skipped": [], "total": 0}

    summary = import_budgets(budgets, company)
    frappe.db.commit()
    return {
        "created": len(summary["created"]),
        "updated": len(summary["updated"]),
        "unchanged": len(summary["unchanged"]),
        "skipped": summary["skipped"],
        "total": len(budgets),
        "company": company,
    }


# ── integrity: reconciliation + opening balances ───────────────────────────────

@frappe.whitelist()
def reconcile_run_integrity(run_name: str) -> dict:
    """Re-read every document this run claims and report drift. Read-only.

    Catches what the run's own counters cannot: a Journal Entry cancelled or
    deleted in Desk after the import, a document the importer created but never
    recorded, and counters that disagree with the child table.
    """
    run = frappe.get_doc("Cashew Import Run", run_name)
    frappe.has_permission("Cashew Import Run", doc=run, throw=True)

    from cashew_integration.importer.reconcile import reconcile_run
    return reconcile_run(run_name)


# Opening-balance audit and posting were REMOVED 2026-08-07 (f012 Decision 7).
# They existed to solve a problem that does not exist: Petty Cash stood at 0.28
# on 2026-03-04, the day before the import window, and ERPNext holds exactly
# that; every other imported wallet opened at zero. Cashew's own running balance
# for Petty Cash reaches -117,357.72, so the deep negative is what the source
# data says, not a missing entry. Keeping a "post an opening balance" button
# around invites plugging a real curve with a made-up number.
# See importer/opening.py in git history (removed at this commit) if a genuine
# mid-life account ever needs one.
