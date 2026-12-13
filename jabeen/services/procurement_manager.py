"""Server-side helpers for Procurement Purchase Request (Material Request) buyer assignment & restrictions."""

import frappe
from frappe import _

BUYER_OVERRIDE_ROLES = {"System Manager", "Purchase Manager", "Section Head"}


def set_material_request_defaults(doc, method=None):
	"""Auto-populate Requestee Department and validate Request Type / Item alignment."""
	if not doc.get("department") and frappe.session.user:
		emp_dept = frappe.db.get_value(
			"Employee",
			{"user_id": frappe.session.user},
			"department",
		) or frappe.defaults.get_user_default("Department")
		if emp_dept:
			doc.department = emp_dept

	if doc.get("material_request_type") == "Purchase":
		req_type = doc.get("jabeen_request_type")
		if not req_type:
			frappe.throw(_("Request Type (Service or Material) is mandatory for Purchase Requests."))

		item_codes = [row.item_code for row in (doc.get("items") or []) if row.get("item_code")]
		if item_codes:
			items_meta = {
				d.name: d
				for d in frappe.get_all(
					"Item",
					filters={"name": ["in", list(set(item_codes))]},
					fields=["name", "is_stock_item", "is_fixed_asset"],
				)
			}
			for row in doc.get("items") or []:
				meta = items_meta.get(row.get("item_code"))
				if not meta:
					continue
				if req_type == "Service" and (meta.is_stock_item or meta.is_fixed_asset):
					frappe.throw(
						_("Row #{0}: Item {1} is a Stock/Fixed Asset item and cannot be used for Service requests.").format(
							row.idx, row.item_code
						)
					)
				if req_type == "Material" and not (meta.is_stock_item or meta.is_fixed_asset):
					frappe.throw(
						_("Row #{0}: Item {1} is a Service item and cannot be used for Material requests.").format(
							row.idx, row.item_code
						)
					)


def validate_buyer_on_procurement_doc(doc, method=None):
	"""Ensure only the assigned Buyer (via standard _assign) or manager can process a PR."""
	user = frappe.session.user
	if not user or user == "Administrator" or (set(frappe.get_roles(user)) & BUYER_OVERRIDE_ROLES):
		return

	mr_names = {
		row.get("material_request")
		for row in (doc.get("items") or [])
		if row.get("material_request")
	}
	if not mr_names:
		return

	assigned_mrs = frappe.get_all(
		"Material Request",
		filters={"name": ["in", list(mr_names)], "material_request_type": "Purchase"},
		fields=["name", "_assign"],
	)
	for mr in assigned_mrs:
		assignees = frappe.parse_json(mr._assign or "[]") or []
		if assignees and user not in assignees:
			frappe.throw(
				_(
					"Material Request {0} is assigned to {1}. Only the assigned Buyer can create or edit {2}."
				).format(mr.name, ", ".join(assignees), doc.doctype),
				frappe.PermissionError,
			)


