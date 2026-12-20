"""Unit tests for Sport Club Subscription, 12-month schedule, and Additional Salary deductions."""

import frappe
from frappe.tests import UnitTestCase
from frappe.utils import flt, nowdate


class TestSportClubSubscription(UnitTestCase):
	def setUp(self):
		self.employee = frappe.db.get_value(
			"Salary Structure Assignment",
			{"docstatus": 1, "from_date": ["<=", nowdate()]},
			"employee",
			order_by="from_date desc",
		) or frappe.get_all("Employee", filters={"status": "Active"}, pluck="name", limit=1)[0]
		self.company = frappe.db.get_value("Employee", self.employee, "company")

		for old_sub in frappe.get_all(
			"Sport Club Subscription",
			filters={"employee": self.employee, "docstatus": ["!=", 2]},
			pluck="name",
		):
			doc = frappe.get_doc("Sport Club Subscription", old_sub)
			if doc.docstatus == 1:
				doc.flags.ignore_permissions = True
				doc.cancel()
			frappe.delete_doc("Sport Club Subscription", old_sub, ignore_permissions=True, force=True)

		self.club_name = "_Test Sport Club"
		if not frappe.db.exists("Sport Club", self.club_name):
			frappe.get_doc({"doctype": "Sport Club", "club_name": self.club_name, "is_active": 1}).insert(
				ignore_permissions=True
			)

		self.branch_name = "_Test Fitness"
		self.branch_id = f"{self.club_name} - {self.branch_name}"
		if not frappe.db.exists("Sport Club Branch", self.branch_id):
			frappe.get_doc(
				{
					"doctype": "Sport Club Branch",
					"club_name": self.club_name,
					"branch_name": self.branch_name,
					"duration_months": 12,
					"subscription_value": 2596.0,
					"is_active": 1,
				}
			).insert(ignore_permissions=True)

		self.component_name = "_Test Sport Club Deduction"
		if not frappe.db.exists("Salary Component", self.component_name):
			frappe.get_doc(
				{
					"doctype": "Salary Component",
					"salary_component": self.component_name,
					"salary_component_abbr": "TSCD",
					"type": "Deduction",
				}
			).insert(ignore_permissions=True)

	def test_installment_schedule_and_additional_salary_lifecycle(self):
		sub = frappe.get_doc(
			{
				"doctype": "Sport Club Subscription",
				"employee": self.employee,
				"club_name": self.club_name,
				"club_branch": self.branch_id,
				"subscription_start_date": nowdate(),
				"salary_component": self.component_name,
			}
		)
		sub.insert(ignore_permissions=True)

		self.assertEqual(sub.duration_months, 12)
		self.assertEqual(flt(sub.subscription_value), 2596.0)
		self.assertEqual(flt(sub.monthly_deduction), 216.33)
		self.assertEqual(len(sub.installments), 12)
		self.assertEqual(flt(sub.installments[0].amount), 216.33)
		self.assertEqual(flt(sub.installments[11].amount), 216.33)

		sub.submit()
		sub.reload()
		unique_add_sals = {row.additional_salary for row in sub.installments}
		self.assertEqual(len(unique_add_sals), 1)
		add_sal_name = next(iter(unique_add_sals))
		self.assertTrue(add_sal_name)
		self.assertEqual(frappe.db.get_value("Additional Salary", add_sal_name, "docstatus"), 1)
		self.assertEqual(frappe.db.get_value("Additional Salary", add_sal_name, "is_recurring"), 1)
		self.assertEqual(
			flt(frappe.db.get_value("Additional Salary", add_sal_name, "amount")),
			216.33,
		)
		self.assertEqual(
			frappe.db.get_value("Additional Salary", add_sal_name, "salary_component"),
			self.component_name,
		)

		from frappe.utils import get_first_day, get_last_day
		from jabeen.services.payroll_utils import sync_sport_club_installments_from_salary_slip

		slip_stub = frappe._dict(
			name="Sal Slip/TEST/0001",
			docstatus=1,
			payroll_entry="HR-PRUN-TEST",
			start_date=get_first_day(sub.installments[0].due_date),
			end_date=get_last_day(sub.installments[0].due_date),
			deductions=[frappe._dict(additional_salary=add_sal_name)],
		)
		sync_sport_club_installments_from_salary_slip(slip_stub, method="on_submit")
		sub.reload()
		self.assertEqual(sub.installments[0].status, "Deducted")
		self.assertEqual(sub.installments[0].salary_slip, "Sal Slip/TEST/0001")
		self.assertEqual(sub.installments[1].status, "Pending")
		self.assertEqual(flt(sub.total_deducted), 216.33)
		self.assertEqual(sub.payment_status, "Partially Paid")

		sub.cancel()
		sub.reload()
		self.assertEqual(sub.installments[1].status, "Cancelled")
		self.assertEqual(frappe.db.get_value("Additional Salary", add_sal_name, "docstatus"), 2)

	def tearDown(self):
		frappe.db.rollback()
