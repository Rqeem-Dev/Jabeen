"""Position, Level, Grade Group, Grade filtering, and Salary Scale helpers for Jabeen."""

import frappe
from frappe import _
from frappe.utils import flt


@frappe.whitelist()
def get_allowed_grade_groups_for_designation(
	level: str | None = None,
	employee_type: str | None = None,
) -> list[str]:
	"""Return Grade Group names (Employee Grade with custom_is_group=1) matching Level and Employee Type."""
	policy_filters: dict = {"is_active": 1}
	if level:
		policy_filters["level"] = level

	policies = frappe.get_all(
		"Grading Policy",
		filters=policy_filters,
		fields=["name", "grade_group"],
	)
	if policies:
		if employee_type:
			policy_names = [p.name for p in policies]
			matched_parents = set(
				frappe.get_all(
					"Grading Policy Salary Scale",
					filters={"parent": ["in", policy_names], "employee_type": employee_type},
					pluck="parent",
				)
			)
			groups = [p.grade_group for p in policies if p.name in matched_parents and p.grade_group]
			if groups:
				return list(dict.fromkeys(groups))
		else:
			groups = [p.grade_group for p in policies if p.grade_group]
			if groups:
				return list(dict.fromkeys(groups))

	return frappe.get_all("Employee Grade", filters={"custom_is_group": 1}, pluck="name")


@frappe.whitelist()
def get_allowed_grades_for_designation(
	designation: str | None = None,
	employee_type: str | None = None,
) -> dict:
	"""Resolve Level, Grade Group, and allowed child Employee Grades for a Designation & Employee Type."""
	if not designation or not frappe.db.exists("Designation", designation):
		return {"level": None, "grade_group": None, "employee_type": employee_type, "allowed_grades": []}

	des = frappe.get_cached_value(
		"Designation",
		designation,
		["custom_level", "custom_employee_type", "custom_grade_group"],
		as_dict=True,
	)
	if not des:
		return {"level": None, "grade_group": None, "employee_type": employee_type, "allowed_grades": []}

	effective_et = employee_type or des.custom_employee_type
	grade_group = des.custom_grade_group
	allowed_grades: list[str] = []

	if grade_group:
		child_grades = frappe.get_all(
			"Employee Grade",
			filters={"custom_parent_grade": grade_group, "custom_is_group": 0},
			pluck="name",
			order_by="name asc",
		)
		base_grades = child_grades or [grade_group]

		if effective_et:
			policy_names = frappe.get_all(
				"Grading Policy",
				filters={"grade_group": grade_group, "is_active": 1},
				pluck="name",
			)
			if policy_names:
				scale_grades = frappe.get_all(
					"Grading Policy Salary Scale",
					filters={
						"parent": ["in", policy_names],
						"employee_type": effective_et,
						"grade": ["in", base_grades],
					},
					pluck="grade",
				)
				allowed_grades = [g for g in base_grades if g in set(scale_grades)] or base_grades
			else:
				allowed_grades = base_grades
		else:
			allowed_grades = base_grades

	return {
		"level": des.custom_level,
		"grade_group": grade_group,
		"employee_type": effective_et,
		"allowed_grades": allowed_grades,
	}


@frappe.whitelist()
def get_grade_salary_range(
	employee_type: str | None = None,
	grade: str | None = None,
) -> dict:
	"""Return Min / Average / Max salary from active Grading Policy Salary Scale."""
	empty = {"minimum_salary": 0.0, "average_salary": 0.0, "maximum_salary": 0.0}
	if not employee_type or not grade:
		return empty

	active_policies = frappe.get_all("Grading Policy", filters={"is_active": 1}, pluck="name")
	if not active_policies:
		return empty

	rows = frappe.get_all(
		"Grading Policy Salary Scale",
		filters={"parent": ["in", active_policies], "employee_type": employee_type, "grade": grade},
		fields=["minimum_salary", "average_salary", "maximum_salary"],
		limit=1,
	)
	if not rows:
		return empty

	row = rows[0]
	return {
		"minimum_salary": flt(row.minimum_salary),
		"average_salary": flt(row.average_salary),
		"maximum_salary": flt(row.maximum_salary),
	}


def validate_grade_against_designation(doc, method: str | None = None) -> None:
	"""Validate Grade against Designation's Grade Group and Employee Type configuration."""
	designation = getattr(doc, "designation", None)
	employee_type = getattr(doc, "custom_employee_type", None)

	info = get_allowed_grades_for_designation(designation, employee_type)
	allowed = info.get("allowed_grades") or []

	if getattr(doc, "grade", None) and info.get("grade_group") and allowed and doc.grade not in allowed:
		frappe.throw(
			_("Grade {0} is not allowed for Designation {1} (Grade Group: {2}). Allowed Grades: {3}").format(
				frappe.bold(doc.grade),
				frappe.bold(designation),
				frappe.bold(info["grade_group"]),
				", ".join(allowed),
			),
			title=_("Invalid Grade"),
		)


@frappe.whitelist()
def get_employee_grade_children(
	doctype: str = "Employee Grade",
	parent: str = "",
	is_root: str | bool = False,
	**filters,
) -> list[dict]:
	"""Return Employee Grade tree nodes using custom_parent_grade and custom_is_group."""
	frappe.has_permission("Employee Grade", "read", throw=True)
	parent_val = "" if frappe.sbool(is_root) or parent in ("", "All Grades") else parent

	query_kwargs = {
		"fields": ["name as value", "name as title", "custom_is_group as expandable"],
		"order_by": "name asc",
	}
	if parent_val:
		query_kwargs["filters"] = {"custom_parent_grade": parent_val}
	else:
		query_kwargs["or_filters"] = [
			["custom_parent_grade", "is", "not set"],
			["custom_parent_grade", "=", ""],
		]

	return frappe.get_all("Employee Grade", **query_kwargs)


@frappe.whitelist()
def add_employee_grade_node() -> str:
	"""Create an Employee Grade node from the Tree View dialog."""
	args = dict(frappe.form_dict)
	args.pop("cmd", None)
	is_root = frappe.sbool(args.pop("is_root", False))
	parent = args.pop("parent", None)

	doc = frappe.new_doc("Employee Grade")
	if args.get("__newname"):
		doc.__newname = args["__newname"]
	doc.custom_is_group = int(bool(args.get("custom_is_group")))
	if not is_root and parent and parent != "All Grades":
		doc.custom_parent_grade = parent

	doc.insert()
	return doc.name


def validate_designation_category(doc, method: str | None = None) -> None:
	"""Ensure Designation's Category belongs to its selected Level."""
	level = getattr(doc, "custom_level", None)
	category = getattr(doc, "custom_category", None)
	if not level or not category:
		return

	category_level = frappe.db.get_value("Category", category, "level")
	if category_level and category_level != level:
		frappe.throw(
			_("Category {0} belongs to Level {1}, not {2}.").format(
				frappe.bold(category), frappe.bold(category_level), frappe.bold(level)
			),
			title=_("Invalid Category"),
		)
