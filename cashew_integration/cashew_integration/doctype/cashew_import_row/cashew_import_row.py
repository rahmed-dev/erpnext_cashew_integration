# Copyright (c) 2026, riz, Email: ra9496300@gmail.com
# MIT License (MIT)

"""Cashew Import Row: one parsed source transaction and its import result.

A standalone DocType linked to its run through ``import_run`` (f015). The
module-level functions below are the one owner of row reads and row creation:
every caller reads the rows of a run through ``get_run_rows`` and turns a row
into an engine dict through ``row_to_dict``.
"""

import frappe
from frappe.model.document import Document

ROW_DOCTYPE = "Cashew Import Row"


class CashewImportRow(Document):
    pass


def get_run_rows(run_name: str) -> list:
    """Every row of a run, in source order. Callers check run permission first."""
    return frappe.get_all(
        ROW_DOCTYPE,
        filters={"import_run": run_name},
        fields=["*"],
        order_by="row_idx asc",
    )


def insert_run_rows(run_name: str, rows: list[dict]) -> None:
    """Insert one row document per parsed row dict.

    ``insert()`` runs Frappe's field checks and link checks on each row, the same
    checks the old child-table save ran. Row permissions are read-only, so the
    insert ignores them; the caller has already checked write on the run.
    """
    for row in rows:
        doc = frappe.new_doc(ROW_DOCTYPE)
        for key, value in row.items():
            if key.startswith("_") or key in ("name", "import_run"):
                continue
            if doc.meta.has_field(key):
                doc.set(key, value)
        doc.import_run = run_name
        doc.insert(ignore_permissions=True)


def delete_run_rows(run_name: str) -> None:
    """Delete every row of a run, with the rows' allocation lines (f008).

    ``frappe.db.delete`` skips the child-table cleanup of ``Document.delete``, so
    the allocation lines are deleted first, by hand, or they are left orphaned.
    """
    row_names = frappe.get_all(ROW_DOCTYPE, filters={"import_run": run_name}, pluck="name")
    if row_names:
        frappe.db.delete(
            "Cashew Row Allocation",
            {"parenttype": ROW_DOCTYPE, "parent": ("in", row_names)},
        )
    frappe.db.delete(ROW_DOCTYPE, {"import_run": run_name})


def row_to_dict(row) -> dict:
    """A plain dict of every value field of a row, for the validation and posting
    engines. Accepts a ``frappe._dict`` from ``get_run_rows`` or a ``Document``."""
    fieldnames = frappe.get_meta(ROW_DOCTYPE).get_fieldnames_with_value()
    return {f: row.get(f) for f in fieldnames}
