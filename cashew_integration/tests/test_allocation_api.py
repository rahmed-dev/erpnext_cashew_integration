"""f008 c002: the allocation endpoints in api.py.

Covers the c002 Tests section: item 1 (open Sales Invoices of the row's customer,
same company only), item 7 (refusals reach the caller), item 10 (a party change
clears the lines and reports them), item 12 (status and posted-row guards), the
100-line cap, the `run_allocation_summary` shape, revalidate setting
`ALLOCATION_INVALID`, and a refusal test for each new whitelisted method.

`row_explorer_set_party` and `row_explorer_revalidate` commit by themselves, so
their tests mock `frappe.db.commit` and the realtime emit: the test transaction
rolls back at the end of the class and the dev site keeps no test record.

Run (dev site only):
    fx fb bench run-tests --module cashew_integration.tests.test_allocation_api
"""

import json
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt

from cashew_integration import api
from cashew_integration.cashew_integration.doctype.cashew_import_row.cashew_import_row import (
	ROW_DOCTYPE,
	get_run_rows,
	insert_run_rows,
)

COMPANY = "_Test Company"
OTHER_COMPANY = "_Test Company 1"
RUN_DOCTYPE = "Cashew Import Run"
CUSTOMER = "_Test f008 API Customer"
CUSTOMER_2 = "_Test f008 API Customer 2"
ITEM = "_Test f008 Service"
NO_ROLE_USER = "f008-norole@example.com"
CATEGORY = "_f008 api unmapped income"


