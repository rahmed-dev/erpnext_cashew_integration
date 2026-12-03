"""f015: Cashew Import Row as a standalone DocType linked to its run.

Covers the c001 Tests section (items 1, 3, 4, 6, 7, 9 of the f015 Brief) and a
refusal test for each whitelisted method that `fx fb endpoints -f f015` names.

Every record is made by this class and rolled back with the test transaction.
The patch test runs inside a savepoint and asserts only on rows it made.

Run (dev site only, never production):
    fx fb bench run-tests --module cashew_integration.tests.test_import_row_standalone
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from cashew_integration import api
from cashew_integration.cashew_integration.doctype.cashew_import_row.cashew_import_row import (
	ROW_DOCTYPE,
	get_run_rows,
	insert_run_rows,
	row_to_dict,
)

RUN_DOCTYPE = "Cashew Import Run"
NO_ROLE_USER = "f015-norole@example.com"
ACCOUNTANT_USER = "f015-accountant@example.com"
PARTY = "_Test f015 Cashew Party"


class TestImportRowStandalone(IntegrationTestCase):
	"""Frappe rolls the test transaction back once per class, not after each test."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.company = frappe.db.get_value("Company", {}, "name")
		if not cls.company:
			raise cls.failureException("the test site needs one Company")
		cls.currency = frappe.get_cached_value("Company", cls.company, "default_currency")
		cls._user(NO_ROLE_USER, [])
		cls._user(ACCOUNTANT_USER, ["Accountant"])
		if not frappe.db.exists("Customer", PARTY):
			frappe.get_doc(
				{
					"doctype": "Customer",
					"customer_name": PARTY,
					"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}, "name")
					or "All Customer Groups",
					"territory": frappe.db.get_value("Territory", {"is_group": 0}, "name")
					or "All Territories",
				}
			).insert(ignore_permissions=True)

	@classmethod
	def _user(cls, email, roles):
		if not frappe.db.exists("User", email):
			user = frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": email.split("@")[0],
					"send_welcome_email": 0,
				}
			).insert(ignore_permissions=True)
			if roles:
				user.add_roles(*roles)

	def setUp(self):
		frappe.set_user("Administrator")

	# ── fixtures ──────────────────────────────────────────────────────────────

	def _run(self, status="Parsed"):
		run = frappe.get_doc(
			{
				"doctype": RUN_DOCTYPE,
				"company": self.company,
				"source_type": "CSV",
				"source_file": "/private/files/f015-test.csv",
			}
		)
		run.insert(ignore_permissions=True, ignore_mandatory=True)
		# validate() forces a new run to Draft; set the state under test after.
		if status != "Draft":
			frappe.db.set_value(RUN_DOCTYPE, run.name, "status", status)
			run.reload()
		return run

	def _row(self, row_idx, **over):
		row = {
			"row_idx": row_idx,
			"source_hash": f"f015-hash-{frappe.generate_hash(length=8)}",
			"raw_account": "Wallet",
			"txn_date": "2026-11-01",
			"month_key": "2026-11",
			"raw_amount": 100,
			"source_currency": self.currency,
			"company_currency": self.currency,
			"txn_type": "Expense",
			"category": "Food",
			"validation_status": "Valid",
		}
		row.update(over)
		return row

	# ── item 1: order and backfill ────────────────────────────────────────────

	def test_get_run_rows_returns_rows_in_row_idx_order(self):
		run = self._run()
		insert_run_rows(run.name, [self._row(3), self._row(1), self._row(2)])

		self.assertEqual([r.row_idx for r in get_run_rows(run.name)], [1, 2, 3])

	def test_insert_run_rows_sets_import_run_on_each_row(self):
		run = self._run()
		insert_run_rows(run.name, [self._row(1), self._row(2)])

		self.assertEqual(frappe.db.count(ROW_DOCTYPE, {"import_run": run.name}), 2)

	def test_patch_fills_import_run_from_parent_and_is_idempotent(self):
		if not frappe.db.has_column(ROW_DOCTYPE, "parent"):
			self.skipTest("fresh site: no legacy parent column, the patch returns at once")
		from cashew_integration.patches.v1_1.backfill_import_row_run import execute

		run = self._run()
		insert_run_rows(run.name, [self._row(1)])
		row_name = get_run_rows(run.name)[0].name
		# The legacy shape: parent set, import_run empty. DML only (no DDL, no commit).
		frappe.db.sql(
			"UPDATE `tabCashew Import Row` SET parent = %s, import_run = NULL WHERE name = %s",
			(run.name, row_name),
		)

		with patch("frappe.db.commit"), patch("frappe.log_error"), patch("builtins.print"):
			frappe.db.savepoint("f015_patch_test")
			execute()
			self.assertEqual(frappe.db.get_value(ROW_DOCTYPE, row_name, "import_run"), run.name)
			modified = frappe.db.get_value(ROW_DOCTYPE, row_name, "modified")
			execute()
			self.assertEqual(frappe.db.get_value(ROW_DOCTYPE, row_name, "import_run"), run.name)
			self.assertEqual(frappe.db.get_value(ROW_DOCTYPE, row_name, "modified"), modified)
			frappe.db.rollback(save_point="f015_patch_test")

	# ── item 3: Connections tab ───────────────────────────────────────────────

	def test_run_dashboard_lists_rows_by_import_run(self):
		data = frappe.get_meta(RUN_DOCTYPE).get_dashboard_data()

		self.assertEqual(data.fieldname, "import_run")
		items = [i for t in data.transactions for i in t.get("items", [])]
		self.assertIn(ROW_DOCTYPE, items)

	# ── item 4: parse keeps Frappe's field checks; one row-to-dict helper ─────

	def test_insert_run_rows_rejects_a_select_value_not_in_options(self):
		run = self._run()

		with self.assertRaises(frappe.ValidationError):
			insert_run_rows(run.name, [self._row(1, txn_type="Not A Type")])

	def test_row_to_dict_gives_the_same_keys_for_dict_and_document(self):
		run = self._run()
		insert_run_rows(run.name, [self._row(1)])
		as_dict_row = get_run_rows(run.name)[0]
		as_doc_row = frappe.get_doc(ROW_DOCTYPE, as_dict_row.name)

		self.assertEqual(set(row_to_dict(as_dict_row)), set(row_to_dict(as_doc_row)))
		self.assertIn("import_run", row_to_dict(as_dict_row))

	# ── item 6: discard deletes the rows; a blocked status keeps them ─────────

	def test_delete_of_a_parsed_run_deletes_its_rows(self):
		run = self._run("Parsed")
		insert_run_rows(run.name, [self._row(1), self._row(2)])

		frappe.delete_doc(RUN_DOCTYPE, run.name)

		self.assertFalse(frappe.db.exists(RUN_DOCTYPE, run.name))
		self.assertEqual(frappe.db.count(ROW_DOCTYPE, {"import_run": run.name}), 0)

	def test_delete_of_a_completed_run_throws_and_keeps_its_rows(self):
		run = self._run("Completed")
		insert_run_rows(run.name, [self._row(1)])

		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc(RUN_DOCTYPE, run.name)

		self.assertEqual(frappe.db.count(ROW_DOCTYPE, {"import_run": run.name}), 1)

	# ── item 7: a row fix writes every target row to the database ─────────────

	def test_row_explorer_set_party_writes_both_rows(self):
		run = self._run("Parsed")
		insert_run_rows(
			run.name,
			[
				self._row(1, txn_type="Loan Receivable"),
				self._row(2, txn_type="Loan Receivable"),
			],
		)

		with patch("frappe.db.commit"), patch.object(api, "emit_row_update_batch"):
			api.row_explorer_set_party(run.name, [1, 2], "Customer", PARTY)

		for r in get_run_rows(run.name):
			self.assertEqual(
				frappe.db.get_value(ROW_DOCTYPE, r.name, ["resolved_party_type", "resolved_party"]),
				("Customer", PARTY),
			)

	# ── item 9: row DocPerm is read-only, for the run's roles only ────────────

	def test_user_without_role_cannot_list_rows(self):
		frappe.set_user(NO_ROLE_USER)

		with self.assertRaises(frappe.PermissionError):
			frappe.get_list(ROW_DOCTYPE, filters={"import_run": "any"})

	def test_accountant_reads_a_row(self):
		run = self._run()
		insert_run_rows(run.name, [self._row(1)])
		frappe.set_user(ACCOUNTANT_USER)

		rows = frappe.get_list(ROW_DOCTYPE, filters={"import_run": run.name}, pluck="name")

		self.assertEqual(len(rows), 1)

	def test_accountant_cannot_save_a_row(self):
		run = self._run()
		insert_run_rows(run.name, [self._row(1)])
		row_name = get_run_rows(run.name)[0].name
		frappe.set_user(ACCOUNTANT_USER)
		doc = frappe.get_doc(ROW_DOCTYPE, row_name)
		doc.category = "Changed"

		with self.assertRaises(frappe.PermissionError):
			doc.save()

	def test_accountant_cannot_delete_a_row(self):
		run = self._run()
		insert_run_rows(run.name, [self._row(1)])
		row_name = get_run_rows(run.name)[0].name
		frappe.set_user(ACCOUNTANT_USER)

		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc(ROW_DOCTYPE, row_name)

	# ── refusal tests: whitelisted methods that read or write rows ────────────

	def _refused(self, method, *args):
		run = self._run("Parsed")
		frappe.set_user(NO_ROLE_USER)
		with self.assertRaises(frappe.PermissionError):
			method(run.name, *args)

	def test_parse_and_preview_refuses_a_user_without_access(self):
		self._refused(api.parse_and_preview)

	def test_validate_import_refuses_a_user_without_access(self):
		self._refused(api.validate_import)

	def test_arm_import_refuses_a_user_without_access(self):
		self._refused(api.arm_import)

	def test_queue_run_refuses_a_user_without_access(self):
		self._refused(api.queue_run)

	def test_row_explorer_load_refuses_a_user_without_access(self):
		self._refused(api.row_explorer_load)

	def test_row_explorer_set_party_refuses_a_user_without_access(self):
		self._refused(api.row_explorer_set_party, [1], "Customer", PARTY)

	def test_row_explorer_set_account_refuses_a_user_without_access(self):
		self._refused(api.row_explorer_set_account, [1])

	def test_row_explorer_revalidate_refuses_a_user_without_access(self):
		self._refused(api.row_explorer_revalidate)
