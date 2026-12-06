"""Whitelisted analytics API for the Service Dashboard using Frappe Query Builder."""

import frappe
from frappe.query_builder import DocType
from frappe.utils import add_months, flt, get_first_day, get_year_start, nowdate


@frappe.whitelist()
def get_service_dashboard_data(
	company: str | None = None,
	providing_company: str | None = None,
	service_type: str | None = None,
	period: str = "this_year",
) -> dict:
	"""Return KPIs, ECharts series, Approval Centre queue, Service catalog breakdown, and filters."""
	frappe.has_permission("Service Request", "read", throw=True)

	sr = DocType("Service Request")
	query = (
		frappe.qb.from_(sr)
		.select(
			sr.name,
			sr.requesting_company,
			sr.providing_company,
			sr.service_type,
			sr.transaction_date,
			sr.schedule_date,
			sr.sla_due_date,
			sr.status,
			sr.sla_status,
			sr.completed_on,
			sr.actual_resolution_days,
			sr.internal_fixed_total,
			sr.external_vendor_cost,
			sr.service_margin_amount,
			sr.total_service_amount,
		)
		.where(sr.docstatus == 1)
	)

	start_date = _get_period_start_date(period)
	if start_date:
		query = query.where(sr.transaction_date >= start_date)

	if company:
		query = query.where(sr.requesting_company == company)
	if providing_company:
		query = query.where(sr.providing_company == providing_company)

	all_period_rows = query.run(as_dict=True)

	from jabeen.overrides.permissions import get_service_request_permission_query_conditions

	perm_sql = get_service_request_permission_query_conditions()
	if perm_sql:
		permitted = set(
			frappe.get_list("Service Request", filters={"docstatus": 1}, pluck="name", limit_page_length=0)
		)
		all_period_rows = [r for r in all_period_rows if r.name in permitted]

	# Compute per-Service-Type counts before filtering by service_type tab
	service_types = frappe.get_all("Service Type", filters={"is_active": 1}, pluck="name", order_by="name asc")
	service_type_counts = {st: 0 for st in service_types}
	for r in all_period_rows:
		if r.service_type:
			service_type_counts[r.service_type] = service_type_counts.get(r.service_type, 0) + 1

	# Approval Centre items (Pending or Overdue across the period/company filter)
	approval_items = sorted(
		[r for r in all_period_rows if r.status in ("Pending", "Overdue")],
		key=lambda r: (0 if r.status == "Overdue" else 1, str(r.sla_due_date or "9999-12-31"), r.name),
	)

	# Apply service_type filter for KPIs & Charts
	rows = [r for r in all_period_rows if not service_type or r.service_type == service_type]

	total_requests = len(rows)
	pending_count = sum(1 for r in rows if r.status == "Pending")
	overdue_count = sum(1 for r in rows if r.status == "Overdue")
	completed_rows = [r for r in rows if r.status == "Completed" or r.completed_on]
	completed_count = len(completed_rows)

	total_amount = flt(sum(flt(r.total_service_amount) for r in rows), 2)
	fixed_total = flt(sum(flt(r.internal_fixed_total) for r in rows), 2)
	vendor_cost = flt(sum(flt(r.external_vendor_cost) for r in rows), 2)
	margin_amount = flt(sum(flt(r.service_margin_amount) for r in rows), 2)

	met_count = sum(1 for r in rows if r.sla_status == "Met")
	breached_count = sum(1 for r in rows if r.sla_status == "Breached")
	within_sla_count = sum(1 for r in rows if r.sla_status == "Within SLA")
	sla_overdue_count = sum(1 for r in rows if r.sla_status == "Overdue")
	evaluated = met_count + breached_count + sla_overdue_count
	sla_compliance_pct = flt((met_count * 100.0) / evaluated, 1) if evaluated else 100.0 if completed_count else 0.0

	avg_resolution_days = (
		flt(sum(flt(r.actual_resolution_days) for r in completed_rows) / completed_count, 1)
		if completed_count
		else 0.0
	)

	# Monthly Trend
	monthly_map: dict[str, dict] = {}
	for r in rows:
		month_key = str(r.transaction_date)[:7] if r.transaction_date else "Unknown"
		bucket = monthly_map.setdefault(month_key, {"month": month_key, "count": 0, "amount": 0.0})
		bucket["count"] += 1
		bucket["amount"] = flt(bucket["amount"] + flt(r.total_service_amount), 2)
	monthly_trend = [monthly_map[k] for k in sorted(monthly_map.keys())]

	# Company-to-Company Matrix
	flow_map: dict[tuple[str, str], dict] = {}
	for r in rows:
		key = (r.requesting_company or "", r.providing_company or "")
		entry = flow_map.setdefault(
			key,
			{
				"label": f"{_short_company(r.requesting_company)} → {_short_company(r.providing_company)}",
				"requesting_company": r.requesting_company,
				"providing_company": r.providing_company,
				"count": 0,
				"amount": 0.0,
			},
		)
		entry["count"] += 1
		entry["amount"] = flt(entry["amount"] + flt(r.total_service_amount), 2)
	company_flows = sorted(flow_map.values(), key=lambda x: x["amount"], reverse=True)

	# By Service Type
	type_map: dict[str, dict] = {}
	for r in rows:
		st = r.service_type or "Unspecified"
		entry = type_map.setdefault(st, {"service_type": st, "count": 0, "amount": 0.0})
		entry["count"] += 1
		entry["amount"] = flt(entry["amount"] + flt(r.total_service_amount), 2)
	by_service_type = sorted(type_map.values(), key=lambda x: x["amount"], reverse=True)

	# Service Items Breakdown (for the Service tab)
	service_items_breakdown = _get_service_items_breakdown([r.name for r in rows], rows)

	# Open Tasks for Service Requests (for Service Type tabs)
	open_tasks = _get_open_service_tasks([r.name for r in rows])

	# Recent Requests (Overdue first, then newest)
	overdue_list = [r for r in rows if r.status == "Overdue"]
	other_list = sorted(
		[r for r in rows if r.status != "Overdue"],
		key=lambda r: (str(r.transaction_date or ""), r.name),
		reverse=True,
	)
	recent_requests = (overdue_list + other_list)[:15]

	companies = frappe.get_all("Company", pluck="name", order_by="name asc")
	default_currency = frappe.db.get_default("currency") or "SAR"

	return {
		"currency": default_currency,
		"kpis": {
			"total_requests": total_requests,
			"pending_count": pending_count,
			"overdue_count": overdue_count,
			"completed_count": completed_count,
			"total_amount": total_amount,
			"fixed_total": fixed_total,
			"vendor_cost": vendor_cost,
			"margin_amount": margin_amount,
			"sla_compliance_pct": sla_compliance_pct,
			"avg_resolution_days": avg_resolution_days,
		},
		"charts": {
			"monthly_trend": monthly_trend,
			"sla_breakdown": [
				{"name": "Met", "value": met_count},
				{"name": "Within SLA", "value": within_sla_count},
				{"name": "Overdue", "value": sla_overdue_count},
				{"name": "Breached", "value": breached_count},
			],
			"company_flows": company_flows,
			"by_service_type": by_service_type,
		},
		"recent_requests": recent_requests,
		"approval_items": approval_items,
		"open_tasks": open_tasks,
		"service_items_breakdown": service_items_breakdown,
		"service_type_counts": service_type_counts,
		"filters": {
			"companies": companies,
			"service_types": service_types,
		},
	}


