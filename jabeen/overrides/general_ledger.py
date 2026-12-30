"""General Ledger report enhancement: display Party as 'Party ID : Party Name'."""

import frappe
from frappe.desk.query_report import run as original_query_report_run


@frappe.whitelist()
def run_query_report(
	report_name,
	filters=None,
	user=None,
	ignore_prepared_report=False,
	custom_filters=None,
	are_default_filters=True,
):
	res = original_query_report_run(
		report_name=report_name,
		filters=filters,
		user=user,
		ignore_prepared_report=ignore_prepared_report,
		custom_filters=custom_filters,
		are_default_filters=are_default_filters,
	)
	if report_name == "General Ledger" and isinstance(res, dict) and res.get("result"):
		_format_general_ledger_party_names(res["result"])
	return res


def _format_general_ledger_party_names(rows: list) -> None:
	by_type: dict[str, set[str]] = {}
	for row in rows:
		if not isinstance(row, dict):
			continue
		pt = row.get("party_type")
		p = row.get("party")
		if pt and p and " : " not in str(p):
			by_type.setdefault(pt, set()).add(p)

	if not by_type:
		return

	name_map: dict[tuple[str, str], str] = {}
	for pt, parties in by_type.items():
		if not frappe.db.exists("DocType", pt):
			continue
		title_field = frappe.get_meta(pt).title_field
		if not title_field or title_field == "name":
			continue
		for rec in frappe.get_all(pt, filters={"name": ["in", list(parties)]}, fields=["name", title_field]):
			label = rec.get(title_field)
			if label and label != rec.name:
				name_map[(pt, rec.name)] = label

	for row in rows:
		if not isinstance(row, dict):
			continue
		pt = row.get("party_type")
		p = row.get("party")
		if pt and p and (pt, p) in name_map:
			row["party"] = f"{p} : {name_map[(pt, p)]}"
