"""Script Report: Internal Service Summary (sourced from Service Request)."""

import frappe
from frappe import _


def execute(filters=None):
	filters = filters or {}
	columns = get_columns()
	data = get_data(filters)
	return columns, data


def get_columns():
	return [
		{
			"label": _("Service Request"),
			"fieldname": "service_request",
			"fieldtype": "Link",
			"options": "Service Request",
			"width": 140,
		},
		{
			"label": _("Request Date"),
			"fieldname": "transaction_date",
			"fieldtype": "Date",
			"width": 100,
		},
		{
			"label": _("SLA Due Date"),
			"fieldname": "sla_due_date",
			"fieldtype": "Date",
			"width": 100,
		},
		{
			"label": _("Completed On"),
			"fieldname": "completed_on",
			"fieldtype": "Date",
			"width": 100,
		},
		{
			"label": _("SLA Status"),
			"fieldname": "sla_status",
			"fieldtype": "Data",
			"width": 105,
		},
		{
			"label": _("Actual Days"),
			"fieldname": "actual_resolution_days",
			"fieldtype": "Float",
			"width": 95,
		},
		{
			"label": _("Request To"),
			"fieldname": "providing_company",
			"fieldtype": "Link",
			"options": "Company",
			"width": 170,
		},
		{
			"label": _("Company"),
			"fieldname": "requesting_company",
			"fieldtype": "Link",
			"options": "Company",
			"width": 170,
		},
		{
			"label": _("Service Type"),
			"fieldname": "service_type",
			"fieldtype": "Link",
			"options": "Service Type",
			"width": 120,
		},
		{
			"label": _("Service Item"),
			"fieldname": "item_code",
			"fieldtype": "Link",
			"options": "Item",
			"width": 130,
		},
		{
			"label": _("Item Name"),
			"fieldname": "item_name",
			"fieldtype": "Data",
			"width": 150,
		},
		{
			"label": _("Department"),
			"fieldname": "department",
			"fieldtype": "Link",
			"options": "Department",
			"width": 125,
		},
		{
			"label": _("Qty"),
			"fieldname": "qty",
			"fieldtype": "Float",
			"width": 65,
		},
		{
			"label": _("UOM"),
			"fieldname": "uom",
			"fieldtype": "Link",
			"options": "UOM",
			"width": 65,
		},
		{
			"label": _("Fixed Amount"),
			"fieldname": "internal_amount",
			"fieldtype": "Currency",
			"width": 125,
		},
		{
			"label": _("Vendor Cost"),
			"fieldname": "vendor_cost",
			"fieldtype": "Currency",
			"width": 115,
		},
		{
			"label": _("Margin %"),
			"fieldname": "margin_percentage",
			"fieldtype": "Percent",
			"width": 85,
		},
		{
			"label": _("Margin Amount"),
			"fieldname": "margin_amount",
			"fieldtype": "Currency",
			"width": 115,
		},
		{
			"label": _("Amount"),
			"fieldname": "total_amount",
			"fieldtype": "Currency",
			"width": 130,
		},
		{
			"label": _("Task"),
			"fieldname": "task",
			"fieldtype": "Link",
			"options": "Task",
			"width": 120,
		},
	]


def get_data(filters):
	conditions = ["sr.docstatus = 1"]
	values = {}

	if filters.get("from_date"):
		conditions.append("sr.transaction_date >= %(from_date)s")
		values["from_date"] = filters["from_date"]

	if filters.get("to_date"):
		conditions.append("sr.transaction_date <= %(to_date)s")
		values["to_date"] = filters["to_date"]

	if filters.get("providing_company"):
		conditions.append("sr.providing_company = %(providing_company)s")
		values["providing_company"] = filters["providing_company"]

	if filters.get("requesting_company"):
		conditions.append("sr.requesting_company = %(requesting_company)s")
		values["requesting_company"] = filters["requesting_company"]

	if filters.get("service_type"):
		conditions.append("sr.service_type = %(service_type)s")
		values["service_type"] = filters["service_type"]

	if filters.get("sla_status"):
		conditions.append("sr.sla_status = %(sla_status)s")
		values["sla_status"] = filters["sla_status"]

	where_clause = " AND ".join(conditions)

	return frappe.db.sql(
		f"""
		SELECT
			sr.name AS service_request,
			sr.transaction_date,
			sr.sla_due_date,
			sr.completed_on,
			sr.sla_status,
			sr.actual_resolution_days,
			sr.providing_company,
			sr.requesting_company,
			sr.service_type,
			item.item_code,
			item.item_name,
			item.department,
			item.qty,
			item.uom,
			item.internal_amount,
			item.vendor_cost,
			item.margin_percentage,
			item.margin_amount,
			item.total_amount,
			item.task
		FROM `tabService Request` sr
		INNER JOIN `tabService Request Item` item ON item.parent = sr.name
		WHERE {where_clause}
		ORDER BY sr.transaction_date DESC, sr.name DESC, item.idx ASC
		""",
		values,
		as_dict=True,
	)
