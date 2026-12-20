"""Controller and minimalistic Schedule Dashboard preview for Sport Club Subscription."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_months, escape_html, flt, get_last_day, nowdate

FIXED_DURATION_MONTHS = 12


class SportClubSubscription(Document):
	def validate(self):
		self._populate_employee_details()
		self._populate_plan_details()
		self._validate_no_overlapping_subscription()
		self._build_installment_schedule()
		self.recalculate_payment_summary()

	def on_submit(self):
		component = self._resolve_salary_component()
		if not component:
			frappe.throw(
				_(
					"Please select a Sport Club Salary Component (Deduction) in Payroll Settings or on this subscription."
				),
				title=_("Salary Component Required"),
			)

		if self.salary_component != component:
			self.db_set("salary_component", component)

		if not self.installments:
			return

		existing_add_sal = next(
			(row.additional_salary for row in self.installments if row.additional_salary),
			None,
		)
		if existing_add_sal:
			return

		start_date = self.installments[0].due_date or self.subscription_start_date
		end_date = get_last_day(self.installments[-1].due_date)
		recurring_amount = flt(self.monthly_deduction or self.installments[0].amount, 2)

		add_sal = frappe.get_doc(
			{
				"doctype": "Additional Salary",
				"employee": self.employee,
				"company": self.company,
				"salary_component": component,
				"type": "Deduction",
				"amount": recurring_amount,
				"is_recurring": 1,
				"from_date": start_date,
				"to_date": end_date,
				"overwrite_salary_structure_amount": 0,
				"ref_doctype": "Sport Club Subscription",
				"ref_docname": self.name,
			}
		)
		add_sal.flags.ignore_permissions = True
		add_sal.insert(ignore_permissions=True)
		add_sal.submit()

		for row in self.installments:
			row.db_set("additional_salary", add_sal.name)

	def on_cancel(self):
		cancelled_add_sals = set()
		for row in self.installments or []:
			if row.additional_salary and row.additional_salary not in cancelled_add_sals:
				cancelled_add_sals.add(row.additional_salary)
				if frappe.db.exists("Additional Salary", row.additional_salary):
					add_sal = frappe.get_doc("Additional Salary", row.additional_salary)
					if add_sal.docstatus == 1:
						add_sal.flags.ignore_permissions = True
						add_sal.cancel()
			if row.status == "Pending":
				row.db_set("status", "Cancelled")

		self.recalculate_payment_summary(persist=True)

	def _populate_employee_details(self):
		if not self.employee:
			return
		emp = frappe.get_cached_doc("Employee", self.employee)
		self.employee_name = emp.employee_name
		self.company = emp.company
		self.department = emp.department

		national_id = (
			emp.get("ksa_iqama_no")
			or emp.get("custom_national_id")
			or emp.get("passport_number")
			or ""
		)
		if national_id:
			self.national_id = national_id
		if not self.mobile_number and emp.get("cell_number"):
			self.mobile_number = emp.get("cell_number")
		if not self.nationality:
			self.nationality = emp.get("custom_nationality") or emp.get("nationality")
		if self.company:
			abbr = frappe.get_cached_value("Company", self.company, "abbr") or self.company
			self.subscription_type = f"Subscription {abbr}"

	def _populate_plan_details(self):
		if not self.club_branch:
			return
		branch = frappe.get_cached_doc("Sport Club Branch", self.club_branch)
		if self.club_name and branch.club_name != self.club_name:
			frappe.throw(
				_("Club Branch {0} does not belong to Club {1}.").format(
					frappe.bold(self.club_branch), frappe.bold(self.club_name)
				)
			)
		self.club_name = branch.club_name
		self.membership_type = self.membership_type or "Employee"
		self.duration_months = FIXED_DURATION_MONTHS
		self.subscription_value = flt(branch.subscription_value, 2)
		self.monthly_deduction = flt(self.subscription_value / FIXED_DURATION_MONTHS, 2)

		if not self.salary_component:
			self.salary_component = self._resolve_salary_component()

	def _resolve_salary_component(self) -> str | None:
		if self.salary_component:
			return self.salary_component
		if frappe.db.exists("DocType", "Payroll Settings"):
			return frappe.db.get_single_value("Payroll Settings", "custom_sport_club_salary_component")
		return None

	def _validate_no_overlapping_subscription(self):
		if not self.employee or not self.subscription_start_date:
			return
		end_date = add_months(self.subscription_start_date, FIXED_DURATION_MONTHS - 1)
		existing = frappe.get_all(
			"Sport Club Subscription",
			filters={
				"employee": self.employee,
				"docstatus": 1,
				"payment_status": ["!=", "Paid"],
				"name": ["!=", self.name],
			},
			fields=["name", "subscription_start_date"],
		)
		for row in existing:
			row_end = add_months(row.subscription_start_date, FIXED_DURATION_MONTHS - 1)
			if str(row.subscription_start_date) <= str(end_date) and str(self.subscription_start_date) <= str(row_end):
				frappe.throw(
					_("Employee {0} already has an active Sport Club Subscription ({1}).").format(
						frappe.bold(self.employee), frappe.bold(row.name)
					)
				)

	def _build_installment_schedule(self):
		if not self.subscription_start_date or flt(self.subscription_value) <= 0:
			return
		# Keep existing submitted/deducted schedule intact after submit
		if self.docstatus == 1 and self.installments:
			return

		total = flt(self.subscription_value, 2)
		monthly = flt(self.monthly_deduction or (total / FIXED_DURATION_MONTHS), 2)

		self.set("installments", [])
		for i in range(FIXED_DURATION_MONTHS):
			self.append(
				"installments",
				{
					"installment_no": i + 1,
					"due_date": add_months(self.subscription_start_date, i),
					"amount": monthly,
					"status": "Pending",
				},
			)

	def recalculate_payment_summary(self, persist: bool = False):
		total = flt(self.subscription_value, 2)
		deducted = flt(
			sum(flt(r.amount) for r in (self.installments or []) if r.status == "Deducted"),
			2,
		)
		remaining = flt(max(total - deducted, 0.0), 2)
		if deducted <= 0:
			pay_status = "Not Paid"
		elif remaining <= 0.01:
			pay_status = "Paid"
			remaining = 0.0
		else:
			pay_status = "Partially Paid"

		self.total_deducted = deducted
		self.remaining_amount = remaining
		self.payment_status = pay_status

		if persist:
			self.db_set(
				{
					"total_deducted": deducted,
					"remaining_amount": remaining,
					"payment_status": pay_status,
				}
			)


@frappe.whitelist()
def get_sport_club_schedule_preview(subscription: str) -> dict:
	"""Return minimalistic Schedule Dashboard HTML matching Employee Advance Schedule."""
	if not subscription or not frappe.db.exists("Sport Club Subscription", subscription):
		return {"html": _build_empty_preview_html()}

	doc = frappe.get_doc("Sport Club Subscription", subscription)
	doc.check_permission("read")
	return {"html": _build_schedule_preview_html(doc)}


def _build_empty_preview_html() -> str:
	return f"""
