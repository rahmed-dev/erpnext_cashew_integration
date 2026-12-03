"""f008 c001: allocation engine and allocated posting.

Covers the c001 Tests section: items 2, 3, 4, 5, 6, 7, 8, 9, 11 and 13 of the f008
Brief, the double hold on one loan JE (one run and two runs), the cross-currency
run summary and the missing Exchange Gain / Loss account. The c001 resync tests
live here too, because tests/test_resync.py fails on the base commit (Price List
"Standard Buying" setup error).

Every record is made by this class on `_Test Company` (INR, with USD receivable
accounts) and rolled back with the test transaction. No ERPNext test module is
imported. Currency Exchange records are made first, so no rate lookup calls the
network.

Run (dev site only):
    fx fb bench run-tests --module cashew_integration.tests.test_allocation
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt

from cashew_integration.cashew_integration.doctype.cashew_import_row.cashew_import_row import (
	ROW_DOCTYPE,
	delete_run_rows,
	get_run_rows,
	insert_run_rows,
	row_to_dict,
)
from cashew_integration.importer import allocation
from cashew_integration.importer.posting import post_row
from cashew_integration.importer.resync import screen_resyncs
from cashew_integration.importer.validation import validate_rows_at_queue_time

COMPANY = "_Test Company"
RUN_DOCTYPE = "Cashew Import Run"
DATE = "2026-11-10"
BANK_INR = "_Test Bank - _TC"
BANK_USD = "_Test Bank USD - _TC"
RECV_USD = "_Test Receivable USD - _TC"
LOAN_ACCOUNT = "_Test Receivable - _TC"
INCOME = "Sales - _TC"
EXPENSE = "Cost of Goods Sold - _TC"
CC = "Main - _TC"

CUSTOMER = "_Test f008 Customer INR"
CUSTOMER_USD = "_Test f008 Customer USD"
SUPPLIER = "_Test f008 Supplier INR"
LOAN_CUSTOMER = "_Test f008 Loan Customer"
ITEM = "_Test f008 Service"


class TestAllocation(IntegrationTestCase):
	"""Frappe rolls the test transaction back once per class, not after each test."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		if not frappe.db.exists("Company", COMPANY):
			raise cls.failureException(f"the test site needs Company {COMPANY}")
		cls.customer_group = frappe.db.get_value("Customer Group", {"is_group": 0}, "name")
		cls.territory = frappe.db.get_value("Territory", {"is_group": 0}, "name")
		cls.supplier_group = frappe.db.get_value("Supplier Group", {"is_group": 0}, "name")
		cls._customer(CUSTOMER)
		cls._customer(CUSTOMER_USD, currency="USD", account=RECV_USD)
		cls._customer(LOAN_CUSTOMER)
		if not frappe.db.exists("Supplier", SUPPLIER):
			frappe.get_doc(
				{
					"doctype": "Supplier",
					"supplier_name": SUPPLIER,
					"supplier_group": cls.supplier_group,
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
			for selling in (1, 0):
				name = f"_Test f008 {'Selling' if selling else 'Buying'} {currency}"
				if not frappe.db.exists("Price List", name):
					frappe.get_doc(
						{
							"doctype": "Price List",
							"price_list_name": name,
							"currency": currency,
							"selling": selling,
							"buying": 1 - selling,
							"enabled": 1,
						}
					).insert(ignore_permissions=True)
		# USD -> INR on the row date: 85. The USD invoices below book at 80.
		existing = frappe.db.get_value(
			"Currency Exchange", {"from_currency": "USD", "to_currency": "INR", "date": DATE}, "exchange_rate"
		)
		if existing is None:
			frappe.get_doc(
				{
					"doctype": "Currency Exchange",
					"date": DATE,
					"from_currency": "USD",
					"to_currency": "INR",
					"exchange_rate": 85,
					"for_buying": 1,
					"for_selling": 1,
				}
			).insert(ignore_permissions=True)
		elif flt(existing) != 85:
			raise cls.failureException(
				f"the site has a USD-INR rate of {existing} on {DATE}; the test needs 85"
			)

	@classmethod
	def _customer(cls, name, currency=None, account=None):
		if frappe.db.exists("Customer", name):
			return
		doc = {
			"doctype": "Customer",
			"customer_name": name,
			"customer_group": cls.customer_group,
			"territory": cls.territory,
		}
		if currency:
			doc["default_currency"] = currency
		if account:
			doc["accounts"] = [{"company": COMPANY, "account": account}]
		frappe.get_doc(doc).insert(ignore_permissions=True)

	def setUp(self):
		frappe.set_user("Administrator")

	# ── fixtures ──────────────────────────────────────────────────────────────

	def _sales_invoice(self, amount, customer=CUSTOMER, currency="INR", rate=1.0, debit_to=None):
		si = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": COMPANY,
				"customer": customer,
				"posting_date": "2026-11-01",
				"set_posting_time": 1,
				"due_date": "2026-11-30",
				"currency": currency,
				"conversion_rate": rate,
				"selling_price_list": f"_Test f008 Selling {currency}",
				"plc_conversion_rate": rate,
				"debit_to": debit_to or ("Debtors - _TC" if currency == "INR" else RECV_USD),
				"ignore_pricing_rule": 1,
				"cost_center": CC,
				"items": [
					{"item_code": ITEM, "qty": 1, "rate": amount, "income_account": INCOME, "cost_center": CC}
				],
			}
		)
		si.flags.dont_auto_add_taxes = True  # the site has a default 15% tax template
		si.insert(ignore_permissions=True)
		si.submit()
		return si.name

	def _purchase_invoice(self, amount):
		pi = frappe.get_doc(
			{
				"doctype": "Purchase Invoice",
				"company": COMPANY,
				"supplier": SUPPLIER,
				"posting_date": "2026-11-01",
				"set_posting_time": 1,
				"due_date": "2026-11-30",
				"bill_no": frappe.generate_hash(length=8),
				"currency": "INR",
				"conversion_rate": 1,
				"buying_price_list": "_Test f008 Buying INR",
				"credit_to": "Creditors - _TC",
				"ignore_pricing_rule": 1,
				"cost_center": CC,
				"items": [
					{
						"item_code": ITEM,
						"qty": 1,
						"rate": amount,
						"expense_account": EXPENSE,
						"cost_center": CC,
					}
				],
			}
		)
		pi.flags.dont_auto_add_taxes = True
		pi.insert(ignore_permissions=True)
		pi.submit()
		return pi.name

	def _loan_je(self, amount):
		"""The loan given: Dr loan account (party) / Cr bank."""
		je = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"company": COMPANY,
				"posting_date": "2026-11-01",
				"accounts": [
					{
						"account": LOAN_ACCOUNT,
						"party_type": "Customer",
						"party": LOAN_CUSTOMER,
						"debit_in_account_currency": amount,
					},
					{"account": BANK_INR, "credit_in_account_currency": amount},
				],
			}
		)
		je.insert(ignore_permissions=True)
		je.submit()
		return je.name

	def _run(self, status="Parsed"):
		run = frappe.get_doc(
			{
				"doctype": RUN_DOCTYPE,
				"company": COMPANY,
				"source_type": "CSV",
				"source_file": "/private/files/f008-test.csv",
			}
		)
		run.insert(ignore_permissions=True, ignore_mandatory=True)
		if status != "Draft":
			frappe.db.set_value(RUN_DOCTYPE, run.name, "status", status)
			run.reload()
		return run

	def _row(self, row_idx, amount, **over):
		row = {
			"row_idx": row_idx,
			"source_hash": f"f008-{frappe.generate_hash(length=10)}",
			"raw_account": "Bank",
			"txn_date": DATE,
			"month_key": "2026-11",
			"raw_amount": amount,
			"source_currency": "INR",
			"company_currency": "INR",
			"exchange_rate": 1,
			"base_amount": amount,
			"txn_type": "Income",
			"income_flag": "true",
			"category": "Sales",
			"title": "f008 test",
			"resolved_route": "Journal Entry",
			"requires_party": 1,
			"resolved_account": INCOME,
			"resolved_erp_account": BANK_INR,
			"resolved_party_type": "Customer",
			"resolved_party": CUSTOMER,
			"validation_status": "Valid",
		}
		row.update(over)
		return row

	def _rows(self, run, *rows):
		insert_run_rows(run.name, list(rows))
		return {r.row_idx: r.name for r in get_run_rows(run.name)}

	def _dicts(self, run):
		dicts = [row_to_dict(r) for r in get_run_rows(run.name)]
		allocation.attach_allocations(dicts)
		return {d["row_idx"]: d for d in dicts}

	def _post(self, run, row_idx):
		run.reload()
		return post_row(self._dicts(run)[row_idx], run)

	@staticmethod
	def _alloc(doctype, name, amount):
		return {"reference_type": doctype, "reference_name": name, "allocated_amount": amount}

	@staticmethod
	def _je_lines(je_name):
		return frappe.get_all(
			"Journal Entry Account",
			filters={"parent": je_name},
			fields=[
				"account",
				"party",
				"reference_type",
				"reference_name",
				"is_advance",
				"debit_in_account_currency",
				"credit_in_account_currency",
				"debit",
				"credit",
				"exchange_rate",
			],
			order_by="idx asc",
		)

	# ── item 2: full allocation ──────────────────────────────────────────────

	def test_full_allocation_pays_the_invoice_and_books_no_income(self):
		si = self._sales_invoice(500)
		run = self._run()
		names = self._rows(run, self._row(1, 500))
		allocation.set_row_allocations(names[1], [self._alloc("Sales Invoice", si, 500)])

		_, je = self._post(run, 1)

		self.assertEqual(flt(frappe.db.get_value("Sales Invoice", si, "outstanding_amount")), 0)
		self.assertEqual(frappe.db.get_value("Sales Invoice", si, "status"), "Paid")
		lines = self._je_lines(je)
		self.assertNotIn(INCOME, [ln.account for ln in lines])
		ref = [ln for ln in lines if ln.reference_name == si]
		self.assertEqual(len(ref), 1)
		self.assertEqual(flt(ref[0].credit), 500)
		self.assertEqual(flt(next(ln for ln in lines if ln.account == BANK_INR).debit), 500)

	# ── item 3: split with an advance ────────────────────────────────────────

	def test_split_posts_two_reference_lines_and_an_advance(self):
		si1, si2 = self._sales_invoice(300), self._sales_invoice(400)
		run = self._run()
		names = self._rows(run, self._row(1, 550))
		result = allocation.set_row_allocations(
			names[1],
			[
				self._alloc("Sales Invoice", si1, 300),
				self._alloc("Sales Invoice", si2, 200),
			],
		)
		self.assertEqual(result["advance"], 50)

		_, je = self._post(run, 1)

		lines = self._je_lines(je)
		party = [ln for ln in lines if ln.party == CUSTOMER]
		self.assertEqual(len(party), 3)
		advance = [ln for ln in party if not ln.reference_name]
		self.assertEqual(len(advance), 1)
		self.assertEqual(flt(advance[0].credit), 50)
		self.assertEqual(advance[0].is_advance, "Yes")
		self.assertEqual(flt(frappe.db.get_value("Sales Invoice", si1, "outstanding_amount")), 0)
		self.assertEqual(flt(frappe.db.get_value("Sales Invoice", si2, "outstanding_amount")), 200)
		# The 50 is an unallocated advance in the Payment Ledger (Payment Reconciliation reads it).
		unallocated = frappe.db.sql(
			"""select sum(amount) from `tabPayment Ledger Entry`
			where voucher_no=%s and against_voucher_no=%s and delinked=0""",
			(je, je),
		)[0][0]
		self.assertEqual(flt(unallocated), -50)

	# ── item 4: Purchase Invoice ─────────────────────────────────────────────

	def test_expense_row_pays_a_purchase_invoice(self):
		pi = self._purchase_invoice(250)
		run = self._run()
		names = self._rows(
			run,
			self._row(
				1,
				250,
				txn_type="Expense",
				income_flag="false",
				category="Supplies",
				resolved_account=EXPENSE,
				resolved_party_type="Supplier",
				resolved_party=SUPPLIER,
			),
		)
		allocation.set_row_allocations(names[1], [self._alloc("Purchase Invoice", pi, 250)])

		_, je = self._post(run, 1)

		self.assertEqual(flt(frappe.db.get_value("Purchase Invoice", pi, "outstanding_amount")), 0)
		lines = self._je_lines(je)
		self.assertEqual(flt(next(ln for ln in lines if ln.reference_name == pi).debit), 250)
		self.assertEqual(flt(next(ln for ln in lines if ln.account == BANK_INR).credit), 250)

	# ── item 5: loan repayment ───────────────────────────────────────────────

	def test_loan_repayment_references_the_loan_journal_entry(self):
		loan = self._loan_je(1000)
		run = self._run()
		row = self._row(
			1,
			1000,
			txn_type="Loan Receivable",
			income_flag="true",
			category="Loan",
			resolved_route="Loan Receivable JE",
			resolved_account=LOAN_ACCOUNT,
			resolved_party=LOAN_CUSTOMER,
		)
		names = self._rows(run, row)
		docs = allocation.list_open_documents(row_to_dict(frappe.get_doc(ROW_DOCTYPE, names[1])), COMPANY)
		self.assertIn(loan, [d["reference_name"] for d in docs])
		allocation.set_row_allocations(names[1], [self._alloc("Journal Entry", loan, 1000)])

		_, je = self._post(run, 1)

		ref = [ln for ln in self._je_lines(je) if ln.reference_name == loan]
		self.assertEqual(len(ref), 1)
		self.assertEqual(flt(ref[0].credit), 1000)
		row_dict = row_to_dict(frappe.get_doc(ROW_DOCTYPE, names[1]))
		row_dict["_allocations"] = []
		self.assertNotIn(
			loan, [d["reference_name"] for d in allocation.list_open_documents(row_dict, COMPANY)]
		)

	# ── item 6: cross currency ───────────────────────────────────────────────

	def test_cross_currency_full_allocation_books_the_exchange_gain(self):
		# USD invoice at 80; INR bank row of 8500 on a date whose rate is 85 -> 100 USD.
		si = self._sales_invoice(100, customer=CUSTOMER_USD, currency="USD", rate=80)
		run = self._run()
		names = self._rows(run, self._row(1, 8500, resolved_party=CUSTOMER_USD))
		allocation.set_row_allocations(names[1], [self._alloc("Sales Invoice", si, 100)])

		_, je = self._post(run, 1)

		self.assertEqual(flt(frappe.db.get_value("Sales Invoice", si, "outstanding_amount")), 0)
		lines = self._je_lines(je)
		ref = next(ln for ln in lines if ln.reference_name == si)
		self.assertEqual(flt(ref.credit_in_account_currency), 100)
		self.assertEqual(flt(ref.exchange_rate), 80)
		gain = [ln for ln in lines if ln.account == "Exchange Gain/Loss - _TC"]
		self.assertEqual(len(gain), 1)
		self.assertEqual(flt(gain[0].credit), 500)

	def test_cross_currency_partial_allocation_posts_advance_at_the_row_date_rate(self):
		si = self._sales_invoice(100, customer=CUSTOMER_USD, currency="USD", rate=80)
		run = self._run()
		names = self._rows(run, self._row(1, 8500, resolved_party=CUSTOMER_USD))
		allocation.set_row_allocations(names[1], [self._alloc("Sales Invoice", si, 60)])

		_, je = self._post(run, 1)

		lines = self._je_lines(je)
		advance = next(ln for ln in lines if ln.party == CUSTOMER_USD and not ln.reference_name)
		self.assertEqual(flt(advance.credit_in_account_currency), 40)
		self.assertEqual(flt(advance.exchange_rate), 85)
		gain = next(ln for ln in lines if ln.account == "Exchange Gain/Loss - _TC")
		self.assertEqual(flt(gain.credit), 300)  # 60 x (85 - 80)
		self.assertEqual(flt(frappe.db.get_value("Sales Invoice", si, "outstanding_amount")), 40)

	def test_usd_bank_row_on_usd_invoice_books_the_rate_difference(self):
		si = self._sales_invoice(100, customer=CUSTOMER_USD, currency="USD", rate=80)
		run = self._run()
		names = self._rows(
			run,
			self._row(
				1,
				100,
				source_currency="USD",
				exchange_rate=85,
				base_amount=8500,
				resolved_erp_account=BANK_USD,
				resolved_party=CUSTOMER_USD,
			),
		)
		allocation.set_row_allocations(names[1], [self._alloc("Sales Invoice", si, 100)])

		_, je = self._post(run, 1)

		self.assertEqual(flt(frappe.db.get_value("Sales Invoice", si, "outstanding_amount")), 0)
		gain = next(ln for ln in self._je_lines(je) if ln.account == "Exchange Gain/Loss - _TC")
		self.assertEqual(flt(gain.credit), 500)

	def test_run_summary_gives_party_currency_amounts_for_a_cross_currency_row(self):
		si = self._sales_invoice(100, customer=CUSTOMER_USD, currency="USD", rate=80)
		run = self._run()
		names = self._rows(run, self._row(1, 8500, resolved_party=CUSTOMER_USD), self._row(2, 10))
		allocation.set_row_allocations(names[1], [self._alloc("Sales Invoice", si, 60)])

		summary = allocation.run_allocation_summary(run.name, COMPANY)

		self.assertEqual(
			summary[names[1]],
			{
				"eligible": True,
				"count": 1,
				"allocated": 60,
				"advance": 40,
				"currency": "USD",
			},
		)
		self.assertEqual(summary[names[2]]["count"], 0)
		self.assertTrue(summary[names[2]]["eligible"])

	def test_missing_exchange_gain_loss_account_names_the_setting(self):
		lines = [
			{
				"account": BANK_INR,
				"account_currency": "INR",
				"exchange_rate": 1,
				"debit_in_account_currency": 8500,
			},
			{
				"account": RECV_USD,
				"account_currency": "USD",
				"exchange_rate": 80,
				"credit_in_account_currency": 100,
			},
		]
		frappe.db.set_value("Company", COMPANY, "exchange_gain_loss_account", None)
		frappe.clear_document_cache("Company", COMPANY)
		try:
			with self.assertRaises(allocation.AllocationError) as ctx:
				allocation.exchange_difference_line(lines, COMPANY)
		finally:
			frappe.db.set_value("Company", COMPANY, "exchange_gain_loss_account", "Exchange Gain/Loss - _TC")
			frappe.clear_document_cache("Company", COMPANY)
		self.assertIn("Exchange Gain / Loss Account", str(ctx.exception))

	# ── item 7: check_allocations refusals ───────────────────────────────────

	def _check(self, lines, amount=500, **over):
		run = self._run()
		names = self._rows(run, self._row(1, amount, **over))
		row = row_to_dict(frappe.get_doc(ROW_DOCTYPE, names[1]))
		row["_row_name"] = names[1]
		return allocation.check_allocations(row, lines, COMPANY)

	def test_refuses_more_than_the_document_outstanding(self):
		si = self._sales_invoice(100)
		errors = self._check([self._alloc("Sales Invoice", si, 150)])
		self.assertEqual(len(errors), 1)
		self.assertIn("100.00", errors[0])

	def test_refuses_a_total_above_the_row_amount(self):
		si1, si2 = self._sales_invoice(300), self._sales_invoice(300)
		errors = self._check([self._alloc("Sales Invoice", si1, 300), self._alloc("Sales Invoice", si2, 250)])
		self.assertEqual(len(errors), 1)
		self.assertIn("500.00", errors[0])

	def test_refuses_zero_negative_duplicate_and_foreign_documents(self):
		si = self._sales_invoice(100)
		other = self._sales_invoice(100, customer=LOAN_CUSTOMER)
		self.assertTrue(self._check([self._alloc("Sales Invoice", si, 0)]))
		self.assertTrue(self._check([self._alloc("Sales Invoice", si, -5)]))
		self.assertTrue(
			self._check([self._alloc("Sales Invoice", si, 10), self._alloc("Sales Invoice", si, 10)])
		)
		self.assertTrue(self._check([self._alloc("Sales Invoice", other, 10)]))
		self.assertTrue(self._check([self._alloc("Purchase Invoice", si, 10)]))

	def test_refuses_a_row_that_cannot_allocate(self):
		si = self._sales_invoice(100)
		errors = self._check(
			[self._alloc("Sales Invoice", si, 10)], txn_type="Transfer", resolved_route="Transfer JV"
		)
		self.assertTrue(errors)
		self.assertIn("cannot allocate", errors[0])

	def test_empty_lines_are_valid(self):
		self.assertEqual(self._check([]), [])

	# ── held elsewhere: two rows on one loan JE ──────────────────────────────

	def _loan_row(self, row_idx, amount):
		return self._row(
			row_idx,
			amount,
			txn_type="Loan Receivable",
			income_flag="true",
			category="Loan",
			resolved_route="Loan Receivable JE",
			resolved_account=LOAN_ACCOUNT,
			resolved_party=LOAN_CUSTOMER,
		)

	def _write_lines(self, row_name, lines):
		"""Write lines past the save check, as two concurrent saves could."""
		doc = frappe.get_doc(ROW_DOCTYPE, row_name)
		for line in lines:
			doc.append("allocations", dict(line, account_currency="INR"))
		doc.save(ignore_permissions=True)

	def test_second_row_on_the_same_loan_in_one_run_is_invalid(self):
		loan = self._loan_je(1000)
		run = self._run()
		names = self._rows(run, self._loan_row(1, 1000), self._loan_row(2, 1000))
		allocation.set_row_allocations(names[1], [self._alloc("Journal Entry", loan, 1000)])
		# The save refuses the second row ...
		with self.assertRaises(frappe.ValidationError):
			allocation.set_row_allocations(names[2], [self._alloc("Journal Entry", loan, 1000)])
		# ... and queue time catches lines that got past it.
		self._write_lines(names[2], [self._alloc("Journal Entry", loan, 1000)])
		rows = [row_to_dict(r) for r in get_run_rows(run.name)]
		validate_rows_at_queue_time(rows)
		codes = {r["row_idx"]: r.get("validation_error_code") for r in rows}
		self.assertIn("ALLOCATION_INVALID", codes.values())

	def test_second_row_on_the_same_loan_in_another_run_is_refused(self):
		loan = self._loan_je(1000)
		run1, run2 = self._run(), self._run()
		n1 = self._rows(run1, self._loan_row(1, 1000))
		n2 = self._rows(run2, self._loan_row(1, 1000))
		allocation.set_row_allocations(n1[1], [self._alloc("Journal Entry", loan, 1000)])
		with self.assertRaises(frappe.ValidationError) as ctx:
			allocation.set_row_allocations(n2[1], [self._alloc("Journal Entry", loan, 600)])
		self.assertIn("held by other unposted rows", str(ctx.exception))

	def test_a_completed_run_holds_nothing(self):
		loan = self._loan_je(1000)
		run1, run2 = self._run(), self._run()
		n1 = self._rows(run1, self._loan_row(1, 1000))
		allocation.set_row_allocations(n1[1], [self._alloc("Journal Entry", loan, 1000)])
		frappe.db.set_value(RUN_DOCTYPE, run1.name, "status", "Reverted")
		n2 = self._rows(run2, self._loan_row(1, 1000))
		allocation.set_row_allocations(n2[1], [self._alloc("Journal Entry", loan, 1000)])
		self.assertEqual(frappe.db.count("Cashew Row Allocation", {"parent": n2[1]}), 1)

	# ── item 8: no allocation, no change ─────────────────────────────────────

	def test_row_without_allocations_posts_the_income_line(self):
		run = self._run()
		self._rows(run, self._row(1, 120, requires_party=0, resolved_party_type=None, resolved_party=None))

		_, je = self._post(run, 1)

		lines = self._je_lines(je)
		self.assertEqual({ln.account for ln in lines}, {INCOME, BANK_INR})
		self.assertFalse(any(ln.reference_name for ln in lines))

	# ── item 9: revert ───────────────────────────────────────────────────────

	def test_cancel_of_the_posted_entry_restores_the_outstanding(self):
		si = self._sales_invoice(400)
		run = self._run()
		names = self._rows(run, self._row(1, 400))
		allocation.set_row_allocations(names[1], [self._alloc("Sales Invoice", si, 400)])
		_, je = self._post(run, 1)
		self.assertEqual(flt(frappe.db.get_value("Sales Invoice", si, "outstanding_amount")), 0)

		frappe.get_doc("Journal Entry", je).cancel()

		self.assertEqual(flt(frappe.db.get_value("Sales Invoice", si, "outstanding_amount")), 400)

	# ── item 13: paid elsewhere between pick and post ────────────────────────

	def test_invoice_paid_elsewhere_fails_that_row_only(self):
		si = self._sales_invoice(300)
		run = self._run()
		names = self._rows(
			run,
			self._row(1, 300),
			self._row(2, 50, requires_party=0, resolved_party_type=None, resolved_party=None),
		)
		allocation.set_row_allocations(names[1], [self._alloc("Sales Invoice", si, 300)])
		frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"company": COMPANY,
				"posting_date": "2026-11-05",
				"accounts": [
					{"account": BANK_INR, "debit_in_account_currency": 300},
					{
						"account": "Debtors - _TC",
						"party_type": "Customer",
						"party": CUSTOMER,
						"credit_in_account_currency": 300,
						"reference_type": "Sales Invoice",
						"reference_name": si,
					},
				],
			}
		).submit()

		with self.assertRaises(frappe.ValidationError):
			self._post(run, 1)
		_, je = self._post(run, 2)
		self.assertTrue(je)

	# ── discard deletes the lines ────────────────────────────────────────────

	def test_delete_run_rows_deletes_allocation_lines(self):
		si = self._sales_invoice(100)
		run = self._run()
		names = self._rows(run, self._row(1, 100))
		allocation.set_row_allocations(names[1], [self._alloc("Sales Invoice", si, 100)])

		delete_run_rows(run.name)

		self.assertEqual(frappe.db.count("Cashew Row Allocation", {"parent": names[1]}), 0)

	# ── item 11: resync refusal ──────────────────────────────────────────────

	def _tagged(self, prior_je):
		return {
			"row_idx": 1,
			"validation_status": "Valid",
			"source_hash": "new",
			"_resync_of": {
				"name": "ROW-OLD",
				"posted_doctype": "Journal Entry",
				"posted_docname": prior_je,
				"import_run": "RUN-OLD",
			},
		}

	def test_resync_refuses_a_prior_entry_that_pays_documents(self):
		si = self._sales_invoice(200)
		run = self._run()
		names = self._rows(run, self._row(1, 200))
		allocation.set_row_allocations(names[1], [self._alloc("Sales Invoice", si, 200)])
		_, je = self._post(run, 1)

		row = self._tagged(je)
		screen_resyncs([row], run)

		self.assertEqual(row["validation_error_code"], "RESYNC_ALLOCATED")
		self.assertIn(je, row["validation_error_message"])
		self.assertIn(si, row["validation_error_message"])
		self.assertIn("RUN-OLD", row["validation_error_message"])

	def test_resync_refuses_an_advance_reconciled_later(self):
		# A plain JE with an unreferenced party line, then a reference added on it,
		# as Payment Reconciliation does.
		je = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"company": COMPANY,
				"posting_date": "2026-11-05",
				"accounts": [
					{"account": BANK_INR, "debit_in_account_currency": 100},
					{
						"account": "Debtors - _TC",
						"party_type": "Customer",
						"party": CUSTOMER,
						"credit_in_account_currency": 100,
						"is_advance": "Yes",
					},
				],
			}
		)
		je.submit()
		si = self._sales_invoice(100)
		frappe.db.set_value(
			"Journal Entry Account",
			je.accounts[1].name,
			{"reference_type": "Sales Invoice", "reference_name": si},
		)

		row = self._tagged(je.name)
		screen_resyncs([row], self._run())

		self.assertEqual(row["validation_error_code"], "RESYNC_ALLOCATED")

	def test_resync_of_an_entry_with_no_reference_still_supersedes(self):
		run = self._run()
		self._rows(run, self._row(1, 70, requires_party=0, resolved_party_type=None, resolved_party=None))
		_, je = self._post(run, 1)

		row = self._tagged(je)
		# _period_closed reads Period Closing Voucher.posting_date, a column v16 does
		# not have (outside f008); the refusal under test runs before it.
		with patch("cashew_integration.importer.resync._period_closed", return_value=None):
			screen_resyncs([row], run)

		self.assertNotEqual(row.get("validation_error_code"), "RESYNC_ALLOCATED")
		self.assertIn("_resync_of", row)
