"""f017 c001: the row error guide, its endpoint, and the mapping-only guard.

Covers the c001 Tests section (item 9 of the f017 Brief, and the q1 guard in
row_explorer_set_account), plus the refusal test of get_validation_error_guide.

Every record is made by this class and rolled back with the test transaction.
row_explorer_set_account commits; the test mocks frappe.db.commit so it does not.

Run (dev site only, never production):
    fx fb bench run-tests --module cashew_integration.tests.test_error_guide
"""

import ast
import re
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from cashew_integration import api
from cashew_integration.cashew_integration.doctype.cashew_import_row.cashew_import_row import (
	ROW_DOCTYPE,
	get_run_rows,
	insert_run_rows,
)
from cashew_integration.importer.error_guide import (
	CONTROLS,
	ERROR_GUIDE,
	FALLBACK,
	build_error_guide,
)

RUN_DOCTYPE = "Cashew Import Run"
NO_ROLE_USER = "f017-norole@example.com"
CATEGORY = "_f017 Guard Category"

APP_DIR = Path(__file__).resolve().parent.parent
SETTERS = {"set_row_validation_error", "_error", "_refuse_pair"}
CODE_PATTERN = re.compile(r"^[A-Z][A-Z0-9]*(_[A-Z0-9]+)+$")
# File-level and run-level titles the scan may meet: not row codes.
NOT_ROW_CODES = {
	"SQL_FILE_UNREADABLE",
	"SQL_DATE_WINDOW_INVALID",
	"RUN_CONFIG_MISSING",
	"RUN_BLOCKED_BY_ROW_ERRORS",
	"BUDGET_REOCCURRENCE_UNKNOWN",
	"UNKNOWN_ERROR",
}


def _call_name(node):
	func = node.func
	if isinstance(func, ast.Name):
		return func.id
	if isinstance(func, ast.Attribute):
		return func.attr
	return None


def _is_code_fallback(node):
	"""`x.get("validation_error_code") or "CODE"` — the right side is a code."""
	if not (isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or)):
		return False
	left = node.values[0]
	return (
		isinstance(left, ast.Call)
		and _call_name(left) == "get"
		and left.args
		and isinstance(left.args[0], ast.Constant)
		and left.args[0].value == "validation_error_code"
	)


def scan_row_codes():
	"""Every UPPER_SNAKE code the importer and api.py set on a row."""
	files = [*sorted((APP_DIR / "importer").glob("*.py")), APP_DIR / "api.py"]
	codes = set()
	for path in files:
		tree = ast.parse(path.read_text(), filename=str(path))
		for node in ast.walk(tree):
			if isinstance(node, ast.Call) and _call_name(node) in SETTERS:
				for arg in node.args:
					if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
						if CODE_PATTERN.match(arg.value):
							codes.add(arg.value)
			elif _is_code_fallback(node):
				for value in node.values[1:]:
					if isinstance(value, ast.Constant) and isinstance(value.value, str):
						codes.add(value.value)
	return {c for c in codes if c not in NOT_ROW_CODES and not c.startswith("FILE_")}


class TestErrorGuideTable(IntegrationTestCase):
	"""The static guide: shape and drift guard (item 9)."""

	def test_every_entry_has_the_four_keys_and_an_allowed_control(self):
		for code, entry in ERROR_GUIDE.items():
			with self.subTest(code=code):
				self.assertEqual(set(entry), {"title", "what", "todo", "control"})
				for key in ("title", "what", "todo"):
					self.assertTrue(entry[key].strip(), f"{code}.{key} is empty")
				self.assertIn(entry["control"], CONTROLS)

	def test_the_text_never_shows_the_code_name(self):
		for code, entry in ERROR_GUIDE.items():
			with self.subTest(code=code):
				for key in ("title", "what", "todo"):
					self.assertNotIn(code, entry[key])

	def test_fallback_is_the_general_text_with_no_control(self):
		self.assertEqual(set(FALLBACK), {"title", "what", "todo", "control"})
		self.assertEqual(FALLBACK["title"], "Row error")
		self.assertEqual(FALLBACK["control"], "none")

	def test_build_error_guide_returns_codes_and_fallback(self):
		self.assertEqual(build_error_guide(), {"codes": ERROR_GUIDE, "fallback": FALLBACK})

	def test_the_scan_finds_the_importer_codes(self):
		# A scan that finds nothing would pass the drift guard for no reason.
		found = scan_row_codes()
		for code in ("MISSING_DATE", "CASHEW_ACCOUNT_NOT_MAPPED", "RESYNC_PERIOD_CLOSED", "POSTING_ERROR"):
			self.assertIn(code, found)

	def test_every_row_code_the_importer_sets_has_a_guide_entry(self):
		missing = sorted(scan_row_codes() - set(ERROR_GUIDE))
		self.assertEqual(missing, [], f"row codes with no entry in importer/error_guide.py: {missing}")

	def test_mapping_codes_use_the_mapping_control(self):
		for code in ("CASHEW_ACCOUNT_NOT_MAPPED", "EXTERNAL_ACCOUNT_NOT_MAPPED", "MAPPING_NOT_FOUND"):
			self.assertEqual(ERROR_GUIDE[code]["control"], "mapping")


