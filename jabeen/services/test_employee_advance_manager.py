"""Unit tests for Jabeen Employee Advance validations and Benefits updates."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from jabeen.services.employee_advance_manager import validate_employee_advance


class TestEmployeeAdvanceManager(IntegrationTestCase):
	def test_advance_amount_within_limit_passes(self):
		doc = SimpleNamespace(
			employee="HR-EMP-0001",
			posting_date="2026-12-20",
			advance_amount=20000,
			currency="SAR",
			repay_unclaimed_amount_from_salary=0,
			custom_number_of_installments=0,
		)
		mock_info = {
			"employee": "HR-EMP-0001",
			"gross_salary": 10000.0,
			"max_advance_amount": 20000.0,
			"multiplier": 2,
			"currency": "SAR",
			"source": "mock",
		}
		with patch(
			"jabeen.services.employee_advance_manager.get_employee_gross_salary",
			return_value=mock_info,
		):
			validate_employee_advance(doc)

	def test_advance_amount_above_two_times_gross_raises(self):
		doc = SimpleNamespace(
			employee="HR-EMP-0001",
			posting_date="2026-12-20",
			advance_amount=20001,
			currency="SAR",
			repay_unclaimed_amount_from_salary=0,
			custom_number_of_installments=0,
		)
		mock_info = {
			"employee": "HR-EMP-0001",
			"gross_salary": 10000.0,
			"max_advance_amount": 20000.0,
			"multiplier": 2,
			"currency": "SAR",
			"source": "mock",
		}
		with patch(
			"jabeen.services.employee_advance_manager.get_employee_gross_salary",
			return_value=mock_info,
		):
			with self.assertRaises(frappe.ValidationError):
				validate_employee_advance(doc)

	def test_installments_max_24_allowed_and_25_blocked(self):
		ok_doc = SimpleNamespace(
			employee="",
			posting_date="2026-12-20",
			advance_amount=0,
			currency="SAR",
			repay_unclaimed_amount_from_salary=1,
			custom_number_of_installments=24,
		)
		validate_employee_advance(ok_doc)

		bad_doc = SimpleNamespace(
			employee="",
			posting_date="2026-12-20",
			advance_amount=0,
			currency="SAR",
			repay_unclaimed_amount_from_salary=1,
			custom_number_of_installments=25,
		)
		with self.assertRaises(frappe.ValidationError):
			validate_employee_advance(bad_doc)

	def test_currency_section_moved_into_more_info_tab(self):
		meta = frappe.get_meta("Employee Advance", cached=False)
		order = [f.fieldname for f in meta.fields if f.fieldname]
		self.assertIn("currency_section", order)
		self.assertIn("custom_more_info_tab", order)
		self.assertGreater(order.index("currency_section"), order.index("custom_more_info_tab"))
		self.assertGreater(order.index("connections_tab"), order.index("currency_section"))
		self.assertEqual(meta.get_field("more_info_section").hidden, 1)
		self.assertIsNone(meta.get_field("custom_connections_tab"))

	def test_police_verification_renamed_to_criminal_record_verification(self):
		meta = frappe.get_meta("Job Offer", cached=False)
		field = meta.get_field("custom_police_verification")
		self.assertIsNotNone(field)
		self.assertEqual(field.label, "Criminal Record Verification")

	def test_get_employee_gross_salary_uses_salary_structure_components(self):
		from jabeen.services.employee_advance_manager import get_employee_gross_salary

		if not frappe.db.exists(
			"Salary Structure Assignment", {"employee": "00001", "docstatus": 1}
		):
			self.skipTest("Employee 00001 SSA not available in this site")

		info = get_employee_gross_salary("00001", "2026-12-20")
		self.assertEqual(info["gross_salary"], 67024.16)
		self.assertEqual(info["max_advance_amount"], 134048.32)
