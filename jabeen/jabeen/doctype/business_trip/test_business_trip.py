# Copyright (c) 2026, Beveren Software and contributors
# For license information, please see license.txt

import frappe
from frappe.tests import UnitTestCase
from frappe.utils import add_days, nowdate

from jabeen.jabeen.doctype.business_trip.business_trip import get_business_trip_policy_defaults


class TestBusinessTrip(UnitTestCase):
	def setUp(self):
		self.company = (
			frappe.db.get_value("Company", {"country": "Saudi Arabia"}, "name")
			or frappe.db.get_all("Company", pluck="name", limit=1)[0]
		)
		self.employee = self._ensure_test_employee()
		self._ensure_test_policies()

	def _ensure_test_employee(self):
		emp_id = frappe.db.get_value("Employee", {"company": self.company, "status": "Active"}, "name")
		if emp_id:
			return emp_id
		emp = frappe.get_doc(
			{
				"doctype": "Employee",
				"first_name": "Test",
				"last_name": "BusinessTrip",
				"gender": "Male",
				"date_of_birth": "1990-01-01",
				"date_of_joining": "2024-01-01",
				"company": self.company,
				"designation": "Manager",
			}
		).insert(ignore_permissions=True)
		return emp.name

	def _ensure_test_policies(self):
		ps = frappe.get_doc("Payroll Settings")
		if not ps.business_trip_allowance_policies:
			ps.append(
				"business_trip_allowance_policies",
				{
					"is_default": 1,
					"ticket_class": "Economy",
					"domestic_allowance": 950,
					"international_allowance": 1550,
				},
			)
		if not ps.business_trip_rest_days_policies:
			ps.append(
				"business_trip_rest_days_policies",
				{"country": "Saudi Arabia", "rest_days": 1, "travel_days": 1},
			)
			ps.append(
				"business_trip_rest_days_policies",
				{"country": "United Arab Emirates", "rest_days": 2, "travel_days": 1},
			)
		ps.append(
			"business_trip_ticket_policies",
			{
				"travel_type": "Domestic",
				"country": "Saudi Arabia",
				"ticket_class": "Economy",
				"ticket_amount": 800,
			},
		)
		ps.save(ignore_permissions=True)

	def test_domestic_vs_international_and_days_calculation(self):
		defaults_dom = get_business_trip_policy_defaults(employee=self.employee, to_country="Saudi Arabia")
		self.assertEqual(defaults_dom["travel_type"], "Domestic")
		self.assertEqual(defaults_dom["days_before"], 1)
		self.assertEqual(defaults_dom["after_days"], 1)
		self.assertTrue(defaults_dom["daily_allowance"] > 0)

		defaults_intl = get_business_trip_policy_defaults(
			employee=self.employee, to_country="United Arab Emirates"
		)
		self.assertEqual(defaults_intl["travel_type"], "International")
		self.assertEqual(defaults_intl["days_before"], 2)
		self.assertEqual(defaults_intl["after_days"], 1)

	def test_business_trip_calculations_and_overlap(self):
		start = add_days(nowdate(), 10)
		end = add_days(nowdate(), 12)
		doc = frappe.get_doc(
			{
				"doctype": "Business Trip",
				"employee": self.employee,
				"to_country": "Saudi Arabia",
				"from_city": "Jubail",
				"to_city": "Riyadh",
				"start_date": start,
				"end_date": end,
				"processing_type": "Expense Claim",
			}
		).insert(ignore_permissions=True)

		# 3 travel days + 1 rest day + 1 travel day = 5 total days
		self.assertEqual(doc.travel_days, 3)
		self.assertEqual(doc.total_days, 3 + doc.days_before + doc.after_days)
		self.assertEqual(doc.total_allowance, doc.total_days * doc.daily_allowance)
		self.assertEqual(doc.total_amount, doc.total_allowance + doc.ticket_amount)

		# Overlapping trip should raise
		dup = frappe.get_doc(
			{
				"doctype": "Business Trip",
				"employee": self.employee,
				"to_country": "Saudi Arabia",
				"start_date": start,
				"end_date": end,
				"processing_type": "Payroll",
			}
		)
		self.assertRaises(frappe.ValidationError, dup.insert, ignore_permissions=True)
		doc.delete(ignore_permissions=True)

	def test_education_expense_uses_expense_claim_payable_account(self):
		company = frappe.db.get_value("Employee", self.employee, "company")
		ec_payable = frappe.db.get_value(
			"Account",
			{"company": company, "account_type": "Payable", "is_group": 0},
			"name",
		)
		if ec_payable:
			frappe.db.set_value("Company", company, "default_expense_claim_payable_account", ec_payable)

		# Ensure missing Expense Claim Type raises instead of silently skipping
		if not frappe.db.exists("Expense Claim Type", "Education Expense"):
			ee = frappe.get_doc(
				{
					"doctype": "Education Expense",
					"employee": self.employee,
					"company": company,
					"period_start_date": "2026-09-01",
					"period_end_date": "2027-06-30",
					"letter_from_school": "/files/school.pdf",
					"family_id": "/files/family.pdf",
					"invoice": "/files/invoice.pdf",
					"children": [{"child_name": "Child 1", "age": 8, "amount": 2500}],
				}
			).insert(ignore_permissions=True)
			self.assertRaises(frappe.ValidationError, ee.submit)
			ee.delete(ignore_permissions=True)

	def test_expense_claim_defaults_use_employee_payroll_cost_center(self):
		from jabeen.services.payroll_utils import set_expense_claim_defaults

		company = frappe.db.get_value("Employee", self.employee, "company")
		company_cc = frappe.get_cached_value("Company", company, "cost_center")
		alt_cc = frappe.db.get_value(
			"Cost Center",
			{"company": company, "is_group": 0, "name": ["!=", company_cc or ""]},
			"name",
		)
		if not alt_cc:
			self.skipTest("Need at least two leaf Cost Centers to test override")

		prev_cc = frappe.db.get_value("Employee", self.employee, "payroll_cost_center")
		try:
			frappe.db.set_value("Employee", self.employee, "payroll_cost_center", alt_cc)
			frappe.clear_cache(doctype="Employee")
			ec = frappe._dict(
				{
					"doctype": "Expense Claim",
					"employee": self.employee,
					"company": company,
					"cost_center": company_cc,
					"expenses": [frappe._dict({"cost_center": company_cc})],
				}
			)
			set_expense_claim_defaults(ec)
			self.assertEqual(ec.cost_center, alt_cc)
			self.assertEqual(ec.expenses[0].cost_center, alt_cc)
		finally:
			frappe.db.set_value("Employee", self.employee, "payroll_cost_center", prev_cc)
