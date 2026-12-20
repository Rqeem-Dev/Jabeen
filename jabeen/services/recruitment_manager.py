"""Recruitment rules and validations for Jabeen."""

import frappe
from frappe import _
from frappe.utils import cint, flt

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
	"""Require Expected Joining Date, Medical Verification, and Criminal Record Verification before Accepted."""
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
		missing.append(_("Criminal Record Verification"))

	if missing:
		frappe.throw(
			_("Please attach {0} in the Prerequisite tab before marking this Job Offer as Accepted.").format(
				" and ".join(missing)
			),
			title=_("Missing Prerequisite Documents"),
		)


def validate_interview_type(doc, method: str | None = None) -> None:
	"""Validate that skill weightages on Interview Type sum to 100% when configured."""
	rows = getattr(doc, "expected_skill_set", None) or []
	weightages = [flt(getattr(row, "custom_weightage", 0)) for row in rows]
	if any(w < 0 for w in weightages):
		frappe.throw(_("Skill Weightage (%) cannot be negative."))

	total_weightage = sum(weightages)
	if total_weightage > 0 and abs(total_weightage - 100.0) > 0.01:
		frappe.throw(
			_("Total Skill Weightage (%) must equal 100%. Current total: {0}%.").format(
				flt(total_weightage, 2)
			),
			title=_("Invalid Skill Weightage"),
		)


def validate_interview_feedback(doc, method: str | None = None) -> None:
	"""Sync 0-10 score & star rating, apply skill weightages, and enforce feedback rules."""
	if getattr(doc, "result", None) == "Recommend to Other Dept" and not getattr(
		doc, "custom_recommended_department", None
	):
		frappe.throw(
			_("Please select the Recommended Department when Result is Recommend to Other Dept."),
			title=_("Department Required"),
		)

	if getattr(doc, "docstatus", 0) == 1 and not (getattr(doc, "feedback", None) or "").strip():
		frappe.throw(
			_("Feedback description is mandatory before submitting Interview Feedback."),
			title=_("Feedback Required"),
		)

	weightage_map: dict[str, float] = {}
	if getattr(doc, "interview_type", None) and frappe.db.exists("Interview Type", doc.interview_type):
		for es in frappe.get_all(
			"Expected Skill Set",
			filters={"parent": doc.interview_type},
			fields=["skill", "custom_weightage"],
		):
			weightage_map[es.skill] = flt(es.custom_weightage)

	rows = getattr(doc, "skill_assessment", None) or []
	weighted_sum = 0.0
	weight_total = 0.0
	simple_sum = 0.0

	for row in rows:
		if not flt(getattr(row, "custom_weightage", 0)) and row.skill in weightage_map:
			row.custom_weightage = weightage_map[row.skill]

		score = getattr(row, "custom_score", None)
		rating = flt(getattr(row, "rating", 0))

		if score not in (None, ""):
			score_val = flt(score)
			if score_val < 0 or score_val > 10:
				frappe.throw(_("Score (0-10) for skill {0} must be between 0 and 10.").format(row.skill))
			if abs(rating - (score_val / 10.0)) > 0.001:
				rating = flt(score_val / 10.0, 4)
				row.rating = rating
		elif rating:
			row.custom_score = flt(rating * 10.0, 2)

		w = flt(getattr(row, "custom_weightage", 0))
		weighted_sum += rating * w
		weight_total += w
		simple_sum += rating

	if rows:
		if weight_total > 0:
			doc.average_rating = flt(weighted_sum / weight_total, 4)
		else:
			doc.average_rating = flt(simple_sum / len(rows), 4)
