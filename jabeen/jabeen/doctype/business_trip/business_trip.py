# Copyright (c) 2026, Beveren Software and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, date_diff, flt, get_last_day, get_link_to_form, getdate, today

from jabeen.services.payroll_utils import populate_section_manager, resolve_salary_slip_date


def resolve_travel_type(company: str | None, to_country: str | None) -> str:
	"""Return Domestic if to_country matches the company's country, otherwise International."""
	if not to_country:
		return "Domestic"
	company_country = frappe.get_cached_value("Company", company, "country") if company else None
	if company_country and to_country == company_country:
		return "Domestic"
	return "International"


def _find_allowance_policy(payroll_settings, designation: str | None) -> dict | None:
	"""Return matching Allowance Policy row by designation, then by Level, falling back to default."""
	rows = payroll_settings.get("business_trip_allowance_policies") or []
	if designation:
		for row in rows:
			if row.designation == designation:
				return row

		level = frappe.get_cached_value("Designation", designation, "custom_level")
		if level:
			for row in rows:
				if not row.designation and getattr(row, "level", None) == level:
					return row

	for row in rows:
		if row.is_default:
			return row
	return None


def _find_rest_days_policy(payroll_settings, to_country: str | None) -> dict | None:
	"""Return matching Rest Days Policy row for the destination country."""
	if not to_country:
		return None
	for row in payroll_settings.get("business_trip_rest_days_policies") or []:
		if row.country == to_country:
			return row
	return None


def _find_ticket_amount(
	payroll_settings,
	travel_type: str,
	to_country: str | None,
	to_city: str | None,
	ticket_class: str,
) -> float:
	"""Match ticket amount by (travel_type, country, to_city, ticket_class) with city -> country -> type fallback."""
	rows = [
		r
		for r in (payroll_settings.get("business_trip_ticket_policies") or [])
		if r.travel_type == travel_type and r.ticket_class == ticket_class
	]
	if not rows:
		return 0.0

	city_clean = (to_city or "").strip().lower()
	city_name_clean = (
		(frappe.db.get_value("City", to_city, "city_name") or "").strip().lower()
		if to_city and frappe.db.exists("City", to_city)
		else city_clean
	)
	if to_country and city_clean:
		for r in rows:
			r_city = (r.to_city or "").strip().lower()
			if r.country == to_country and r_city in (city_clean, city_name_clean):
				return flt(r.ticket_amount, 2)

	if to_country:
		for r in rows:
			if r.country == to_country and not (r.to_city or "").strip():
				return flt(r.ticket_amount, 2)

	for r in rows:
		if not r.country and not (r.to_city or "").strip():
			return flt(r.ticket_amount, 2)

	return 0.0


@frappe.whitelist()
def get_business_trip_policy_defaults(
	employee: str | None = None,
	to_country: str | None = None,
	to_city: str | None = None,
	ticket_class: str | None = None,
) -> dict:
	"""Compute policy defaults (travel_type, days_before, after_days, ticket_class, daily_allowance, ticket_amount)."""
	company = None
	designation = None
	if employee and frappe.db.exists("Employee", employee):
		emp = frappe.get_cached_value("Employee", employee, ["company", "designation"], as_dict=True)
		if emp:
			company = emp.company
			designation = emp.designation

	travel_type = resolve_travel_type(company, to_country)
	ps = frappe.get_cached_doc("Payroll Settings")

	allowance_row = _find_allowance_policy(ps, designation)
	resolved_ticket_class = ticket_class or (allowance_row.ticket_class if allowance_row else "Economy")
	daily_allowance = 0.0
	if allowance_row:
		daily_allowance = flt(
			allowance_row.domestic_allowance
			if travel_type == "Domestic"
			else allowance_row.international_allowance,
			2,
		)

	rest_row = _find_rest_days_policy(ps, to_country)
	days_before = cint(rest_row.rest_days) if rest_row else 0
	after_days = cint(rest_row.travel_days) if rest_row else 0

	ticket_amount = _find_ticket_amount(ps, travel_type, to_country, to_city, resolved_ticket_class)

	return {
		"travel_type": travel_type,
		"ticket_class": resolved_ticket_class,
		"daily_allowance": daily_allowance,
		"days_before": days_before,
		"after_days": after_days,
		"ticket_amount": ticket_amount,
	}


