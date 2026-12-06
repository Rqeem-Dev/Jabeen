"""Server-side orchestration for Internal Service Management & SLA tracking."""

import frappe
from frappe import _
from frappe.desk.form import assign_to
from frappe.model.mapper import get_mapped_doc
from frappe.utils import flt, get_link_to_form, getdate, nowdate

from jabeen.service.doctype.sla_settings.sla_settings import (
	get_service_item_config,
	get_service_type_mapping,
)
from jabeen.services.sla_calculator import calculate_elapsed_days, get_sla_start_date


def create_tasks_for_service_request(sr_doc):
	"""Idempotently create one Task per item row on submitted Service Requests."""
	if sr_doc.docstatus != 1:
		return []

	mapping = get_service_type_mapping(sr_doc.requesting_company, sr_doc.service_type)
	if not mapping:
		frappe.throw(
			_("No active Service Type Mapping found for Company {0} and Service Type {1}.").format(
				frappe.bold(sr_doc.requesting_company), frappe.bold(sr_doc.service_type)
			)
		)

	created_tasks = []
	for item in sr_doc.items:
		existing_task = frappe.db.get_value(
			"Task",
			{
				"jabeen_service_request": sr_doc.name,
				"jabeen_service_request_item": item.name,
				"status": ["!=", "Cancelled"],
			},
			"name",
		)
		if existing_task:
			continue

		item_config = get_service_item_config(sr_doc.service_type, item.item_code)
		department = item_config.department if item_config else item.department
		assignee = (item_config.assignee if item_config else None) or item.assigned_to
		effective_rate = flt(item_config.rate) if item_config else flt(item.rate)
		is_vendor_dependent = 1 if effective_rate <= 0 else 0

		task = frappe.get_doc(
			{
				"doctype": "Task",
				"subject": f"{item.item_name or item.item_code} ({sr_doc.name})",
				"company": mapping.providing_company,
				"department": department,
				"status": "Open",
				"exp_end_date": item.sla_due_date or item.schedule_date or sr_doc.schedule_date,
				"description": item.description or "",
				"jabeen_service_request": sr_doc.name,
				"jabeen_service_request_item": item.name,
				"jabeen_service_type": sr_doc.service_type,
				"jabeen_service_item": item.item_code,
				"jabeen_is_vendor_dependent": is_vendor_dependent,
				"jabeen_requesting_company": sr_doc.requesting_company,
			}
		)
		task.insert(ignore_permissions=True)
		item.db_set("task", task.name)
		created_tasks.append(task.name)

		if assignee and frappe.db.exists("User", {"name": assignee, "enabled": 1}):
			assign_to._add(
				{
					"assign_to": [assignee],
					"doctype": "Task",
					"name": task.name,
					"description": task.subject,
				},
				ignore_permissions=True,
			)

	return created_tasks


def validate_internal_service_task(doc, method=None):
	"""Ensure Vendor-Dependent Tasks have a submitted Purchase Invoice before completion when required."""
	if not doc.jabeen_service_request or doc.status != "Completed":
		return

	if not doc.jabeen_is_vendor_dependent:
		return

	require_pi = frappe.db.get_single_value(
		"SLA Settings", "require_purchase_invoice_for_vendor_cost"
	)
	if not require_pi:
		return

	has_submitted_pi = frappe.db.exists(
		"Purchase Invoice",
		{"jabeen_source_task": doc.name, "docstatus": 1},
	)
	if not has_submitted_pi:
		frappe.throw(
			_(
				"Vendor-Dependent Task {0} requires at least one submitted Purchase Invoice before it can be marked Completed."
			).format(get_link_to_form("Task", doc.name))
		)


