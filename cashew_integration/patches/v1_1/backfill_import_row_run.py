"""f015: link every existing Cashew Import Row to its run through import_run.

Cashew Import Row was a child table of Cashew Import Run. Model sync turns it into
a standalone DocType and adds the import_run column, but never drops the old
parent column, so the run of each existing row is still there to copy. A fresh
install has no parent column and no old rows: nothing to do. Safe to run twice:
only rows with no import_run are touched. No row is deleted.
"""

import frappe

COUNT_UNLINKED = """
    SELECT COUNT(*) FROM `tabCashew Import Row`
    WHERE import_run IS NULL OR import_run = ''
"""


def execute():
    if not frappe.db.has_column("Cashew Import Row", "parent"):
        return

    before = frappe.db.sql(COUNT_UNLINKED)[0][0]

    frappe.db.sql(
        """
        UPDATE `tabCashew Import Row`
        SET import_run = parent
        WHERE (import_run IS NULL OR import_run = '')
          AND parent IS NOT NULL AND parent != ''
        """
    )

    still_unlinked = frappe.db.sql(COUNT_UNLINKED)[0][0]
    orphaned = frappe.db.sql(
        """
        SELECT COUNT(*) FROM `tabCashew Import Row` r
        LEFT JOIN `tabCashew Import Run` p ON p.name = r.import_run
        WHERE r.import_run IS NOT NULL AND r.import_run != '' AND p.name IS NULL
        """
    )[0][0]

    print(
        f"backfill_import_row_run: {before} rows had no import_run, "
        f"{before - still_unlinked} linked, {still_unlinked} still unlinked, "
        f"{orphaned} point to a run that does not exist"
    )