def _get_service_items_breakdown(sr_names: list[str], sr_rows: list[dict]) -> list[dict]:
	if not sr_names:
		return []

	sr_type_map = {r.name: r.service_type for r in sr_rows}
	sri = DocType("Service Request Item")
	item_rows = (
		frappe.qb.from_(sri)
		.select(
			sri.parent,
			sri.item_code,
			sri.item_name,
			sri.qty,
			sri.internal_amount,
			sri.vendor_cost,
			sri.margin_amount,
			sri.total_amount,
			sri.sla_status,
		)
		.where(sri.parent.isin(sr_names))
		.run(as_dict=True)
	)

	agg: dict[tuple[str, str], dict] = {}
	for row in item_rows:
		st = sr_type_map.get(row.parent) or "Unspecified"
		key = (st, row.item_code)
		entry = agg.setdefault(
			key,
			{
				"service_type": st,
				"item_code": row.item_code,
				"item_name": row.item_name or row.item_code,
				"request_count": 0,
				"total_qty": 0.0,
				"fixed_amount": 0.0,
				"vendor_cost": 0.0,
				"margin_amount": 0.0,
				"total_amount": 0.0,
				"met_count": 0,
				"breached_count": 0,
			},
		)
		entry["request_count"] += 1
		entry["total_qty"] = flt(entry["total_qty"] + flt(row.qty), 2)
		entry["fixed_amount"] = flt(entry["fixed_amount"] + flt(row.internal_amount), 2)
		entry["vendor_cost"] = flt(entry["vendor_cost"] + flt(row.vendor_cost), 2)
		entry["margin_amount"] = flt(entry["margin_amount"] + flt(row.margin_amount), 2)
		entry["total_amount"] = flt(entry["total_amount"] + flt(row.total_amount), 2)
		if row.sla_status == "Met":
			entry["met_count"] += 1
		elif row.sla_status in ("Breached", "Overdue"):
			entry["breached_count"] += 1

	return sorted(agg.values(), key=lambda x: x["total_amount"], reverse=True)


def _get_open_service_tasks(sr_names: list[str]) -> list[dict]:
	if not sr_names:
		return []

	task = DocType("Task")
	return (
		frappe.qb.from_(task)
		.select(
			task.name,
			task.subject,
			task.company,
			task.status,
			task.exp_end_date,
			task.jabeen_service_request,
			task.jabeen_service_type,
			task.jabeen_service_item,
			task.jabeen_is_vendor_dependent,
		)
		.where(task.jabeen_service_request.isin(sr_names))
		.where(task.status.notin(["Completed", "Cancelled"]))
		.orderby(task.exp_end_date)
		.run(as_dict=True)
	)


def _get_period_start_date(period: str):
	today = nowdate()
	if period == "this_month":
		return get_first_day(today)
	if period == "last_3_months":
		return get_first_day(add_months(today, -2))
	if period == "this_year":
		return get_year_start(today)
	return None


def _short_company(name: str | None) -> str:
	if not name:
		return "—"
	return name.split(" ")[0]