def handle_task_completion(doc, method=None):
	"""Update Service Request costs & SLA metrics once all Tasks for the Service Request are Completed."""
	if not doc.jabeen_service_request or doc.status != "Completed":
		return

	sr_name = doc.jabeen_service_request
	tasks = frappe.get_all(
		"Task",
		filters={"jabeen_service_request": sr_name, "status": ["!=", "Cancelled"]},
		fields=[
			"name",
			"status",
			"jabeen_service_request_item",
			"jabeen_service_item",
			"jabeen_is_vendor_dependent",
			"jabeen_completion_details",
			"department",
			"completed_by",
			"completed_on",
		],
	)
	if not tasks or any(t.status != "Completed" for t in tasks):
		return

	_complete_service_request(sr_name, tasks, trigger_task=doc)


def _complete_service_request(sr_name: str, tasks: list, trigger_task=None):
	sr = frappe.get_doc("Service Request", sr_name)
	if sr.docstatus != 1 or sr.completed_on:
		return sr

	holiday_list = frappe.db.get_single_value("SLA Settings", "holiday_list")
	sla_start = get_sla_start_date(sr)
	completed_on = (trigger_task.completed_on if trigger_task else None) or nowdate()

	task_by_sr_item = {t.jabeen_service_request_item: t for t in tasks if t.jabeen_service_request_item}
	completion_parts = []

	for sr_item in sr.items:
		task = task_by_sr_item.get(sr_item.name)
		item_config = get_service_item_config(sr.service_type, sr_item.item_code)
		effective_rate = flt(item_config.rate) if item_config else flt(sr_item.rate)
		is_vendor_dependent = effective_rate <= 0

		sr_item.task = task.name if task else sr_item.task
		sr_item.department = (task.department if task else None) or (
			item_config.department if item_config else sr_item.department
		)
		sr_item.assigned_to = (_get_task_assignee(task.name) if task else None) or (
			item_config.assignee if item_config else sr_item.assigned_to
		)

		if is_vendor_dependent:
			sr_item.vendor_cost = get_task_vendor_cost(task.name) if task else 0.0
			sr_item.margin_percentage = (
				flt(item_config.margin_percentage) if item_config else flt(sr_item.margin_percentage)
			)
			sr_item.rate = 0.0
		else:
			sr_item.vendor_cost = 0.0
			sr_item.margin_percentage = 0.0
			sr_item.rate = effective_rate

		task_completed_on = (task.completed_on if task else None) or completed_on
		if sr_item.sla_due_date:
			sr_item.sla_status = "Met" if getdate(task_completed_on) <= getdate(sr_item.sla_due_date) else "Breached"

		task_details = (task.jabeen_completion_details or "") if task else ""
		sr_item.completion_details = task_details
		if task and task_details:
			completion_parts.append(
				f"<p><strong>{frappe.utils.escape_html(sr_item.item_name or sr_item.item_code)} ({task.name}):</strong></p>{task_details}"
			)

	sr.calculate_totals()
	sr.completion_details = (
		"\n".join(completion_parts)
		if completion_parts
		else (trigger_task.jabeen_completion_details if trigger_task else "")
	)
	sr.completed_by = (trigger_task.completed_by if trigger_task else None) or frappe.session.user
	sr.completed_on = completed_on
	sr.status = "Completed"

	if sla_start:
		sr.actual_resolution_days = calculate_elapsed_days(
			sla_start, completed_on, "Working Days", holiday_list=holiday_list
		)
	if sr.sla_due_date:
		due = getdate(sr.sla_due_date)
		comp = getdate(completed_on)
		sr.sla_status = "Met" if comp <= due else "Breached"
		sr.sla_variance_days = flt((comp - due).days)

	sr.flags.ignore_validate_update_after_submit = True
	sr.save(ignore_permissions=True)

	close_related_purchase_requests(sr.name, [t.name for t in tasks])
	return sr


def update_overdue_service_requests():
	"""Daily job: mark submitted, uncompleted Service Requests past SLA Due Date as Overdue."""
	today = getdate(nowdate())
	overdue_srs = frappe.get_all(
		"Service Request",
		filters={
			"docstatus": 1,
			"completed_on": ["is", "not set"],
			"sla_due_date": ["<", today],
			"sla_status": ["in", ["", "Within SLA"]],
		},
		pluck="name",
	)
	for sr_name in overdue_srs:
		frappe.db.set_value(
			"Service Request",
			sr_name,
			{"sla_status": "Overdue", "status": "Overdue"},
		)
		frappe.db.sql(
			"""
			UPDATE `tabService Request Item`
			SET sla_status = 'Overdue'
			WHERE parent = %s
				AND sla_due_date < %s
				AND IFNULL(sla_status, '') IN ('', 'Within SLA')
			""",
			(sr_name, today),
		)


