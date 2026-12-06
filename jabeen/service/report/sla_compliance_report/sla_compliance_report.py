"""Script Report: SLA Compliance Report."""

import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = filters or {}
	columns = get_columns()
	data = get_data(filters)
	return columns, data


def get_columns():
	return [
		{
			"label": _("Company"),
			"fieldname": "requesting_company",
			"fieldtype": "Link",
			"options": "Company",
			"width": 180,
		},
		{
			"label": _("Request To"),
			"fieldname": "providing_company",
			"fieldtype": "Link",
			"options": "Company",
			"width": 180,
		},
		{
			"label": _("Service Type"),
			"fieldname": "service_type",
			"fieldtype": "Link",
			"options": "Service Type",
			"width": 130,
		},
		{
			"label": _("Total Requests"),
			"fieldname": "total_requests",
			"fieldtype": "Int",
			"width": 115,
		},
		{
			"label": _("Completed"),
			"fieldname": "completed_count",
			"fieldtype": "Int",
			"width": 95,
		},
		{
			"label": _("Within SLA"),
			"fieldname": "within_sla_count",
			"fieldtype": "Int",
			"width": 95,
		},
		{
			"label": _("Overdue"),
			"fieldname": "overdue_count",
			"fieldtype": "Int",
			"width": 90,
		},
		{
			"label": _("Met SLA"),
			"fieldname": "met_count",
			"fieldtype": "Int",
			"width": 90,
		},
		{
			"label": _("Breached"),
			"fieldname": "breached_count",
			"fieldtype": "Int",
			"width": 90,
		},
		{
			"label": _("SLA Compliance (%)"),
			"fieldname": "compliance_pct",
			"fieldtype": "Percent",
			"width": 135,
		},
		{
			"label": _("Avg Resolution Days"),
			"fieldname": "avg_resolution_days",
			"fieldtype": "Float",
			"width": 140,
		},
	]


def get_data(filters):
	conditions = ["docstatus = 1"]
	values = {}

	if filters.get("from_date"):
		conditions.append("transaction_date >= %(from_date)s")
		values["from_date"] = filters["from_date"]
	if filters.get("to_date"):
		conditions.append("transaction_date <= %(to_date)s")
		values["to_date"] = filters["to_date"]
	if filters.get("requesting_company"):
		conditions.append("requesting_company = %(requesting_company)s")
		values["requesting_company"] = filters["requesting_company"]
	if filters.get("providing_company"):
		conditions.append("providing_company = %(providing_company)s")
		values["providing_company"] = filters["providing_company"]
	if filters.get("service_type"):
		conditions.append("service_type = %(service_type)s")
		values["service_type"] = filters["service_type"]

	where_clause = " AND ".join(conditions)
	rows = frappe.db.sql(
		f"""
		SELECT
			requesting_company,
			providing_company,
			service_type,
			COUNT(*) AS total_requests,
			SUM(CASE WHEN completed_on IS NOT NULL THEN 1 ELSE 0 END) AS completed_count,
			SUM(CASE WHEN sla_status = 'Within SLA' THEN 1 ELSE 0 END) AS within_sla_count,
			SUM(CASE WHEN sla_status = 'Overdue' THEN 1 ELSE 0 END) AS overdue_count,
			SUM(CASE WHEN sla_status = 'Met' THEN 1 ELSE 0 END) AS met_count,
			SUM(CASE WHEN sla_status = 'Breached' THEN 1 ELSE 0 END) AS breached_count,
			AVG(CASE WHEN completed_on IS NOT NULL THEN actual_resolution_days ELSE NULL END) AS avg_resolution_days
		FROM `tabService Request`
		WHERE {where_clause}
		GROUP BY requesting_company, providing_company, service_type
		ORDER BY requesting_company ASC, providing_company ASC, service_type ASC
		""",
		values,
		as_dict=True,
	)

	for row in rows:
		evaluated = (row.met_count or 0) + (row.breached_count or 0) + (row.overdue_count or 0)
		row["compliance_pct"] = flt((row.met_count or 0) * 100.0 / evaluated, 2) if evaluated else 0.0
		row["avg_resolution_days"] = flt(row.avg_resolution_days, 2)

	return rows