class TestErrorGuideEndpointAndGuard(IntegrationTestCase):
	"""Frappe rolls the test transaction back once per class, not after each test."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.company = frappe.db.get_value("Company", {}, "name")
		if not cls.company:
			raise cls.failureException("the test site needs one Company")
		cls.currency = frappe.get_cached_value("Company", cls.company, "default_currency")
		cls.leaf = frappe.db.get_value(
			"Account", {"company": cls.company, "is_group": 0, "root_type": "Expense"}, "name"
		)
		cls.group = frappe.db.get_value(
			"Account", {"company": cls.company, "is_group": 1, "root_type": "Expense"}, "name"
		)
		if not (cls.leaf and cls.group):
			raise cls.failureException("the test site needs a leaf and a group Expense account")
		if not frappe.db.exists("User", NO_ROLE_USER):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": NO_ROLE_USER,
					"first_name": "f017-norole",
					"send_welcome_email": 0,
				}
			).insert(ignore_permissions=True)

	def setUp(self):
		frappe.set_user("Administrator")

	def _run(self, status="Parsed"):
		run = frappe.get_doc(
			{
				"doctype": RUN_DOCTYPE,
				"company": self.company,
				"source_type": "CSV",
				"source_file": "/private/files/f017-test.csv",
			}
		)
		run.insert(ignore_permissions=True, ignore_mandatory=True)
		frappe.db.set_value(RUN_DOCTYPE, run.name, "status", status)
		run.reload()
		return run

	def _row(self, row_idx, **over):
		row = {
			"row_idx": row_idx,
			"source_hash": f"f017-hash-{frappe.generate_hash(length=8)}",
			"raw_account": "_f017 Wallet",
			"txn_date": "2026-11-01",
			"month_key": "2026-11",
			"raw_amount": 100,
			"source_currency": self.currency,
			"company_currency": self.currency,
			"txn_type": "Expense",
			"category": CATEGORY,
			"resolved_route": "Journal Entry",
			"requires_party": 0,
			"validation_status": "Error",
		}
		row.update(over)
		return row

	# ── endpoint ──────────────────────────────────────────────────────────────

	def test_get_validation_error_guide_returns_the_guide(self):
		self.assertEqual(api.get_validation_error_guide(), build_error_guide())

	def test_get_validation_error_guide_refuses_a_user_without_access(self):
		frappe.set_user(NO_ROLE_USER)
		with self.assertRaises(frappe.PermissionError):
			api.get_validation_error_guide()

	# ── guard: a row-only account pick never clears a mapping-only code ───────

	def _set_account_on_three_rows(self):
		run = self._run("Parsed")
		insert_run_rows(
			run.name,
			[
				self._row(
					1,
					validation_error_code="CASHEW_ACCOUNT_NOT_MAPPED",
					validation_error_message="Cashew account '_f017 Wallet' is not mapped.",
				),
				self._row(
					2,
					txn_type="External Transfer",
					validation_error_code="EXTERNAL_ACCOUNT_NOT_MAPPED",
					validation_error_message="Partner account is not mapped.",
				),
				self._row(
					3,
					resolved_account=self.group,
					validation_error_code="GROUP_ACCOUNT",
					validation_error_message="Group account.",
				),
			],
		)
		with patch("frappe.db.commit"), patch.object(api, "emit_row_update_batch"):
			result = api.row_explorer_set_account(run.name, [1, 2, 3], account=self.leaf)
		rows = {r.row_idx: r for r in get_run_rows(run.name)}
		return result, rows

	def test_mapping_only_rows_keep_status_and_code(self):
		_result, rows = self._set_account_on_three_rows()
		self.assertEqual(
			(rows[1].validation_status, rows[1].validation_error_code),
			("Error", "CASHEW_ACCOUNT_NOT_MAPPED"),
		)
		self.assertEqual(
			(rows[2].validation_status, rows[2].validation_error_code),
			("Error", "EXTERNAL_ACCOUNT_NOT_MAPPED"),
		)
		self.assertEqual(rows[1].validation_error_message, "Cashew account '_f017 Wallet' is not mapped.")

	def test_mapping_only_rows_still_get_the_override(self):
		_result, rows = self._set_account_on_three_rows()
		self.assertEqual(rows[1].resolved_account, self.leaf)
		self.assertEqual(rows[2].resolved_account, self.leaf)

	def test_group_account_row_in_the_same_call_turns_valid(self):
		_result, rows = self._set_account_on_three_rows()
		self.assertEqual(rows[3].resolved_account, self.leaf)
		self.assertEqual(rows[3].validation_status, "Valid")
		self.assertFalse(rows[3].validation_error_code)

	def test_mapping_only_rows_come_back_in_updated_with_the_code(self):
		result, _rows = self._set_account_on_three_rows()
		by_idx = {u["row_idx"]: u for u in result["updated"]}
		self.assertEqual(set(by_idx), {1, 2, 3})
		self.assertEqual(by_idx[1]["validation_error_code"], "CASHEW_ACCOUNT_NOT_MAPPED")
		self.assertEqual(by_idx[2]["validation_error_code"], "EXTERNAL_ACCOUNT_NOT_MAPPED")