@frappe.whitelist()
def assign_buyer_to_material_request(name: str, buyer: str):
	"""Assign a Buyer-role user to a Material Request using Frappe's standard assign_to."""
	from frappe.desk.form import assign_to

	user = frappe.session.user
	if not user or (user != "Administrator" and not (set(frappe.get_roles(user)) & BUYER_OVERRIDE_ROLES)):
		frappe.throw(_("Only Section Head, Purchase Manager, or System Manager can assign a Buyer."), frappe.PermissionError)

	if not buyer or not frappe.db.exists("User", {"name": buyer, "enabled": 1}):
		frappe.throw(_("Please select a valid enabled Buyer."))

	if "Buyer" not in frappe.get_roles(buyer):
		frappe.throw(_("Selected user {0} must have the Buyer role.").format(buyer))

	assign_to.add(
		{
			"assign_to": [buyer],
			"doctype": "Material Request",
			"name": name,
			"description": _("Assigned to Buyer {0} for procurement").format(buyer),
		}
	)
	return {"assigned_to": buyer}


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_buyer_users(doctype, txt, searchfield, start, page_len, filters):
	"""Return active Users who hold the Buyer role for link-field filtering."""
	return frappe.db.sql(
		"""
		SELECT DISTINCT u.name, u.full_name
		FROM `tabUser` u
		INNER JOIN `tabHas Role` hr ON hr.parent = u.name AND hr.parenttype = 'User'
		WHERE u.enabled = 1
			AND u.name NOT IN ('Administrator', 'Guest')
			AND hr.role = 'Buyer'
			AND (u.name LIKE %(txt)s OR u.full_name LIKE %(txt)s)
		ORDER BY u.full_name ASC
		LIMIT %(start)s, %(page_len)s
		""",
		{
			"txt": f"%{txt}%",
			"start": int(start),
			"page_len": int(page_len),
		},
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_material_request_items(doctype, txt, searchfield, start, page_len, filters):
	"""Filter Item options by Request Type: Service (non-stock, non-asset) vs Material (stock or fixed asset)."""
	filters = frappe.parse_json(filters) or {}
	request_type = filters.get("request_type")

	type_condition = ""
	if request_type == "Service":
		type_condition = "AND i.is_stock_item = 0 AND i.is_fixed_asset = 0"
	elif request_type == "Material":
		type_condition = "AND (i.is_stock_item = 1 OR i.is_fixed_asset = 1)"

	return frappe.db.sql(
		f"""
		SELECT i.name, i.item_name, i.item_group
		FROM `tabItem` i
		WHERE i.disabled = 0
			AND i.has_variants = 0
			AND i.is_purchase_item = 1
			{type_condition}
			AND (i.name LIKE %(txt)s OR i.item_name LIKE %(txt)s)
		ORDER BY i.name ASC
		LIMIT %(start)s, %(page_len)s
		""",
		{
			"txt": f"%{txt}%",
			"start": int(start),
			"page_len": int(page_len),
		},
	)


def handle_item_workflow_assignment(doc, method=None):
	"""Auto-assign Item to Accounts User(s) on Awaiting Accounts Approval and close ToDos on decision."""
	from frappe.desk.form import assign_to

	state = doc.get("workflow_state")
	if state == "Awaiting Accounts":
		accounts_users = frappe.db.sql(
			"""
			SELECT DISTINCT u.name
			FROM `tabUser` u
			INNER JOIN `tabHas Role` hr ON hr.parent = u.name AND hr.parenttype = 'User'
			WHERE u.enabled = 1
			  AND u.name NOT IN ('Administrator', 'Guest')
			  AND hr.role = 'Accounts Officer'
			""",
			pluck=True,
		)
		if not accounts_users:
			return
		existing = set(
			frappe.get_all(
				"ToDo",
				filters={"reference_type": "Item", "reference_name": doc.name, "status": "Open"},
				pluck="allocated_to",
			)
		)
		to_assign = [u for u in accounts_users if u not in existing]
		if to_assign:
			assign_to.add(
				{
					"assign_to": to_assign,
					"doctype": "Item",
					"name": doc.name,
					"description": _("Item {0} ({1}) is awaiting Accounts approval.").format(
						doc.name, doc.item_name or doc.name
					),
				}
			)
	elif state in ("Approved", "Rejected"):
		open_todos = frappe.get_all(
			"ToDo",
			filters={"reference_type": "Item", "reference_name": doc.name, "status": "Open"},
			pluck="name",
		)
		for todo_name in open_todos:
			frappe.db.set_value("ToDo", todo_name, "status", "Closed")


def enforce_item_disabled_until_approved(doc, method=None):
	"""Force Item.disabled = 1 until Item Approval workflow reaches Approved."""
	if not frappe.db.exists("Workflow", {"document_type": "Item", "is_active": 1}):
		return
	if doc.get("workflow_state") != "Approved":
		doc.disabled = 1
