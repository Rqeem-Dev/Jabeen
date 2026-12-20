"""HR Onboarding mappers and helpers for Jabeen."""

import frappe
from frappe.model.document import Document
from frappe.model.mapper import get_mapped_doc
from frappe.utils import nowdate

ACTIVITY_FIELDS = (
	"activity_name",
	"user",
	"role",
	"begin_on",
	"duration",
	"task_weight",
	"required_for_employee_creation",
	"description",
)


@frappe.whitelist()
def make_appointment_letter(source_name: str, target_doc: str | Document | None = None):
	"""Create an Appointment Letter prefilled from a Job Offer."""

	def set_missing_values(source, target):
		target.letter_date = target.letter_date or nowdate()
		target.employee = target.employee or frappe.db.get_value(
			"Employee", {"job_offer": source.name}, "name"
		)

	return get_mapped_doc(
		"Job Offer",
		source_name,
		{
			"Job Offer": {
				"doctype": "Appointment Letter",
				"field_map": {
					"name": "job_offer",
					"applicant_name": "applicant_name",
					"applicant_email": "applicant_email",
					"company": "company",
					"date_of_joining": "appointment_date",
				},
			}
		},
		target_doc,
		set_missing_values,
	)


@frappe.whitelist()
def make_employee_onboarding(
	source_name: str,
	employee_onboarding_template: str | None = None,
	target_doc: str | Document | None = None,
):
	"""Create an Employee Onboarding prefilled from a Job Offer and selected template."""

	def set_missing_values(source, target):
		target.boarding_begins_on = target.boarding_begins_on or source.date_of_joining or nowdate()
		target.notify_users_by_email = 1
		target.employee = target.employee or frappe.db.get_value(
			"Employee", {"job_offer": source.name}, "name"
		)

		raw_args = getattr(frappe.flags, "args", None)
		parsed_args = frappe.parse_json(raw_args) if raw_args else {}
		template_name = employee_onboarding_template or (
			parsed_args.get("employee_onboarding_template") if isinstance(parsed_args, dict) else None
		)
		if not template_name:
			return

		template = frappe.get_doc("Employee Onboarding Template", template_name)
		target.employee_onboarding_template = template.name

		for target_field, template_field in (
			("company", "company"),
			("department", "department"),
			("designation", "designation"),
			("employee_grade", "employee_grade"),
		):
			if not target.get(target_field) and template.get(template_field):
				target.set(target_field, template.get(template_field))

		target.set("activities", [])
		for activity in template.get("activities") or []:
			row = {field: activity.get(field) for field in ACTIVITY_FIELDS}
			target.append("activities", row)

	return get_mapped_doc(
		"Job Offer",
		source_name,
		{
			"Job Offer": {
				"doctype": "Employee Onboarding",
				"field_map": {
					"name": "job_offer",
					"job_applicant": "job_applicant",
					"applicant_name": "employee_name",
					"company": "company",
					"department": "department",
					"designation": "designation",
					"grade": "employee_grade",
					"holiday_list": "holiday_list",
					"date_of_joining": "date_of_joining",
				},
			}
		},
		target_doc,
		set_missing_values,
	)


@frappe.whitelist()
def get_job_offer_onboarding_links(job_offer: str) -> dict:
	"""Return linked Appointment Letter and non-cancelled Employee Onboarding in one RPC."""
	if not job_offer:
		return {"appointment_letter": None, "employee_onboarding": None}

	return {
		"appointment_letter": frappe.db.get_value(
			"Appointment Letter", {"job_offer": job_offer}, "name"
		),
		"employee_onboarding": frappe.db.get_value(
			"Employee Onboarding",
			{"job_offer": job_offer, "docstatus": ["!=", 2]},
			"name",
		),
	}
