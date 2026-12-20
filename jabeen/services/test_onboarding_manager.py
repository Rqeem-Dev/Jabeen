"""Unit tests for Job Offer -> Appointment Letter / Employee Onboarding mappers."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from jabeen.services.onboarding_manager import (
	make_appointment_letter,
	make_employee_onboarding,
)


class TestOnboardingManager(IntegrationTestCase):
	def setUp(self):
		self.company = frappe.get_all("Company", pluck="name", limit=1)[0]
		self.designation = frappe.get_all("Designation", pluck="name", limit=1)[0]
		self.department = frappe.db.get_value(
			"Department", {"company": self.company, "is_group": 0}, "name"
		)

		self.applicant = frappe.get_doc(
			{
				"doctype": "Job Applicant",
				"applicant_name": "_Test Onboarding Applicant",
				"email_id": f"onboarding_test_{frappe.generate_hash(length=6)}@example.com",
				"designation": self.designation,
				"country": "Saudi Arabia",
				"resume_attachment": "/files/test_resume.pdf",
				"status": "Open",
			}
		).insert(ignore_permissions=True)

		self.joining_date = add_days(nowdate(), 14)
		self.job_offer = frappe.get_doc(
			{
				"doctype": "Job Offer",
				"job_applicant": self.applicant.name,
				"applicant_name": self.applicant.applicant_name,
				"applicant_email": self.applicant.email_id,
				"company": self.company,
				"department": self.department,
				"designation": self.designation,
				"offer_date": nowdate(),
				"date_of_joining": self.joining_date,
				"status": "Draft",
			}
		)
		self.job_offer.flags.ignore_validate = True
		self.job_offer.insert(ignore_permissions=True)

		self.template = frappe.get_doc(
			{
				"doctype": "Employee Onboarding Template",
				"title": f"_Test Onboarding Template {frappe.generate_hash(length=6)}",
				"company": self.company,
				"department": self.department,
				"designation": self.designation,
				"activities": [
					{
						"activity_name": "Collect Signed Documents",
						"duration": 2,
						"required_for_employee_creation": 1,
					},
					{
						"activity_name": "IT Account Setup",
						"duration": 3,
					},
				],
			}
		).insert(ignore_permissions=True)

	def test_make_appointment_letter_prefills_fields(self):
		letter = make_appointment_letter(self.job_offer.name)

		self.assertEqual(letter.doctype, "Appointment Letter")
		self.assertEqual(letter.job_offer, self.job_offer.name)
		self.assertEqual(letter.applicant_name, self.job_offer.applicant_name)
		self.assertEqual(letter.applicant_email, self.job_offer.applicant_email)
		self.assertEqual(letter.company, self.job_offer.company)
		self.assertEqual(str(letter.appointment_date), str(self.joining_date))
		self.assertEqual(str(letter.letter_date), str(nowdate()))

	def test_make_employee_onboarding_prefills_fields_and_template(self):
		onboarding = make_employee_onboarding(
			self.job_offer.name,
			employee_onboarding_template=self.template.name,
		)

		self.assertEqual(onboarding.doctype, "Employee Onboarding")
		self.assertEqual(onboarding.job_offer, self.job_offer.name)
		self.assertEqual(onboarding.job_applicant, self.applicant.name)
		self.assertEqual(onboarding.employee_name, self.job_offer.applicant_name)
		self.assertEqual(onboarding.company, self.company)
		self.assertEqual(onboarding.department, self.department)
		self.assertEqual(onboarding.designation, self.designation)
		self.assertEqual(str(onboarding.date_of_joining), str(self.joining_date))
		self.assertEqual(str(onboarding.boarding_begins_on), str(self.joining_date))
		self.assertEqual(onboarding.notify_users_by_email, 1)
		self.assertEqual(onboarding.employee_onboarding_template, self.template.name)
		self.assertEqual(len(onboarding.activities), 2)
		self.assertEqual(
			[a.activity_name for a in onboarding.activities],
			["Collect Signed Documents", "IT Account Setup"],
		)

	def test_make_employee_onboarding_reads_template_from_flags_args(self):
		previous_args = getattr(frappe.flags, "args", None)
		frappe.flags.args = {"employee_onboarding_template": self.template.name}
		try:
			onboarding = make_employee_onboarding(self.job_offer.name)
		finally:
			frappe.flags.args = previous_args

		self.assertEqual(onboarding.employee_onboarding_template, self.template.name)
		self.assertEqual(len(onboarding.activities), 2)
