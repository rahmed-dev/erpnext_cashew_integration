"""f017 c001: the patch that raises the Cashew Import Run naming counter (item 5).

The runs live under the year prefix CASHEW-IMPORT-2099-, which no real run uses.
Each test runs the patch inside a savepoint and rolls it back, and asserts only on
the 2099 prefix and the runs it made. tabSeries is InnoDB, so the rollback also
removes the Series row. print, frappe.db.commit and frappe.log_error are mocked.

Run (dev site only, never production):
    fx fb bench run-tests --module cashew_integration.tests.test_run_series
"""

from datetime import datetime
from unittest.mock import patch

import frappe
from frappe.model.naming import NamingSeries
from frappe.tests import IntegrationTestCase

from cashew_integration.patches.v1_0.raise_import_run_series import execute

RUN_DOCTYPE = "Cashew Import Run"
PREFIX = "CASHEW-IMPORT-2099-"


class TestRaiseImportRunSeries(IntegrationTestCase):
	"""Frappe rolls the test transaction back once per class, not after each test."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.company = frappe.db.get_value("Company", {}, "name")
		if not cls.company:
			raise cls.failureException("the test site needs one Company")

	def setUp(self):
		frappe.set_user("Administrator")
		if frappe.db.exists(RUN_DOCTYPE, {"name": ("like", PREFIX + "%")}):
			self.skipTest("the site already holds a 2099 run; the test needs that prefix free")

	def _run(self, name=None):
		run = frappe.get_doc(
			{
				"doctype": RUN_DOCTYPE,
				"company": self.company,
				"source_type": "CSV",
				"source_file": "/private/files/f017-series-test.csv",
			}
		)
		run.insert(ignore_permissions=True, ignore_mandatory=True, set_name=name)
		return run.name

	def _counter(self):
		return frappe.db.get_value("Series", PREFIX, "current", order_by="name")

	def _execute(self):
		with patch("frappe.db.commit"), patch("frappe.log_error"), patch("builtins.print"):
			execute()

	def test_missing_series_row_is_raised_and_the_next_run_follows(self):
		frappe.db.savepoint("f017_series_missing")
		try:
			self._run(PREFIX + "000003")
			self._run(PREFIX + "000018")
			self.assertIsNone(self._counter())

			self._execute()
			self.assertEqual(self._counter(), 18)

			# The year comes from Frappe's parser, or ERPNext's when it is installed
			# (naming_series_variables hook); pin both to 2099.
			year_2099 = datetime(2099, 1, 15, 9, 0)
			with (
				patch("frappe.model.naming.now_datetime", return_value=year_2099),
				patch("erpnext.accounts.utils.now_datetime", return_value=year_2099, create=True),
			):
				name = self._run()
			self.assertEqual(name, PREFIX + "000019")
		finally:
			frappe.db.rollback(save_point="f017_series_missing")

	def test_counter_above_the_runs_is_never_lowered(self):
		frappe.db.savepoint("f017_series_higher")
		try:
			self._run(PREFIX + "000018")
			NamingSeries(PREFIX + ".######").update_counter(30)

			self._execute()
			self.assertEqual(self._counter(), 30)
		finally:
			frappe.db.rollback(save_point="f017_series_higher")

	def test_second_run_writes_nothing(self):
		frappe.db.savepoint("f017_series_twice")
		try:
			self._run(PREFIX + "000018")
			self._execute()
			self.assertEqual(self._counter(), 18)

			original = NamingSeries.update_counter
			calls = []

			def spy(series, new_count, doc=None):
				calls.append(series.series)
				return original(series, new_count, doc)

			with patch.object(NamingSeries, "update_counter", spy):
				self._execute()
			self.assertNotIn(PREFIX + ".######", calls)
			self.assertEqual(self._counter(), 18)
		finally:
			frappe.db.rollback(save_point="f017_series_twice")

	def test_a_renamed_run_is_skipped(self):
		frappe.db.savepoint("f017_series_renamed")
		try:
			self._run("f017-renamed-run")
			self._run(PREFIX + "000007")

			self._execute()
			self.assertEqual(self._counter(), 7)
		finally:
			frappe.db.rollback(save_point="f017_series_renamed")
