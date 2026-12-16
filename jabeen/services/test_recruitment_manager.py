# Copyright (c) 2026, Beveren Software and Contributors
# See license.txt

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from jabeen.services import recruitment_manager


class TestRecruitmentManager(UnitTestCase):
	def test_job_requisition_expected_compensation_hidden(self):
		meta = frappe.get_meta("Job Requisition", cached=False)
		df = meta.get_field("expected_compensation")
		self.assertIsNotNone(df)
		self.assertEqual(df.hidden, 1)
		self.assertEqual(df.reqd, 0)

	def test_job_applicant_fields_and_web_form(self):
		meta = frappe.get_meta("Job Applicant", cached=False)
		self.assertEqual(meta.get_field("resume_attachment").reqd, 1)
		for fname in ("salary_expectation_tab", "currency", "lower_range", "upper_range"):
			self.assertEqual(meta.get_field(fname).hidden, 1)

		if frappe.db.exists("Web Form", "job-application"):
			wf = frappe.get_doc("Web Form", "job-application")
			by_name = {f.fieldname: f for f in wf.web_form_fields if f.fieldname}
			self.assertEqual(by_name["resume_attachment"].reqd, 1)
			for fname in ("currency", "lower_range", "upper_range"):
				self.assertEqual(by_name[fname].hidden, 1)

	def test_job_applicant_requires_resume_attachment(self):
		doc = SimpleNamespace(
			resume_attachment="",
			country="Saudi Arabia",
			status="Open",
			is_new=lambda: True,
			has_value_changed=lambda _f: False,
		)
		with self.assertRaises(frappe.ValidationError):
			recruitment_manager.validate_job_applicant(doc, "before_insert")

	def test_job_applicant_auto_rejects_non_gcc_when_enabled(self):
		doc = SimpleNamespace(
			resume_attachment="/files/cv.pdf",
			country="India",
			status="Open",
			is_new=lambda: True,
			has_value_changed=lambda _f: True,
		)
		with patch.object(
			recruitment_manager,
			"get_allowed_applicant_countries",
			return_value=(True, set(recruitment_manager.DEFAULT_GCC_COUNTRIES)),
		):
			recruitment_manager.validate_job_applicant(doc, "before_insert")

		self.assertEqual(doc.status, "Rejected")

	def test_job_applicant_allows_gcc_or_disabled_rule(self):
		gcc_doc = SimpleNamespace(
			resume_attachment="/files/cv.pdf",
			country="United Arab Emirates",
			status="Open",
			is_new=lambda: True,
			has_value_changed=lambda _f: True,
		)
		with patch.object(
			recruitment_manager,
			"get_allowed_applicant_countries",
			return_value=(True, set(recruitment_manager.DEFAULT_GCC_COUNTRIES)),
		):
			recruitment_manager.validate_job_applicant(gcc_doc, "before_insert")
		self.assertEqual(gcc_doc.status, "Open")

		non_gcc_doc = SimpleNamespace(
			resume_attachment="/files/cv.pdf",
			country="India",
			status="Open",
			is_new=lambda: True,
			has_value_changed=lambda _f: True,
		)
		with patch.object(
			recruitment_manager,
			"get_allowed_applicant_countries",
			return_value=(False, set(recruitment_manager.DEFAULT_GCC_COUNTRIES)),
		):
			recruitment_manager.validate_job_applicant(non_gcc_doc, "before_insert")
		self.assertEqual(non_gcc_doc.status, "Open")

	def test_hr_settings_gcc_seeded(self):
		hr_settings = frappe.get_doc("HR Settings")
		self.assertEqual(hr_settings.custom_enable_non_gcc_auto_reject, 1)
		countries = {r.country for r in hr_settings.custom_allowed_applicant_countries}
		self.assertTrue(set(recruitment_manager.DEFAULT_GCC_COUNTRIES).issubset(countries))

	def test_job_offer_expected_joining_date_prerequisite_and_workflow(self):
		meta = frappe.get_meta("Job Offer", cached=False)
		doj = meta.get_field("date_of_joining")
		self.assertEqual(doj.label, "Expected Joining Date")
		self.assertEqual(doj.reqd, 0)
		self.assertEqual(doj.allow_on_submit, 1)
		self.assertIsNotNone(meta.get_field("custom_prerequisite_tab"))
		self.assertIsNotNone(meta.get_field("custom_medical_verification"))
		self.assertIsNotNone(meta.get_field("custom_police_verification"))

		wf_name = frappe.db.get_value("Workflow", {"document_type": "Job Offer", "is_active": 1}, "name")
		self.assertIsNone(wf_name)
		status_df = meta.get_field("status")
		self.assertIn("Awaiting CEO", (status_df.options or "").splitlines())
		self.assertEqual(status_df.read_only_depends_on or "", "")

		no_doj_ok_doc = SimpleNamespace(
			status="Accepted",
			date_of_joining=None,
			custom_medical_verification="/files/med.pdf",
			custom_police_verification="/files/pol.pdf",
		)
		with patch.object(frappe, "msgprint") as mock_msgprint:
			recruitment_manager.validate_job_offer_prerequisites(no_doj_ok_doc)
		mock_msgprint.assert_called_once()

		missing_doc = SimpleNamespace(
			status="Accepted",
			date_of_joining="2026-12-20",
			custom_medical_verification="/files/med.pdf",
			custom_police_verification="",
		)
		with self.assertRaises(frappe.ValidationError):
			recruitment_manager.validate_job_offer_prerequisites(missing_doc)

		ok_doc = SimpleNamespace(
			status="Accepted",
			date_of_joining="2026-12-20",
			custom_medical_verification="/files/med.pdf",
			custom_police_verification="/files/pol.pdf",
		)
		recruitment_manager.validate_job_offer_prerequisites(ok_doc)

	def test_interview_type_weightage_validation(self):
		bad_it = SimpleNamespace(
			expected_skill_set=[
				SimpleNamespace(skill="Communication", custom_weightage=60),
				SimpleNamespace(skill="Leadership", custom_weightage=30),
			]
		)
		with self.assertRaises(frappe.ValidationError):
			recruitment_manager.validate_interview_type(bad_it)

		good_it = SimpleNamespace(
			expected_skill_set=[
				SimpleNamespace(skill="Communication", custom_weightage=60),
				SimpleNamespace(skill="Leadership", custom_weightage=40),
			]
		)
		recruitment_manager.validate_interview_type(good_it)

	def test_interview_feedback_scoring_weightage_and_rules(self):
		# Missing department when Recommend to Other Dept
		bad_dept = SimpleNamespace(
			result="Recommend to Other Dept",
			custom_recommended_department="",
			docstatus=0,
			feedback="",
			interview_type=None,
			skill_assessment=[],
		)
		with self.assertRaises(frappe.ValidationError):
			recruitment_manager.validate_interview_feedback(bad_dept)

		# Missing feedback on submit
		bad_submit = SimpleNamespace(
			result="Cleared",
			docstatus=1,
			feedback="   ",
			interview_type=None,
			skill_assessment=[],
		)
		with self.assertRaises(frappe.ValidationError):
			recruitment_manager.validate_interview_feedback(bad_submit)

		# 0-10 score sync + weighted average: (8/10 * 70 + 6/10 * 30) / 100 = 0.74
		fb = SimpleNamespace(
			result="Recommend to Other Dept",
			custom_recommended_department="Finance",
			docstatus=1,
			feedback="Strong candidate for Finance.",
			interview_type=None,
			average_rating=0,
			skill_assessment=[
				SimpleNamespace(skill="Communication", custom_weightage=70, custom_score=8, rating=0),
				SimpleNamespace(skill="Leadership", custom_weightage=30, custom_score=None, rating=0.6),
			],
		)
		recruitment_manager.validate_interview_feedback(fb)
		self.assertAlmostEqual(fb.skill_assessment[0].rating, 0.8)
		self.assertAlmostEqual(fb.skill_assessment[1].custom_score, 6.0)
		self.assertAlmostEqual(fb.average_rating, 0.74)