class BusinessTrip(Document):
	def validate(self):
		self._populate_approvers()
		self._apply_policy_defaults()
		self._validate_dates_and_overlap()
		self._compute_days_and_amounts()

	def _populate_approvers(self):
		if not self.employee:
			return
		reports_to = frappe.db.get_value("Employee", self.employee, "reports_to")
		self.direct_manager = frappe.db.get_value("Employee", reports_to, "user_id") if reports_to else None
		populate_section_manager(self)

	def _apply_policy_defaults(self):
		if not self.employee or not self.to_country:
			return
		defaults = get_business_trip_policy_defaults(
			employee=self.employee,
			to_country=self.to_country,
			to_city=self.to_city,
			ticket_class=self.ticket_class if not self.is_new() else None,
		)
		self.travel_type = defaults["travel_type"]
		if not self.ticket_class:
			self.ticket_class = defaults["ticket_class"]
		if not flt(self.daily_allowance):
			self.daily_allowance = defaults["daily_allowance"]
		if self.is_new() and not cint(self.days_before) and not cint(self.after_days):
			self.days_before = defaults["days_before"]
			self.after_days = defaults["after_days"]
		if not flt(self.ticket_amount):
			self.ticket_amount = defaults["ticket_amount"]

	def _validate_dates_and_overlap(self):
		if not (self.start_date and self.end_date):
			return
		if getdate(self.start_date) > getdate(self.end_date):
			frappe.throw(_("Start Date cannot be after End Date."))

		if not self.employee:
			return

		overlaps = frappe.get_all(
			"Business Trip",
			filters={
				"employee": self.employee,
				"name": ["!=", self.name or ""],
				"docstatus": ["!=", 2],
				"start_date": ["<=", self.end_date],
				"end_date": [">=", self.start_date],
			},
			fields=["name", "start_date", "end_date"],
			limit=1,
		)
		if overlaps:
			ov = overlaps[0]
			link = get_link_to_form("Business Trip", ov.name)
			frappe.throw(
				_("Business Trip dates overlap with existing Business Trip {0} ({1} to {2}).").format(
					link, ov.start_date, ov.end_date
				)
			)

	def _compute_days_and_amounts(self):
		if self.start_date and self.end_date:
			self.travel_days = max(date_diff(self.end_date, self.start_date) + 1, 0)
		else:
			self.travel_days = 0

		self.total_days = cint(self.travel_days) + cint(self.days_before) + cint(self.after_days)
		self.total_allowance = flt(self.total_days * flt(self.daily_allowance), 2)
		self.total_amount = flt(
			self.total_allowance
			+ flt(self.ticket_amount)
			+ flt(self.other_allowance)
			- flt(self.other_deduction),
			2,
		)

	def _get_component_amounts(self) -> list[tuple[str, float, int]]:
		"""Return non-zero (category, amount, sign) tuples for the 4 Business Trip components."""
		items = [
			("Per Diem", flt(self.total_allowance, 2), 1),
			("Ticket", flt(self.ticket_amount, 2), 1),
			("Other Allowance", flt(self.other_allowance, 2), 1),
			("Other Deduction", flt(self.other_deduction, 2), -1),
		]
		return [(cat, amt, sign) for cat, amt, sign in items if amt > 0]

	def _get_component_mappings(self) -> dict:
		ps = frappe.get_cached_doc("Payroll Settings")
		return {
			row.component_category: row
			for row in (ps.get("business_trip_component_mappings") or [])
			if row.component_category
		}

	def on_submit(self):
		if self.processing_type == "Payroll":
			salary_slip_date = resolve_salary_slip_date(
				self.company, self.end_date or self.start_date or self.posting_date, employee=self.employee
			)
			self.db_set("posting_date", salary_slip_date)
		elif self.processing_type == "Expense Claim":
			self.db_set("posting_date", getdate(today()))

		if not self._get_component_amounts():
			return
		if self.processing_type == "Payroll":
			self._create_additional_salary()
		elif self.processing_type == "Expense Claim":
			self._create_expense_claim()

	def _create_additional_salary(self):
		mappings = self._get_component_mappings()
		payroll_date = (
			getdate(self.posting_date)
			if self.posting_date
			else get_last_day(getdate(self.end_date or today()))
		)
		first_add_sal = None

		for category, amt, _sign in self._get_component_amounts():
			mapping = mappings.get(category)
			salary_component = mapping.salary_component if mapping else None
			if not salary_component:
				frappe.throw(
					_(
						"Please configure Salary Component for {0} in Payroll Settings → Business Trip Policy."
					).format(category)
				)

			add_sal = frappe.get_doc(
				{
					"doctype": "Additional Salary",
					"employee": self.employee,
					"company": self.company,
					"salary_component": salary_component,
					"amount": flt(amt, 2),
					"payroll_date": payroll_date,
					"overwrite_salary_structure_amount": 0,
					"ref_doctype": "Business Trip",
					"ref_docname": self.name,
				}
			)
			add_sal.flags.ignore_permissions = True
			add_sal.insert(ignore_permissions=True)
			add_sal.submit()
			if not first_add_sal:
				first_add_sal = add_sal.name

		if first_add_sal:
			self.db_set("additional_salary", first_add_sal)

	def _create_expense_claim(self):
		mappings = self._get_component_mappings()
		payable_account = frappe.get_cached_value(
			"Company", self.company, "default_expense_claim_payable_account"
		) or frappe.get_cached_value("Company", self.company, "default_payable_account")
		cost_center = frappe.get_cached_value(
			"Employee", self.employee, "payroll_cost_center"
		) or frappe.get_cached_value("Company", self.company, "cost_center")
		deduction_remaining = flt(self.other_deduction, 2)
		expense_rows = []

		for category, amt, sign in self._get_component_amounts():
			if sign < 0:
				continue
			net_amt = flt(amt, 2)
			if deduction_remaining > 0 and net_amt > 0:
				applied = min(net_amt, deduction_remaining)
				net_amt = flt(net_amt - applied, 2)
				deduction_remaining = flt(deduction_remaining - applied, 2)
			if net_amt <= 0:
				continue

			mapping = mappings.get(category)
			claim_type = mapping.expense_claim_type if mapping else None
			if not claim_type:
				frappe.throw(
					_(
						"Please configure Expense Claim Type for {0} in Payroll Settings → Business Trip Policy."
					).format(category)
				)
			expense_rows.append(
				{
					"expense_date": self.end_date or self.posting_date,
					"expense_type": claim_type,
					"description": _("{0} - {1}").format(self.name, category),
					"amount": net_amt,
					"sanctioned_amount": net_amt,
					"cost_center": cost_center,
				}
			)

		if not expense_rows:
			return

		approver = (
			frappe.session.user
			if frappe.session.user and frappe.session.user != "Guest"
			else (self.get("ceo_approver") or self.get("department_manager"))
		)
		claim = frappe.get_doc(
			{
				"doctype": "Expense Claim",
				"employee": self.employee,
				"company": self.company,
				"custom_business_trip": self.name,
				"posting_date": getdate(today()),
				"expense_approver": approver,
				"approval_status": "Approved",
				"payable_account": payable_account,
				"cost_center": cost_center,
				"expenses": expense_rows,
			}
		)
		claim.flags.ignore_permissions = True
		claim.flags.ignore_user_permissions = True
		claim.insert(ignore_permissions=True)
		claim.submit()
		self.db_set("expense_claim", claim.name)

	def on_cancel(self):
		linked_add_sals = frappe.get_all(
			"Additional Salary",
			filters={"ref_doctype": "Business Trip", "ref_docname": self.name, "docstatus": 1},
			pluck="name",
		)
		if self.additional_salary and self.additional_salary not in linked_add_sals:
			linked_add_sals.append(self.additional_salary)

		for add_sal_name in linked_add_sals:
			if frappe.db.exists("Additional Salary", add_sal_name):
				add_sal = frappe.get_doc("Additional Salary", add_sal_name)
				if add_sal.docstatus == 1:
					add_sal.flags.ignore_permissions = True
					add_sal.cancel()

		if self.expense_claim and frappe.db.exists("Expense Claim", self.expense_claim):
			claim = frappe.get_doc("Expense Claim", self.expense_claim)
			if claim.docstatus == 1:
				claim.flags.ignore_permissions = True
				claim.cancel()
			elif claim.docstatus == 0:
				frappe.delete_doc("Expense Claim", claim.name, ignore_permissions=True)
