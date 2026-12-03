from frappe import _


def get_data():
    return {
        "fieldname": "import_run",
        "transactions": [
            {"label": _("Rows"), "items": ["Cashew Import Row"]},
        ],
    }
