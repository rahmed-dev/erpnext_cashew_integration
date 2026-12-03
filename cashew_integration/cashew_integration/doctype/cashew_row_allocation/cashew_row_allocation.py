# Copyright (c) 2026, riz, Email: ra9496300@gmail.com
# MIT License (MIT)

from frappe.model.document import Document


class CashewRowAllocation(Document):
    """Child table of Cashew Import Row - one open document the row pays, and how much.

    Written only by ``cashew_integration.importer.allocation``; the row DocPerm is read only.
    """