def _get_task_assignee(task_name: str) -> str | None:
	return frappe.db.get_value(
		"ToDo",
		{"reference_type": "Task", "reference_name": task_name, "status": ["!=", "Cancelled"]},
		"allocated_to",
		order_by="creation desc",
	)


def get_task_vendor_cost(task_name: str) -> float:
	"""Sum net amount (excluding VAT) across submitted Purchase Invoices linked to this Task."""
	result = frappe.db.sql(
		"""
		SELECT COALESCE(SUM(base_net_total), 0)
		FROM `tabPurchase Invoice`
		WHERE docstatus = 1 AND jabeen_source_task = %s
		""",
		(task_name,),
	)
	return flt(result[0][0]) if result else 0.0


def close_related_purchase_requests(sr_name: str, task_names: list[str] | None = None):
	"""Mark any external Purchase Material Requests linked to this Service Request or its Tasks as Completed."""
	or_filters = [{"jabeen_source_service_request": sr_name}]
	if task_names:
		or_filters.append({"jabeen_source_task": ["in", task_names]})

	purchase_mrs = frappe.get_all(
		"Material Request",
		filters={"docstatus": 1, "status": ["!=", "Cancelled"]},
		or_filters=or_filters,
		pluck="name",
	)
	for pmr_name in purchase_mrs:
		frappe.db.set_value("Material Request", pmr_name, "status", "Completed")


def propagate_task_reference_on_procurement(doc, method=None):
	"""Propagate jabeen_source_task and jabeen_source_service_request from source procurement docs."""
	if doc.get("jabeen_source_task"):
		return

	source_task = None
	source_sr = None

	for item in doc.get("items") or []:
		for source_dt, fieldname in (
			("Material Request", "material_request"),
			("Purchase Order", "purchase_order"),
			("Purchase Receipt", "purchase_receipt"),
		):
			if item.get(fieldname):
				ref = frappe.db.get_value(
					source_dt,
					item.get(fieldname),
					["jabeen_source_task", "jabeen_source_service_request"],
					as_dict=True,
				)
				if ref and (ref.jabeen_source_task or ref.jabeen_source_service_request):
					source_task = ref.jabeen_source_task
					source_sr = ref.jabeen_source_service_request
					break
		if source_task or source_sr:
			break

	if source_task:
		doc.jabeen_source_task = source_task
	if source_sr:
		doc.jabeen_source_service_request = source_sr


def make_purchase_mr_from_task(task_name: str, target_doc=None):
	"""Create an unsaved Purchase Material Request linked to a Vendor-Dependent Service Request Task."""
	task = frappe.get_doc("Task", task_name)
	task.check_permission("read")
	frappe.has_permission("Material Request", "create", throw=True)

	if not task.jabeen_service_request:
		frappe.throw(_("Task {0} is not linked to a Service Request.").format(task.name))
	if not task.jabeen_is_vendor_dependent:
		frappe.throw(_("Only Vendor-Dependent Tasks can initiate external Purchase Requests."))
	if task.status in ("Completed", "Cancelled"):
		frappe.throw(_("Cannot create a Purchase Request from a {0} Task.").format(task.status))

	def set_missing_values(source, target):
		target.material_request_type = "Purchase"
		target.company = source.company
		target.transaction_date = nowdate()
		target.schedule_date = source.exp_end_date or nowdate()
		target.jabeen_source_task = source.name
		target.jabeen_source_service_request = source.jabeen_service_request

	return get_mapped_doc(
		"Task",
		task_name,
		{
			"Task": {
				"doctype": "Material Request",
			}
		},
		target_doc,
		set_missing_values,
	)
