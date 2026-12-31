"""Payroll and Salary Slip Date helpers for Jabeen (Overtime Request, Business Trip, Payroll Entry)."""

import frappe
from frappe import _
from frappe.utils import add_months, get_last_day, getdate, today


def _is_month_payroll_processed(company: str, month_date, employee: str | None = None) -> bool:
	"""Return True if payroll for the month of ``month_date`` has already been submitted."""
	month_start = getdate(month_date).replace(day=1)
	month_end = get_last_day(month_start)

	if employee and frappe.db.exists(
		"Salary Slip",
		{
			"employee": employee,
			"docstatus": 1,
			"start_date": ["<=", month_end],
			"end_date": [">=", month_start],
		},
	):
		return True

	if company and frappe.db.exists(
		"Payroll Entry",
		{
			"company": company,
			"docstatus": 1,
			"salary_slips_submitted": 1,
			"start_date": ["<=", month_end],
			"end_date": [">=", month_start],
		},
	):
		return True

	return False


def resolve_salary_slip_date(company: str, reference_date=None, employee: str | None = None):
	"""Return the end date of the reference month if payroll is pending, else the next unprocessed month."""
	ref = getdate(reference_date or today())
	candidate = ref.replace(day=1)
	for _idx in range(24):
		if not _is_month_payroll_processed(company, candidate, employee=employee):
			return get_last_day(candidate)
		candidate = add_months(candidate, 1)
	return get_last_day(candidate)


def on_overtime_request_submit(doc, method=None):
	"""On Overtime Request final approval, set Salary Slip Date from overtime month and sync Additional Salary."""
	ot_dates = [getdate(r.overtime_date) for r in (doc.get("overtime_details") or []) if r.overtime_date]
	ref_date = max(ot_dates) if ot_dates else getdate(doc.posting_date or today())
	salary_slip_date = resolve_salary_slip_date(doc.company, ref_date, employee=doc.employee)

	if getdate(doc.posting_date) != salary_slip_date:
		doc.db_set("posting_date", salary_slip_date)

	add_sal_names = frappe.get_all(
		"Additional Salary",
		filters={"ref_doctype": "Overtime Request", "ref_docname": doc.name, "docstatus": ["<", 2]},
		pluck="name",
	)
	if doc.get("additional_salary") and doc.additional_salary not in add_sal_names:
		add_sal_names.append(doc.additional_salary)

	for add_sal_name in add_sal_names:
		if frappe.db.exists("Additional Salary", add_sal_name):
			frappe.db.set_value("Additional Salary", add_sal_name, "payroll_date", salary_slip_date)


def populate_section_manager(doc, method=None):
	"""Populate read-only section_manager from department approvers on Overtime Request / Business Trip."""
	if not doc or not doc.meta.has_field("section_manager"):
		return
	try:
		from saudi_compliance.overrides.department_approver import get_department_approvers
	except ImportError:
		return

	approvers = get_department_approvers(doc, "Sector Manager") or get_department_approvers(
		doc, "Section Manager"
	)
	doc.section_manager = approvers[0] if approvers else None


@frappe.whitelist()
def recalculate_draft_salary_slips(payroll_entry: str) -> dict:
	"""Recalculate all Draft Salary Slips linked to ``payroll_entry``."""
	if not payroll_entry or not frappe.db.exists("Payroll Entry", payroll_entry):
		frappe.throw(_("Payroll Entry {0} not found.").format(payroll_entry))

	pe = frappe.get_doc("Payroll Entry", payroll_entry)
	pe.check_permission("write")

	draft_slips = frappe.get_all(
		"Salary Slip",
		filters={"payroll_entry": payroll_entry, "docstatus": 0},
		pluck="name",
	)
	if not draft_slips:
		frappe.msgprint(_("No Draft Salary Slips found for Payroll Entry {0}.").format(payroll_entry))
		return {"updated": 0}

	updated = 0
	for slip_name in draft_slips:
		slip = frappe.get_doc("Salary Slip", slip_name)
		slip.get_emp_and_working_day_details()
		slip.calculate_net_pay()
		slip.flags.ignore_permissions = True
		slip.save()
		updated += 1

	return {"updated": updated}


