"""
Raise the Cashew Import Run naming counter to the highest existing run number.

Cashew Import Run is named by the series ``CASHEW-IMPORT-.YYYY.-.######``. Frappe
keeps the counter of each year in a ``Series`` row (``CASHEW-IMPORT-2026-``). A
site where that row is missing or behind the existing runs (a restore, a copied
database) starts again at ``000001``, and every new run fails with
``DuplicateEntryError`` until the counter passes the highest name.

This patch sets each year's counter to the highest run number of that year. It
only raises a counter, never lowers it, so a second run writes nothing. Names
that do not match the series (a renamed run) are skipped and counted.
"""

import re
from collections import defaultdict

import frappe
from frappe.model.naming import NamingSeries

RUN_NAME_PATTERN = re.compile(r"^(CASHEW-IMPORT-\d{4}-)(\d{6})$")


def execute():
    highest = defaultdict(int)
    skipped = 0
    for name in frappe.get_all("Cashew Import Run", pluck="name"):
        match = RUN_NAME_PATTERN.match(name)
        if not match:
            skipped += 1
            continue
        prefix, number = match.group(1), int(match.group(2))
        highest[prefix] = max(highest[prefix], number)

    raised = 0
    for prefix in sorted(highest):
        series = NamingSeries(prefix + ".######")
        current = series.get_current_value()
        if current < highest[prefix]:
            series.update_counter(highest[prefix])
            raised += 1
            print(f"{prefix}: {current} -> {highest[prefix]}")
        else:
            print(f"{prefix}: {current} unchanged")

    print(f"Cashew Import Run series: {raised} prefix(es) raised, {skipped} name(s) skipped.")