<div class="frappe-card" style="border-radius: var(--border-radius-md, 8px);">
  <div class="frappe-card-body d-flex flex-wrap justify-content-between align-items-center" style="padding: 0.9rem 1.1rem; gap: 0.5rem;">
    <div>
      <span class="indicator-pill gray">{_("Not Scheduled")}</span>
      <span class="text-muted small" style="margin-left: 0.6rem;">{_("Select a Club Branch and save to generate the 12-month deduction schedule.")}</span>
    </div>
  </div>
</div>
"""


def _build_schedule_preview_html(doc: SportClubSubscription) -> str:
	installments = doc.installments or []
	if not installments:
		return _build_empty_preview_html()

	currency = (
		frappe.get_cached_value("Company", doc.company, "default_currency") if doc.company else "SAR"
	) or "SAR"

	total = len(installments)
	deducted_count = sum(1 for r in installments if r.status == "Deducted")
	progress_pct = int((deducted_count / total) * 100) if total else 0
	status_label = doc.payment_status or "Not Paid"
	status_color = {"Paid": "green", "Partially Paid": "blue", "Not Paid": "orange"}.get(
		status_label, "gray"
	)

	rows_html = []
	for idx, row in enumerate(installments, start=1):
		badge_color = {"Deducted": "green", "Pending": "orange", "Cancelled": "red"}.get(
			row.status or "Pending", "gray"
		)
		add_sal_html = (
			f'<a href="/desk/additional-salary/{escape_html(row.additional_salary)}">{escape_html(row.additional_salary)}</a>'
			if row.additional_salary
			else '<span class="text-muted">—</span>'
		)
		slip_html = (
			f'<a href="/desk/salary-slip/{escape_html(row.salary_slip)}">{escape_html(row.salary_slip)}</a>'
			if row.salary_slip
			else '<span class="text-muted">—</span>'
		)
		rows_html.append(
			f"""