def sync_payroll_entry_status(payroll_entry: str):
	"""Compute and persist Payroll Entry status: Draft / Awaiting Confirmation / Awaiting Payment / Paid / Cancelled."""
	if not payroll_entry or not frappe.db.exists("Payroll Entry", payroll_entry):
		return

	pe = frappe.db.get_value(
		"Payroll Entry",
		payroll_entry,
		["docstatus", "salary_slips_submitted", "status"],
		as_dict=True,
	)
	if not pe:
		return

	if pe.docstatus == 0:
		new_status = "Draft"
	elif pe.docstatus == 2:
		new_status = "Cancelled"
	elif not pe.salary_slips_submitted:
		new_status = "Awaiting Confirmation"
	else:
		has_paid_je = frappe.db.exists(
			"Journal Entry Account",
			{"reference_type": "Payroll Entry", "reference_name": payroll_entry, "docstatus": 1},
		)
		new_status = "Paid" if has_paid_je else "Awaiting Payment"

	if pe.status != new_status:
		frappe.db.set_value("Payroll Entry", payroll_entry, "status", new_status, update_modified=False)


def on_payroll_entry_status_event(doc, method=None):
	sync_payroll_entry_status(doc.name)


def on_salary_slip_status_event(doc, method=None):
	if doc.get("payroll_entry"):
		sync_payroll_entry_status(doc.payroll_entry)


def on_journal_entry_status_event(doc, method=None):
	pe_names = {
		row.reference_name
		for row in (doc.get("accounts") or [])
		if row.reference_type == "Payroll Entry" and row.reference_name
	}
	for pe_name in pe_names:
		sync_payroll_entry_status(pe_name)


def sync_sport_club_installments_from_salary_slip(doc, method=None):
	"""Update Sport Club Installment status & parent payment summary when a Salary Slip submits/cancels."""
	if not frappe.db.exists("DocType", "Sport Club Subscription"):
		return

	add_sal_names = [
		row.additional_salary
		for row in (doc.get("deductions") or [])
		if getattr(row, "additional_salary", None)
	]
	if not add_sal_names:
		return

	installments = frappe.get_all(
		"Sport Club Installment",
		filters={"additional_salary": ["in", list(set(add_sal_names))]},
		fields=["name", "parent", "due_date"],
	)
	if not installments:
		return

	slip_start = getdate(doc.start_date) if doc.get("start_date") else None
	slip_end = getdate(doc.end_date) if doc.get("end_date") else None
	is_cancel = method == "on_cancel" or doc.docstatus == 2
	touched_parents = set()

	for inst in installments:
		due = getdate(inst.due_date) if inst.due_date else None
		if slip_start and slip_end and due and not (slip_start <= due <= slip_end):
			continue

		frappe.db.set_value(
			"Sport Club Installment",
			inst.name,
			{
				"status": "Pending" if is_cancel else "Deducted",
				"salary_slip": None if is_cancel else doc.name,
				"payroll_entry": None if is_cancel else doc.get("payroll_entry"),
			},
			update_modified=False,
		)
		if inst.parent:
			touched_parents.add(inst.parent)

	for sub_name in touched_parents:
		sub = frappe.get_doc("Sport Club Subscription", sub_name)
		sub.recalculate_payment_summary(persist=True)


def set_expense_claim_defaults(doc, method=None):
	"""Default Expense Claim payable_account and cost_center from Company and Employee Payroll Cost Center."""
	company = doc.get("company")
	company_cc = frappe.get_cached_value("Company", company, "cost_center") if company else None

	if company:
		ec_payable = frappe.get_cached_value("Company", company, "default_expense_claim_payable_account")
		default_payable = frappe.get_cached_value("Company", company, "default_payable_account")
		if ec_payable and (not doc.get("payable_account") or doc.get("payable_account") == default_payable):
			doc.payable_account = ec_payable

	payroll_cc = (
		frappe.get_cached_value("Employee", doc.employee, "payroll_cost_center")
		if doc.get("employee")
		else None
	)
	target_cc = payroll_cc or company_cc
	if not target_cc:
		return

	if payroll_cc and (not doc.get("cost_center") or doc.get("cost_center") == company_cc):
		doc.cost_center = payroll_cc
	elif not doc.get("cost_center"):
		doc.cost_center = target_cc

	for row in doc.get("expenses") or []:
		if payroll_cc and (not row.get("cost_center") or row.get("cost_center") == company_cc):
			row.cost_center = payroll_cc
		elif not row.get("cost_center"):
			row.cost_center = target_cc
