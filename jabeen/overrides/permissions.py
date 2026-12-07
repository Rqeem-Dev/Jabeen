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


PR_MANAGER_ROLES = {
	"System Manager",
	"Direct Manager",
	"Finance Specialist",
	"Accounts Manager",
	"Purchase Manager",
	"Section Head",
}


def get_material_request_permission_query_conditions(user: str | None = None) -> str:
	"""Restrict Buyer-role users to Purchase Material Requests assigned to them via standard _assign."""
	user = user or frappe.session.user
	if not user or user == "Administrator":
		return ""

	roles = set(frappe.get_roles(user))
	if roles & PR_MANAGER_ROLES:
		return ""

	if "Buyer" in roles:
		escaped_user = frappe.db.escape(user)
		escaped_like = frappe.db.escape(f'%"{user}"%')
		return (
			f"(`tabMaterial Request`.`material_request_type` != 'Purchase' "
			f"or COALESCE(`tabMaterial Request`.`_assign`, '') LIKE {escaped_like} "
			f"or `tabMaterial Request`.`owner` = {escaped_user})"
		)

	return ""


def has_material_request_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if not user or user == "Administrator":
		return True

	roles = set(frappe.get_roles(user))
	if roles & PR_MANAGER_ROLES:
		return True

	if "Buyer" in roles and doc.get("material_request_type") == "Purchase":
		assignees = frappe.parse_json(doc.get("_assign") or "[]") or []
		return user in assignees or doc.get("owner") == user

	return True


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
