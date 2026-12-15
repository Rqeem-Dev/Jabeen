"""Recruitment rules and validations for Jabeen."""

import frappe
from frappe import _
from frappe.utils import cint

DEFAULT_GCC_COUNTRIES = (
	"Saudi Arabia",
	"United Arab Emirates",
	"Kuwait",
	"Bahrain",
	"Qatar",
	"Oman",
)


def get_allowed_applicant_countries() -> tuple[bool, set[str]]:
	"""Return (auto_reject_enabled, allowed_countries) from HR Settings."""
	if not frappe.db.exists("DocType", "HR Settings"):
		return False, set(DEFAULT_GCC_COUNTRIES)

	hr_settings = frappe.get_cached_doc("HR Settings")
	enabled = bool(cint(getattr(hr_settings, "custom_enable_non_gcc_auto_reject", 0)))
	rows = getattr(hr_settings, "custom_allowed_applicant_countries", None) or []
	countries = {row.country for row in rows if getattr(row, "country", None)}
	if not countries:
		countries = set(DEFAULT_GCC_COUNTRIES)
	return enabled, countries


def validate_job_applicant(doc, method: str | None = None) -> None:
	"""Enforce mandatory resume attachment and auto-reject non-GCC applicants internally."""
	if not getattr(doc, "resume_attachment", None):
		frappe.throw(_("Resume Attachment is mandatory for Job Applicant."))

	enabled, allowed_countries = get_allowed_applicant_countries()
	if not enabled or not getattr(doc, "country", None):
		return

	should_check = doc.is_new() or method == "before_insert" or doc.has_value_changed("country")
	if should_check and doc.country not in allowed_countries:
		doc.status = "Rejected"


def validate_job_offer_prerequisites(doc, method: str | None = None) -> None:
	"""Require Expected Joining Date, Medical Verification, and Police Verification before Accepted."""
	if getattr(doc, "status", None) != "Accepted":
		return

	if not getattr(doc, "date_of_joining", None):
		frappe.msgprint(
			_("Expected Joining Date is not filled for this Accepted Job Offer."),
			title=_("Expected Joining Date Missing"),
			indicator="orange",
		)

	missing = []
	if not getattr(doc, "custom_medical_verification", None):
		missing.append(_("Medical Verification"))
	if not getattr(doc, "custom_police_verification", None):
		missing.append(_("Police Verification"))

	if missing:
		frappe.throw(
			_("Please attach {0} in the Prerequisite tab before marking this Job Offer as Accepted.").format(
				" and ".join(missing)
			),
			title=_("Missing Prerequisite Documents"),
		)
