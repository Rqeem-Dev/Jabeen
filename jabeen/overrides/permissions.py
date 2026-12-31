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


def _assigned_todo_exists_sql(table_alias: str, reference_type: str, user: str) -> str:
	escaped_user = frappe.db.escape(user)
	escaped_ref_type = frappe.db.escape(reference_type)
	return (
		f"EXISTS (SELECT 1 FROM `tabToDo` td "
		f"WHERE td.reference_type = {escaped_ref_type} "
		f"AND td.reference_name = {table_alias}.`name` "
		f"AND td.allocated_to = {escaped_user} "
		f"AND td.status != 'Cancelled')"
	)


def get_material_request_permission_query_conditions(user: str | None = None) -> str:
	"""Restrict Buyer-role users to Purchase Material Requests assigned to them via standard ToDo/_assign."""
	user = user or frappe.session.user
	if not user or user == "Administrator":
		return ""

	roles = set(frappe.get_roles(user))
	if roles & PR_MANAGER_ROLES:
		return ""

	if "Buyer" in roles:
		escaped_user = frappe.db.escape(user)
		assigned_sql = _assigned_todo_exists_sql("`tabMaterial Request`", "Material Request", user)
		return (
			f"(`tabMaterial Request`.`material_request_type` != 'Purchase' "
			f"or {assigned_sql} "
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

	selected = (
		frappe.session.get("selected_company") if hasattr(frappe, "session") and frappe.session else None
	)
	if selected:
		return [selected]

	default_company = frappe.defaults.get_user_default("Company", user=user)
	if default_company:
		return [default_company]

	return []


EVAL_FULL_ACCESS_ROLES = {"System Manager", "Purchase Manager"}


def _get_user_groups(user: str) -> list[str]:
	return frappe.get_all(
		"User Group Member",
		filters={"user": user, "parenttype": "User Group"},
		pluck="parent",
	)


def _user_in_assigned_or_group_sql(
	table_alias: str,
	parenttype: str,
	group_field: str,
	child_parentfield: str,
	user: str,
) -> str:
	escaped_user = frappe.db.escape(user)
	escaped_parenttype = frappe.db.escape(parenttype)
	escaped_parentfield = frappe.db.escape(child_parentfield)
	assigned_exists = (
		f"EXISTS (SELECT 1 FROM `tabEvaluation Assigned User` eau "
		f"WHERE eau.parent = {table_alias}.`name` AND eau.parenttype = {escaped_parenttype} "
		f"AND eau.parentfield = {escaped_parentfield} AND eau.user = {escaped_user})"
	)
	user_groups = _get_user_groups(user)
	if not user_groups:
		return assigned_exists

	escaped_groups = ", ".join(frappe.db.escape(g) for g in user_groups)
	return f"({assigned_exists} OR {table_alias}.`{group_field}` IN ({escaped_groups}))"


def get_rfq_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if not user or user == "Administrator":
		return ""
	if set(frappe.get_roles(user)) & EVAL_FULL_ACCESS_ROLES:
		return ""
	escaped_user = frappe.db.escape(user)
	assigned_sql = _assigned_todo_exists_sql("`tabRequest for Quotation`", "Request for Quotation", user)
	return f"(`tabRequest for Quotation`.`owner` = {escaped_user} or {assigned_sql})"


def has_rfq_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if not user or user == "Administrator" or (set(frappe.get_roles(user)) & EVAL_FULL_ACCESS_ROLES):
		return True
	assignees = frappe.parse_json(doc.get("_assign") or "[]") or []
	return doc.get("owner") == user or user in assignees


def get_technical_evaluation_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if not user or user == "Administrator":
		return ""
	if set(frappe.get_roles(user)) & EVAL_FULL_ACCESS_ROLES:
		return ""

	escaped_user = frappe.db.escape(user)
	buyer_cond = f"(`tabTechnical Evaluation`.`owner` = {escaped_user} OR `tabTechnical Evaluation`.`buyer` = {escaped_user})"
	assigned_cond = _user_in_assigned_or_group_sql(
		"`tabTechnical Evaluation`", "Technical Evaluation", "evaluator_group", "assigned_evaluators", user
	)
	post_assign_cond = (
		"(`tabTechnical Evaluation`.`workflow_state` IN ('Awaiting Evaluation', 'Approved', 'Rejected') "
		f"AND {assigned_cond})"
	)
	return f"({buyer_cond} OR {post_assign_cond})"


def has_technical_evaluation_permission(doc, ptype="read", user=None) -> bool:
	from jabeen.services.procurement_manager import get_assigned_users_for_evaluation

	user = user or frappe.session.user
	if not user or user == "Administrator" or (set(frappe.get_roles(user)) & EVAL_FULL_ACCESS_ROLES):
		return True
	if doc.get("owner") == user or doc.get("buyer") == user:
		return True
	if doc.get("workflow_state") not in ("Awaiting Evaluation", "Approved", "Rejected"):
		return False
	assigned = get_assigned_users_for_evaluation(doc.get("evaluator_group"), doc.get("assigned_evaluators"))
	return user in assigned


def get_supplier_quotation_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if not user or user == "Administrator":
		return ""
	if set(frappe.get_roles(user)) & EVAL_FULL_ACCESS_ROLES:
		return ""

	escaped_user = frappe.db.escape(user)
	buyer_cond = f"`tabSupplier Quotation`.`owner` = {escaped_user}"
	assigned_cond = _user_in_assigned_or_group_sql(
		"`tabSupplier Quotation`",
		"Supplier Quotation",
		"custom_commercial_group",
		"custom_commercial_evaluators",
		user,
	)
	post_assign_cond = (
		"(`tabSupplier Quotation`.`workflow_state` IN ('Awaiting Commercial Committee', 'Approved', 'Rejected') "
		f"AND {assigned_cond})"
	)
	return f"({buyer_cond} OR {post_assign_cond})"


def has_supplier_quotation_permission(doc, ptype="read", user=None) -> bool:
	from jabeen.services.procurement_manager import get_assigned_users_for_evaluation

	user = user or frappe.session.user
	if not user or user == "Administrator" or (set(frappe.get_roles(user)) & EVAL_FULL_ACCESS_ROLES):
		return True
	if doc.get("owner") == user:
		return True
	if doc.get("workflow_state") not in ("Awaiting Commercial Committee", "Approved", "Rejected"):
		return False
	assigned = get_assigned_users_for_evaluation(
		doc.get("custom_commercial_group"), doc.get("custom_commercial_evaluators")
	)
	return user in assigned


def get_purchase_order_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if not user or user == "Administrator":
		return ""
	roles = set(frappe.get_roles(user))
	if roles & (EVAL_FULL_ACCESS_ROLES | {"Buyer", "Direct Manager", "Section Head", "CEO", "Purchase User"}):
		return ""
	return f"`tabPurchase Order`.`custom_end_user` = {frappe.db.escape(user)}"


def has_purchase_order_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if not user or user == "Administrator":
		return True
	roles = set(frappe.get_roles(user))
	if roles & (EVAL_FULL_ACCESS_ROLES | {"Buyer", "Direct Manager", "Section Head", "CEO", "Purchase User"}):
		return True
	return doc.get("custom_end_user") == user and ptype in ("read", "write")


def get_todo_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if not user or user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return ""
	return f"`tabToDo`.`allocated_to` = {frappe.db.escape(user)}"


def has_todo_permission(doc, ptype="read", user=None) -> bool:
	user = user or frappe.session.user
	if not user or user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return True
	if doc.is_new():
		return True
	return doc.get("allocated_to") == user
