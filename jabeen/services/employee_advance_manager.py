"""Employee Advance validations and gross salary helpers for Jabeen."""

import frappe
from frappe import _
from frappe.utils import cint, flt, fmt_money, nowdate

MAX_ADVANCE_GROSS_MULTIPLIER = 2
MAX_INSTALLMENTS = 24


@frappe.whitelist()
def get_employee_gross_salary(employee: str, posting_date: str | None = None) -> dict:
	"""Return monthly gross salary and maximum allowed advance (Gross Salary x 2)."""
	if not employee:
		return {
			"employee": employee,
			"gross_salary": 0.0,
			"max_advance_amount": 0.0,
			"multiplier": MAX_ADVANCE_GROSS_MULTIPLIER,
			"currency": "",
			"source": "",
		}

	as_of = posting_date or nowdate()
	gross_salary = 0.0
	currency = ""
	source = ""

	assignment = frappe.get_all(
		"Salary Structure Assignment",
		filters={
			"employee": employee,
			"docstatus": 1,
			"from_date": ["<=", as_of],
		},
		fields=["name", "salary_structure", "base", "currency", "from_date", "company"],
		order_by="from_date desc, creation desc",
		limit=1,
	)

	if assignment:
		ssa = assignment[0]
		currency = ssa.currency or ""
		if not currency and ssa.company:
			currency = frappe.get_cached_value("Company", ssa.company, "default_currency") or ""

		gross_salary = _evaluate_ssa_gross(employee, ssa)
		if gross_salary > 0:
			source = f"Salary Structure Assignment ({ssa.name})"
		elif not ssa.get("salary_structure") and flt(ssa.base) > 0:
			gross_salary = flt(ssa.base)
			source = f"Salary Structure Assignment Base ({ssa.name})"

	gross_salary = flt(gross_salary, 2)
	max_advance_amount = flt(gross_salary * MAX_ADVANCE_GROSS_MULTIPLIER, 2)

	return {
		"employee": employee,
		"gross_salary": gross_salary,
		"max_advance_amount": max_advance_amount,
		"multiplier": MAX_ADVANCE_GROSS_MULTIPLIER,
		"currency": currency,
		"source": source,
	}


def _evaluate_ssa_gross(employee: str, ssa: dict) -> float:
	"""Evaluate monthly gross earnings from a Salary Structure Assignment using a preview Salary Slip."""
	if not ssa.get("salary_structure"):
		return 0.0

	try:
		from hrms.payroll.doctype.salary_structure.salary_structure import make_salary_slip

		slip = make_salary_slip(
			source_name=ssa["salary_structure"],
			employee=employee,
			posting_date=ssa.get("from_date") or nowdate(),
			for_preview=1,
		)
		return flt(slip.gross_pay)
	except Exception:
		pass

	# Fallback: sum non-statistical earning rows with fixed amounts
	try:
		rows = frappe.get_all(
			"Salary Detail",
			filters={
				"parent": ssa["salary_structure"],
				"parentfield": "earnings",
				"statistical_component": 0,
				"amount_based_on_formula": 0,
			},
			pluck="amount",
		)
		return flt(sum(flt(a) for a in rows))
	except Exception:
		return 0.0


def validate_employee_advance(doc, method: str | None = None) -> None:
	"""Validate max advance amount (Gross Salary x 2) and max installments (24 months)."""
	_validate_max_installments(doc)
	_validate_max_advance_amount(doc)


def _validate_max_installments(doc) -> None:
	if not cint(getattr(doc, "repay_unclaimed_amount_from_salary", 0)):
		return

	installments = cint(getattr(doc, "custom_number_of_installments", 0))
	if installments > MAX_INSTALLMENTS:
		frappe.throw(
			_("No of Installments cannot exceed {0} months. Entered: {1}.").format(
				MAX_INSTALLMENTS, installments
			),
			title=_("Maximum Installments Exceeded"),
		)


def _validate_max_advance_amount(doc) -> None:
	employee = getattr(doc, "employee", None)
	advance_amount = flt(getattr(doc, "advance_amount", 0))
	if not employee or advance_amount <= 0:
		return

	info = get_employee_gross_salary(employee, getattr(doc, "posting_date", None))
	gross_salary = flt(info["gross_salary"])
	max_allowed = flt(info["max_advance_amount"])

	if gross_salary <= 0:
		return

	if advance_amount > max_allowed + 0.01:
		frappe.throw(
			_(
				"Advance Amount ({0}) exceeds the maximum allowed limit.<br>"
				"Allowed: Gross Salary x {1} | Maximum: {2}"
			).format(
				fmt_money(advance_amount, precision=2),
				MAX_ADVANCE_GROSS_MULTIPLIER,
				fmt_money(max_allowed, precision=2),
			),
			title=_("Maximum Advance Amount Exceeded"),
		)