class TestAllocationApi(IntegrationTestCase):
	"""Frappe rolls the test transaction back once per class, not after each test."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		if not frappe.db.exists("Company", COMPANY):
			raise cls.failureException(f"the test site needs Company {COMPANY}")
		group = frappe.db.get_value("Customer Group", {"is_group": 0}, "name")
		territory = frappe.db.get_value("Territory", {"is_group": 0}, "name")
		for name in (CUSTOMER, CUSTOMER_2):
			if not frappe.db.exists("Customer", name):
				frappe.get_doc(
					{
						"doctype": "Customer",
						"customer_name": name,
						"customer_group": group,
						"territory": territory,
					}
				).insert(ignore_permissions=True)
		if not frappe.db.exists("Item", ITEM):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": ITEM,
					"item_name": ITEM,
					"is_stock_item": 0,
					"item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
					"stock_uom": "Nos",
				}
			).insert(ignore_permissions=True)
		for currency in ("INR", "USD"):
			name = f"_Test f008 Selling {currency}"
			if not frappe.db.exists("Price List", name):
				frappe.get_doc(
					{
						"doctype": "Price List",
						"price_list_name": name,
						"currency": currency,
						"selling": 1,
						"enabled": 1,
					}
				).insert(ignore_permissions=True)
		if not frappe.db.exists("User", NO_ROLE_USER):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": NO_ROLE_USER,
					"first_name": "f008-norole",
					"send_welcome_email": 0,
				}
			).insert(ignore_permissions=True)

	def setUp(self):
		frappe.set_user("Administrator")

	# ── fixtures ──────────────────────────────────────────────────────────────

	def _sales_invoice(self, amount, customer=CUSTOMER, company=COMPANY):
		abbr = frappe.get_cached_value("Company", company, "abbr")
		currency = frappe.get_cached_value("Company", company, "default_currency")
		si = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": company,
				"customer": customer,
				"posting_date": "2026-11-01",
				"set_posting_time": 1,
				"due_date": "2026-11-30",
				"currency": currency,
				"conversion_rate": 1,
				"selling_price_list": f"_Test f008 Selling {currency}",
				"plc_conversion_rate": 1,
				"debit_to": f"Debtors - {abbr}",
				"ignore_pricing_rule": 1,
				"cost_center": f"Main - {abbr}",
				"items": [
					{
						"item_code": ITEM,
						"qty": 1,
						"rate": amount,
						"income_account": f"Sales - {abbr}",
						"cost_center": f"Main - {abbr}",
					}
				],
			}
		)
		si.flags.dont_auto_add_taxes = True
		si.insert(ignore_permissions=True)
		si.submit()
		return si.name

	def _run(self, status="Parsed"):
		run = frappe.get_doc(
			{
				"doctype": RUN_DOCTYPE,
				"company": COMPANY,
				"source_type": "CSV",
				"source_file": "/private/files/f008-api-test.csv",
			}
		)
		run.insert(ignore_permissions=True, ignore_mandatory=True)
		if status != "Draft":
			frappe.db.set_value(RUN_DOCTYPE, run.name, "status", status)
			run.reload()
		return run

	def _rows(self, run, *specs):
		rows = []
		for idx, amount, over in specs:
			row = {
				"row_idx": idx,
				"source_hash": f"f008-api-{frappe.generate_hash(length=10)}",
				"raw_account": "Bank",
				"txn_date": "2026-11-10",
				"month_key": "2026-11",
				"raw_amount": amount,
				"source_currency": "INR",
				"company_currency": "INR",
				"exchange_rate": 1,
				"base_amount": amount,
				"txn_type": "Income",
				"income_flag": "true",
				"category": CATEGORY,
				"resolved_route": "Journal Entry",
				"requires_party": 1,
				"resolved_account": "Sales - _TC",
				"resolved_erp_account": "_Test Bank - _TC",
				"resolved_party_type": "Customer",
				"resolved_party": CUSTOMER,
				"validation_status": "Valid",
			}
			row.update(over)
			rows.append(row)
		insert_run_rows(run.name, rows)
		return {r.row_idx: r.name for r in get_run_rows(run.name)}

	@staticmethod
	def _lines(*pairs):
		return json.dumps(
			[
				{"reference_type": "Sales Invoice", "reference_name": n, "allocated_amount": a}
				for n, a in pairs
			]
		)

	# ── item 1: open documents of the row's customer, this company only ─────

	def test_row_open_documents_lists_this_customers_invoices_in_the_run_company(self):
		mine = self._sales_invoice(100)
		other_customer = self._sales_invoice(100, customer=CUSTOMER_2)
		names = self._rows(self._run(), (1, 500, {}))
		other_company = None
		if frappe.db.exists("Company", OTHER_COMPANY):
			other_company = self._sales_invoice(100, company=OTHER_COMPANY)

		view = api.row_open_documents(names[1])

		listed = [d["reference_name"] for d in view["documents"]]
		self.assertTrue(view["eligible"])
		self.assertTrue(view["editable"])
		self.assertEqual(view["reference_type"], "Sales Invoice")
		self.assertEqual(view["account_currency"], "INR")
		self.assertEqual(flt(view["row_amount"]), 500)
		self.assertIn(mine, listed)
		self.assertNotIn(other_customer, listed)
		if other_company:
			self.assertNotIn(other_company, listed)

	def test_row_open_documents_on_a_row_that_cannot_allocate_gives_the_reason(self):
		names = self._rows(
			self._run(),
			(
				1,
				50,
				{
					"txn_type": "Expense",
					"income_flag": "false",
					"requires_party": 0,
					"resolved_party_type": None,
					"resolved_party": None,
				},
			),
		)

		view = api.row_open_documents(names[1])

		self.assertFalse(view["eligible"])
		self.assertEqual(view["documents"], [])
		self.assertTrue(view["reason"])

	# ── save, item 7 ─────────────────────────────────────────────────────────

	def test_set_row_allocations_saves_and_returns_the_advance(self):
		si = self._sales_invoice(300)
		names = self._rows(self._run(), (1, 500, {}))

		result = api.set_row_allocations(names[1], self._lines((si, 300)))

		self.assertEqual(flt(result["advance"]), 200)
		self.assertEqual(frappe.db.count("Cashew Row Allocation", {"parent": names[1]}), 1)

	def test_set_row_allocations_refusal_names_the_limit(self):
		si = self._sales_invoice(100)
		names = self._rows(self._run(), (1, 500, {}))

		with self.assertRaises(frappe.ValidationError) as ctx:
			api.set_row_allocations(names[1], self._lines((si, 150)))

		self.assertIn("100.00", str(ctx.exception))
		self.assertEqual(frappe.db.count("Cashew Row Allocation", {"parent": names[1]}), 0)

	def test_a_valid_save_clears_a_stale_allocation_error(self):
		si = self._sales_invoice(300)
		names = self._rows(self._run(), (1, 500, {}))
		frappe.db.set_value(ROW_DOCTYPE, names[1], {
			"validation_status": "Error",
			"validation_error_code": "ALLOCATION_INVALID",
			"validation_error_message": "stale",
		})

		api.set_row_allocations(names[1], self._lines((si, 300)))

		status, code = frappe.db.get_value(
			ROW_DOCTYPE, names[1], ["validation_status", "validation_error_code"]
		)
		self.assertEqual((status, code), ("Valid", None))

	def test_set_row_allocations_empty_list_clears(self):
		si = self._sales_invoice(100)
		names = self._rows(self._run(), (1, 500, {}))
		api.set_row_allocations(names[1], self._lines((si, 100)))

		api.set_row_allocations(names[1], "[]")

		self.assertEqual(frappe.db.count("Cashew Row Allocation", {"parent": names[1]}), 0)

	def test_set_row_allocations_refuses_more_than_100_lines(self):
		names = self._rows(self._run(), (1, 500, {}))
		lines = json.dumps(
			[
				{"reference_type": "Sales Invoice", "reference_name": f"X-{i}", "allocated_amount": 1}
				for i in range(101)
			]
		)
		with self.assertRaises(frappe.ValidationError) as ctx:
			api.set_row_allocations(names[1], lines)
		self.assertIn("100", str(ctx.exception))

	def test_set_row_allocations_refuses_bad_json(self):
		names = self._rows(self._run(), (1, 500, {}))
		with self.assertRaises(frappe.ValidationError):
			api.set_row_allocations(names[1], "{not json")
		with self.assertRaises(frappe.ValidationError):
			api.set_row_allocations(names[1], json.dumps([{"reference_type": "Sales Invoice"}]))

	# ── item 12: status and posted guards ────────────────────────────────────

	def test_set_row_allocations_refuses_a_run_status_without_row_fixes(self):
		si = self._sales_invoice(100)
		run = self._run(status="Completed")
		names = self._rows(run, (1, 500, {}))

		with self.assertRaises(frappe.ValidationError) as ctx:
			api.set_row_allocations(names[1], self._lines((si, 100)))
		self.assertIn("Completed", str(ctx.exception))
		self.assertFalse(api.row_open_documents(names[1])["editable"])

	def test_set_row_allocations_refuses_a_posted_row(self):
		si = self._sales_invoice(100)
		names = self._rows(self._run(), (1, 500, {}))
		frappe.db.set_value(
			ROW_DOCTYPE, names[1], {"posted_doctype": "Journal Entry", "posted_docname": "ACC-JV-F008-X"}
		)

		with self.assertRaises(frappe.ValidationError):
			api.set_row_allocations(names[1], self._lines((si, 100)))
		self.assertFalse(api.row_open_documents(names[1])["editable"])

	# ── summary ──────────────────────────────────────────────────────────────

	def test_run_allocation_summary_shape(self):
		si = self._sales_invoice(300)
		run = self._run()
		names = self._rows(
			run,
			(1, 500, {}),
			(
				2,
				40,
				{
					"txn_type": "Expense",
					"income_flag": "false",
					"requires_party": 0,
					"resolved_party_type": None,
					"resolved_party": None,
				},
			),
		)
		api.set_row_allocations(names[1], self._lines((si, 300)))

		summary = api.run_allocation_summary(run.name)

		self.assertEqual(
			summary[names[1]],
			{
				"eligible": True,
				"count": 1,
				"allocated": 300,
				"advance": 200,
				"currency": "INR",
			},
		)
		self.assertFalse(summary[names[2]]["eligible"])
		self.assertEqual(summary[names[2]]["count"], 0)

	# ── item 10: party change clears ─────────────────────────────────────────

	def test_party_change_clears_allocations_and_reports_the_rows(self):
		si = self._sales_invoice(100)
		run = self._run()
		names = self._rows(run, (1, 500, {}), (2, 500, {}))
		api.set_row_allocations(names[1], self._lines((si, 100)))

		with patch("frappe.db.commit"), patch.object(api, "emit_row_update_batch"):
			result = api.row_explorer_set_party(run.name, "[1, 2]", "Customer", CUSTOMER_2)

		self.assertEqual(result["allocations_cleared"], [1])
		self.assertEqual(frappe.db.count("Cashew Row Allocation", {"parent": names[1]}), 0)

	def test_same_party_keeps_allocations(self):
		si = self._sales_invoice(100)
		run = self._run()
		names = self._rows(run, (1, 500, {}))
		api.set_row_allocations(names[1], self._lines((si, 100)))

		with patch("frappe.db.commit"), patch.object(api, "emit_row_update_batch"):
			result = api.row_explorer_set_party(run.name, "[1]", "Customer", CUSTOMER)

		self.assertEqual(result["allocations_cleared"], [])
		self.assertEqual(frappe.db.count("Cashew Row Allocation", {"parent": names[1]}), 1)

	# ── revalidate ───────────────────────────────────────────────────────────

	def test_revalidate_sets_allocation_invalid_when_the_invoice_is_paid(self):
		si = self._sales_invoice(100)
		run = self._run()
		names = self._rows(run, (1, 500, {}))
		api.set_row_allocations(names[1], self._lines((si, 100)))
		frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"company": COMPANY,
				"posting_date": "2026-11-05",
				"accounts": [
					{"account": "_Test Bank - _TC", "debit_in_account_currency": 100},
					{
						"account": "Debtors - _TC",
						"party_type": "Customer",
						"party": CUSTOMER,
						"credit_in_account_currency": 100,
						"reference_type": "Sales Invoice",
						"reference_name": si,
					},
				],
			}
		).submit()

		with patch("frappe.db.commit"), patch.object(api, "emit_row_update_batch"):
			api.row_explorer_revalidate(run.name, "[1]")

		self.assertEqual(
			frappe.db.get_value(ROW_DOCTYPE, names[1], "validation_error_code"), "ALLOCATION_INVALID"
		)

	# ── refusals: a user without run access ──────────────────────────────────

	def test_row_open_documents_refuses_a_user_without_run_read(self):
		names = self._rows(self._run(), (1, 500, {}))
		frappe.set_user(NO_ROLE_USER)
		with self.assertRaises(frappe.PermissionError):
			api.row_open_documents(names[1])

	def test_set_row_allocations_refuses_a_user_without_run_write(self):
		si = self._sales_invoice(100)
		names = self._rows(self._run(), (1, 500, {}))
		frappe.set_user(NO_ROLE_USER)
		with self.assertRaises(frappe.PermissionError):
			api.set_row_allocations(names[1], self._lines((si, 100)))
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count("Cashew Row Allocation", {"parent": names[1]}), 0)

	def test_run_allocation_summary_refuses_a_user_without_run_read(self):
		run = self._run()
		frappe.set_user(NO_ROLE_USER)
		with self.assertRaises(frappe.PermissionError):
			api.run_allocation_summary(run.name)
