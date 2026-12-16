# Copyright (c) 2026, Beveren Software and Contributors
# See license.txt

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from jabeen.jabeen.doctype.business_trip.business_trip import _find_allowance_policy
from jabeen.services import position_grading_policy


class TestPositionGradingPolicy(UnitTestCase):
	def test_seeded_employee_types_and_levels(self):
		for et in (
			"Saudi Employees",
			"Eastern Province and Arab Employees",
			"Foreign Employees",
		):
			self.assertTrue(frappe.db.exists("Employee Type", et))

		for lvl in (
			"Chief Executive Officer",
			"General Managers / Consultants",
			"Department Directors",
			"Section Heads",
			"Supervisors, Managers, Specialists & Coordinators",
		):
			self.assertTrue(frappe.db.exists("Level", lvl))

	def test_validate_grade_against_designation_on_employee(self):
		meta = frappe.get_meta("Employee", cached=False)
		for fname in (
			"custom_employee_type",
			"custom_level",
			"custom_grade_group",
			"custom_min_salary",
			"custom_avg_salary",
			"custom_max_salary",
		):
			self.assertIsNone(meta.get_field(fname))

		doc = SimpleNamespace(
			doctype="Employee",
			designation="Test Specialist",
			grade="B1",
		)
		info = {
			"level": "Supervisors, Managers, Specialists & Coordinators",
			"grade_group": "B",
			"employee_type": "Foreign Employees",
			"allowed_grades": ["B3"],
		}

		with patch.object(
			position_grading_policy,
			"get_allowed_grades_for_designation",
			return_value=info,
		):
			with self.assertRaises(frappe.ValidationError):
				position_grading_policy.validate_grade_against_designation(doc)

			doc.grade = "B3"
			position_grading_policy.validate_grade_against_designation(doc)

	def test_validate_grade_for_salary_structure_assignment_and_job_offer(self):
		info = {
			"level": "Section Heads",
			"grade_group": "C",
			"employee_type": "Saudi Employees",
			"allowed_grades": ["C1", "C2", "C3", "C4"],
		}
		ssa = SimpleNamespace(
			doctype="Salary Structure Assignment",
			employee="HR-EMP-0001",
			designation="Head of Procurement Section",
			grade="B1",
		)
		jo = SimpleNamespace(
			doctype="Job Offer",
			designation="Head of Procurement Section",
			custom_employee_type="Saudi Employees",
			grade="C2",
		)

		with (
			patch.object(frappe.db, "get_value", return_value="Saudi Employees"),
			patch.object(
				position_grading_policy,
				"get_allowed_grades_for_designation",
				return_value=info,
			),
		):
			with self.assertRaises(frappe.ValidationError):
				position_grading_policy.validate_grade_against_designation(ssa)

			position_grading_policy.validate_grade_against_designation(jo)

	def test_business_trip_allowance_matches_by_level(self):
		ps = frappe._dict(
			business_trip_allowance_policies=[
				SimpleNamespace(
					designation=None,
					level="Department Directors",
					is_default=0,
					ticket_class="Business",
					domestic_allowance=800,
					international_allowance=1500,
				),
				SimpleNamespace(
					designation=None,
					level=None,
					is_default=1,
					ticket_class="Economy",
					domestic_allowance=300,
					international_allowance=600,
				),
			]
		)
		with patch.object(frappe, "get_cached_value", return_value="Department Directors"):
			row = _find_allowance_policy(ps, "Director of Finance")

		self.assertIsNotNone(row)
		self.assertEqual(row.level, "Department Directors")
		self.assertEqual(row.domestic_allowance, 800)

	def test_employee_grade_tree_view(self):
		meta = frappe.get_meta("Employee Grade", cached=False)
		self.assertEqual(meta.is_tree, 1)
		self.assertEqual(meta.nsm_parent_field, "custom_parent_grade")

		roots = position_grading_policy.get_employee_grade_children(is_root=True)
		root_names = {r["value"] for r in roots}
		self.assertTrue({"A", "B", "C", "D", "E", "F", "G"}.issubset(root_names))

		b_children = position_grading_policy.get_employee_grade_children(parent="B")
		self.assertEqual([r["value"] for r in b_children], ["B1", "B2", "B3"])

	def test_category_level_mapping_and_designation_validation(self):
		self.assertEqual(frappe.db.get_value("Category", "CEO", "level"), "Chief Executive Officer")
		self.assertEqual(
			frappe.db.get_value("Category", "Specialist", "level"),
			"Supervisors, Managers, Specialists & Coordinators",
		)

		bad_des = SimpleNamespace(custom_level="Section Heads", custom_category="Specialist")
		with self.assertRaises(frappe.ValidationError):
			position_grading_policy.validate_designation_category(bad_des)

		ok_des = SimpleNamespace(
			custom_level="Supervisors, Managers, Specialists & Coordinators",
			custom_category="Specialist",
		)
		position_grading_policy.validate_designation_category(ok_des)
