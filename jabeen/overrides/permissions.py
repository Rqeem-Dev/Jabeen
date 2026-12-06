"""Permission helpers for cross-company Service Request visibility alongside company_global_filter."""

import frappe


def get_service_request_permission_query_conditions(user: str | None = None) -> str:
	"""Allow users to view Service Request records belonging to either Company or Request To."""
	user = user or frappe.session.user
	if not user:
		return ""

	companies = _get_user_companies(user)
	if not companies:
		if user == "Administrator" or "System Manager" in frappe.get_roles(user):
			return ""
		return ""

	escaped = ", ".join(frappe.db.escape(c) for c in companies)
	return (
		f"(`tabService Request`.`requesting_company` in ({escaped}) "
		f"or `tabService Request`.`providing_company` in ({escaped}))"
	)


def has_service_request_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if not user or user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return True

	companies = set(_get_user_companies(user))
	if not companies:
		return True

	return doc.requesting_company in companies or doc.providing_company in companies


def has_task_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if not user or user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return True

	if not doc.get("jabeen_service_request"):
		return True

	companies = set(_get_user_companies(user))
	if not companies:
		return True

	return doc.company in companies or doc.jabeen_requesting_company in companies


def _get_user_companies(user: str) -> list[str]:
	try:
		from company_global_filter.hook_functions.global_company_filter import get_user_company

		selected = get_user_company()
		if selected:
			return [selected]
	except Exception:
		pass

	selected = frappe.session.get("selected_company") if hasattr(frappe, "session") and frappe.session else None
	if selected:
		return [selected]

	default_company = frappe.defaults.get_user_default("Company", user=user)
	if default_company:
		return [default_company]

	return []
