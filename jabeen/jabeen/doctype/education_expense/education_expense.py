# Copyright (c) 2026, Beveren Software and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, today

MAX_CHILDREN = 3
MAX_AMOUNT_PER_CHILD = 25000.0
MIN_AGE = 5
MAX_AGE = 18


def _compute_age(dob, ref_date) -> int:
	d = getdate(dob)
	r = getdate(ref_date)
	return r.year - d.year - ((r.month, r.day) < (d.month, d.day))


class EducationExpense(Document):
	def validate(self):
		self._validate_duplicate_period()
		self._validate_children()

	def _validate_duplicate_period(self):
		if not self.employee or not self.period_start_date or not self.period_end_date:
			return
		if getdate(self.period_end_date) < getdate(self.period_start_date):
			frappe.throw(_("End Date cannot be before Start Date."))

		existing = frappe.db.get_value(
			"Education Expense",
			{
				"employee": self.employee,
				"docstatus": ["!=", 2],
				"name": ["!=", self.name or ""],
				"period_start_date": ["<=", self.period_end_date],
				"period_end_date": [">=", self.period_start_date],
			},
			"name",
		)
		if existing:
			frappe.throw(
				_("Education Expense {0} already exists for Employee {1} overlapping {2} to {3}.").format(
					existing, self.employee, self.period_start_date, self.period_end_date
				)
			)

	def _validate_children(self):
		rows = self.get("children") or []
		if not rows:
			frappe.throw(_("Please add at least one child row."))
		if len(rows) > MAX_CHILDREN:
			frappe.throw(_("Maximum {0} children are allowed per Employee.").format(MAX_CHILDREN))

		ref_date = today()
		total = 0.0
		for row in rows:
			if row.date_of_birth:
				row.age = _compute_age(row.date_of_birth, ref_date)
			if row.date_of_birth or row.age:
				if row.age < MIN_AGE or row.age > MAX_AGE:
					frappe.throw(
						_("Row #{0}: Child age ({1}) must be between {2} and {3} years.").format(
							row.idx, row.age, MIN_AGE, MAX_AGE
						)
					)
			if flt(row.amount) <= 0:
				frappe.throw(_("Row #{0}: Tuition Fees must be greater than 0.").format(row.idx))
			if flt(row.amount) > MAX_AMOUNT_PER_CHILD:
				frappe.throw(
					_("Row #{0}: Maximum Education Expense per child is {1} SAR.").format(
						row.idx, MAX_AMOUNT_PER_CHILD
					)
				)
			total += flt(row.amount, 2)

		self.total_amount = flt(total, 2)

	def on_submit(self):
		self._create_expense_claim()

	def on_cancel(self):
		if self.expense_claim and frappe.db.exists("Expense Claim", self.expense_claim):
			ec = frappe.get_doc("Expense Claim", self.expense_claim)
			if ec.docstatus == 1:
				ec.flags.ignore_permissions = True
				ec.cancel()

	def _create_expense_claim(self):
		if self.expense_claim or flt(self.total_amount) <= 0:
			return
		claim_type = "Education Expense"
		if not frappe.db.exists("Expense Claim Type", claim_type):
			frappe.throw(
				_(
					"Expense Claim Type '{0}' does not exist. Please create it with the default expense account for {1}."
				).format(claim_type, self.company)
			)
		payable_account = frappe.get_cached_value(
			"Company", self.company, "default_expense_claim_payable_account"
		) or frappe.get_cached_value("Company", self.company, "default_payable_account")
		cost_center = frappe.get_cached_value(
			"Employee", self.employee, "payroll_cost_center"
		) or frappe.get_cached_value("Company", self.company, "cost_center")
		approver = (
			frappe.session.user if frappe.session.user and frappe.session.user != "Guest" else self.owner
		)
		ec = frappe.get_doc(
			{
				"doctype": "Expense Claim",
				"employee": self.employee,
				"custom_education_expense": self.name,
				"company": self.company,
				"posting_date": getdate(today()),
				"expense_approver": approver,
				"approval_status": "Approved",
				"payable_account": payable_account,
				"cost_center": cost_center,
				"expenses": [
					{
						"expense_date": getdate(today()),
						"expense_type": claim_type,
						"description": _("Education Expense {0} ({1} to {2})").format(
							self.name, self.period_start_date, self.period_end_date
						),
						"amount": flt(self.total_amount, 2),
						"sanctioned_amount": flt(self.total_amount, 2),
						"cost_center": cost_center,
					}
				],
			}
		)
		ec.flags.ignore_permissions = True
		ec.flags.ignore_user_permissions = True
		ec.insert(ignore_permissions=True)
		ec.submit()
		self.db_set("expense_claim", ec.name)
