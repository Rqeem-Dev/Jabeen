"""Whitelisted API endpoints for Internal Service Management."""

import json

import frappe
from frappe import _

from jabeen.service.doctype.sla_settings.sla_settings import (
	get_service_item_config,
	get_service_type_mapping,
)
from jabeen.services.internal_service_manager import make_purchase_mr_from_task


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_allowed_service_types(doctype, txt, searchfield, start, page_len, filters):
	"""Return active Service Types mapped to the requesting company."""
	if isinstance(filters, str):
		filters = json.loads(filters)

	company = (filters or {}).get("company")
	if not company:
		return []

	settings = frappe.get_cached_doc("SLA Settings")
	allowed_types = [
		row.service_type
		for row in settings.service_type_mappings
		if row.is_active and row.requesting_company == company
	]
	if not allowed_types:
		return []

	return frappe.get_all(
		"Service Type",
		filters={
			"name": ["in", allowed_types],
			"is_active": 1,
			"service_type_name": ["like", f"%{txt or ''}%"],
		},
		fields=["name", "description"],
		order_by="name asc",
		start=int(start or 0),
		page_length=int(page_len or 20),
		as_list=True,
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_service_items(doctype, txt, searchfield, start, page_len, filters):
	"""Return active Items configured under the selected Service Type in Internal Service Settings."""
	if isinstance(filters, str):
		filters = json.loads(filters)

	service_type = (filters or {}).get("service_type")
	if not service_type:
		return []

	settings = frappe.get_cached_doc("SLA Settings")
	item_codes = [
		row.item_code
		for row in settings.service_items
		if row.is_active and row.service_type == service_type
	]
	if not item_codes:
		return []

	search_txt = f"%{txt or ''}%"
	return frappe.db.sql(
		"""
		SELECT name, item_name, item_group
		FROM `tabItem`
		WHERE name IN %(item_codes)s
			AND disabled = 0
			AND has_variants = 0
			AND (name LIKE %(txt)s OR item_name LIKE %(txt)s)
		ORDER BY item_name ASC, name ASC
		LIMIT %(page_len)s OFFSET %(start)s
		""",
		{
			"item_codes": tuple(item_codes),
			"txt": search_txt,
			"page_len": int(page_len or 20),
			"start": int(start or 0),
		},
	)


@frappe.whitelist()
def get_service_type_details(company: str, service_type: str) -> dict:
	"""Return the mapped providing company for a requesting company and service type."""
	frappe.has_permission("Service Request", "read", throw=True)
	if not company or not service_type:
		return {}

	mapping = get_service_type_mapping(company, service_type)
	if not mapping:
		return {}

	return {
		"providing_company": mapping.providing_company,
	}


@frappe.whitelist()
def get_service_item_details(service_type: str, item_code: str) -> dict:
	"""Return configured execution type, rate, department, assignee, and SLA for a Service Type and Item."""
	frappe.has_permission("Service Request", "read", throw=True)
	if not service_type or not item_code:
		return {}

	config = get_service_item_config(service_type, item_code)
	if not config:
		return {}

	is_fixed = float(config.rate or 0) > 0
	return {
		"service_type": config.service_type,
		"rate": config.rate if is_fixed else 0.0,
		"margin_percentage": 0.0 if is_fixed else config.margin_percentage,
		"department": config.department,
		"assignee": config.assignee,
		"sla_duration": int(config.sla_duration or 0),
		"sla_calculation_type": config.sla_calculation_type or "Working Days",
	}


@frappe.whitelist()
def create_purchase_material_request(source_name: str, target_doc=None):
	"""Mapped doc wrapper to create a Purchase Material Request from a Vendor-Dependent Task."""
	return make_purchase_mr_from_task(source_name, target_doc=target_doc)


@frappe.whitelist()
def get_service_request_tasks(service_request: str) -> list[dict]:
	"""Return all non-cancelled Tasks linked to a Service Request for the inline Tasks tab."""
	if not service_request:
		return []

	frappe.has_permission("Service Request", "read", service_request, throw=True)

	tasks = frappe.get_all(
		"Task",
		filters={"jabeen_service_request": service_request, "status": ["!=", "Cancelled"]},
		fields=[
			"name",
			"subject",
			"company",
			"department",
			"status",
			"exp_end_date",
			"jabeen_service_type",
			"jabeen_service_item",
			"jabeen_is_vendor_dependent",
			"jabeen_completion_details",
			"completed_by",
			"completed_on",
		],
		order_by="creation asc",
	)
	if not tasks:
		return []

	item_codes = list({t.jabeen_service_item for t in tasks if t.jabeen_service_item})
	item_names = {}
	if item_codes:
		for row in frappe.get_all("Item", filters={"name": ["in", item_codes]}, fields=["name", "item_name"]):
			item_names[row.name] = row.item_name

	task_names = [t.name for t in tasks]
	todos = frappe.get_all(
		"ToDo",
		filters={
			"reference_type": "Task",
			"reference_name": ["in", task_names],
			"status": ["!=", "Cancelled"],
		},
		fields=["reference_name", "allocated_to"],
		order_by="creation desc",
	)
	assignee_map = {}
	for todo in todos:
		lst = assignee_map.setdefault(todo.reference_name, [])
		if todo.allocated_to and todo.allocated_to not in lst:
			lst.append(todo.allocated_to)

	for t in tasks:
		t["assignees"] = assignee_map.get(t.name) or []
		t["assigned_to"] = ", ".join(t["assignees"])
		t["service_name"] = item_names.get(t.jabeen_service_item) or t.jabeen_service_item or t.subject

	return tasks


@frappe.whitelist()
def assign_service_request_task(task_name: str, assign_to: str) -> dict:
	"""Assign an additional user to a Task from the Service Request Tasks tab."""
	from frappe.desk.form import assign_to as assign_to_helper

	task = frappe.get_doc("Task", task_name)
	if not task.jabeen_service_request:
		frappe.throw(frappe._("Task {0} is not linked to a Service Request.").format(task.name))

	frappe.has_permission("Service Request", "read", task.jabeen_service_request, throw=True)
	if not assign_to:
		frappe.throw(frappe._("Please select a User to assign."))

	assign_to_helper._add(
		{
			"assign_to": [assign_to],
			"doctype": "Task",
			"name": task.name,
			"description": task.subject,
		},
		ignore_permissions=True,
	)
	return {"name": task.name, "assigned_to": assign_to}


@frappe.whitelist()
def update_service_request_task(
	task_name: str,
	status: str,
	completion_details: str | None = None,
	exp_end_date: str | None = None,
) -> dict:
	"""Update a linked Task directly from the Service Request Tasks tab."""
	task = frappe.get_doc("Task", task_name)
	if not task.jabeen_service_request:
		frappe.throw(frappe._("Task {0} is not linked to a Service Request.").format(task.name))

	frappe.has_permission("Service Request", "read", task.jabeen_service_request, throw=True)

	task.status = status
	if completion_details is not None:
		task.jabeen_completion_details = completion_details
	if exp_end_date:
		task.exp_end_date = exp_end_date

	task.save(ignore_permissions=True)
	return {"name": task.name, "status": task.status}