<tr>
  <td class="text-muted">{idx}</td>
  <td>{frappe.format(row.due_date, {"fieldtype": "Date"})}</td>
  <td style="text-align: right; font-variant-numeric: tabular-nums;">{frappe.format_value(flt(row.amount), {"fieldtype": "Currency"}, currency=currency)}</td>
  <td><span class="indicator-pill {badge_color}">{escape_html(row.status or "Pending")}</span></td>
  <td>{add_sal_html}</td>
  <td>{slip_html}</td>
</tr>
"""
		)

	add_sal_name = next((r.additional_salary for r in installments if r.additional_salary), None)
	add_sal_btn = (
		f'<a class="btn btn-xs btn-default" href="/desk/additional-salary/{escape_html(add_sal_name)}">'
		f'{_("Open Additional Salary")} ({escape_html(add_sal_name)})</a>'
		if add_sal_name
		else ""
	)

	return f"""
<div class="frappe-card" style="border-radius: var(--border-radius-md, 8px); overflow: hidden;">
  <div style="padding: 0.85rem 1.1rem; border-bottom: 1px solid var(--border-color, #e5e7eb);">
    <div class="d-flex flex-wrap justify-content-between align-items-center" style="gap: 0.5rem;">
      <div class="d-flex flex-wrap align-items-center" style="gap: 0.75rem;">
        <span class="indicator-pill {status_color}">{escape_html(status_label)}</span>
        <span class="text-muted small">
          {_("Deducted")} <strong style="color: var(--text-color);">{deducted_count}/{total}</strong> ({progress_pct}%)
          &middot; {_("Total Deducted")} <strong style="color: var(--text-color);">{frappe.format_value(flt(doc.total_deducted), {"fieldtype": "Currency"}, currency=currency)}</strong>
          &middot; {_("Remaining")} <strong style="color: var(--text-color);">{frappe.format_value(flt(doc.remaining_amount), {"fieldtype": "Currency"}, currency=currency)}</strong>
          &middot; {_("Annual Plan")} <strong style="color: var(--text-color);">{frappe.format_value(flt(doc.subscription_value), {"fieldtype": "Currency"}, currency=currency)}</strong>
        </span>
      </div>
      {add_sal_btn}
    </div>
    <div class="progress" style="height: 4px; margin-top: 0.65rem; border-radius: 2px; background: var(--bg-light-gray, #f3f4f6);">
      <div class="progress-bar" role="progressbar" style="width: {progress_pct}%; background-color: var(--green-500, #28a745); border-radius: 2px;"></div>
    </div>
  </div>
  <div class="table-responsive">
    <table class="table table-hover table-sm" style="margin-bottom: 0;">
      <thead>
        <tr>
          <th style="width: 5%;">#</th>
          <th style="width: 16%;">{_("Due Date")}</th>
          <th style="width: 16%; text-align: right;">{_("Amount")}</th>
          <th style="width: 14%;">{_("Status")}</th>
          <th>{_("Additional Salary")}</th>
          <th>{_("Salary Slip")}</th>
        </tr>
      </thead>
      <tbody>
        {"".join(rows_html)}
      </tbody>
    </table>
  </div>
</div>
"""
