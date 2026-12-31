"""Server-side helpers for Procurement Purchase Request (Material Request) buyer assignment & restrictions."""

import frappe
from frappe import _
from frappe.utils import flt

BUYER_OVERRIDE_ROLES = {"System Manager", "Purchase Manager", "Section Head"}


def set_material_request_defaults(doc, method=None):
	"""Auto-populate Requestee Department and validate Request Type / Item alignment."""
	if not doc.get("department"):
		requester = (
			doc.get("owner")
			if doc.get("owner") and doc.get("owner") != "Administrator"
			else frappe.session.user
		)
		emp_dept = (
			frappe.db.get_value("Employee", {"user_id": requester}, "department") if requester else None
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
						_(
							"Row #{0}: Item {1} is a Stock/Fixed Asset item and cannot be used for Service requests."
						).format(row.idx, row.item_code)
					)
				if req_type == "Material" and not (meta.is_stock_item or meta.is_fixed_asset):
					frappe.throw(
						_(
							"Row #{0}: Item {1} is a Service item and cannot be used for Material requests."
						).format(row.idx, row.item_code)
					)


def validate_buyer_on_procurement_doc(doc, method=None):
	"""Ensure only the assigned Buyer (via standard _assign) or manager can process a PR."""
	user = frappe.session.user
	if not user or user == "Administrator" or (set(frappe.get_roles(user)) & BUYER_OVERRIDE_ROLES):
		return

	mr_names = {
		row.get("material_request") for row in (doc.get("items") or []) if row.get("material_request")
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
		frappe.throw(
			_("Only Section Head, Purchase Manager, or System Manager can assign a Buyer."),
			frappe.PermissionError,
		)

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


PROCUREMENT_FULL_ACCESS_ROLES = {"System Manager", "Purchase Manager"}


def get_group_member_users(group_name: str | None) -> set[str]:
	"""Return all User IDs belonging to a Frappe User Group."""
	if not group_name:
		return set()
	return set(
		frappe.get_all(
			"User Group Member",
			filters={"parent": group_name, "parenttype": "User Group"},
			pluck="user",
		)
	)


def get_assigned_users_for_evaluation(group_name: str | None, user_rows: list | None) -> set[str]:
	"""Return combined set of individually assigned users and User Group members."""
	users = {row.get("user") for row in (user_rows or []) if row.get("user")}
	users |= get_group_member_users(group_name)
	return users


def _parse_user_list(raw_users) -> list[str]:
	if not raw_users:
		return []
	if isinstance(raw_users, str):
		stripped = raw_users.strip()
		parsed = None
		if stripped.startswith("["):
			try:
				parsed = frappe.parse_json(stripped)
			except Exception:
				parsed = None
		raw_users = (
			parsed if isinstance(parsed, list) else [u.strip() for u in raw_users.split(",") if u.strip()]
		)
	return [u for u in dict.fromkeys(raw_users) if u]


@frappe.whitelist()
def assign_technical_evaluators(
	supplier_quotation: str,
	evaluator_group: str | None = None,
	assigned_evaluators: str | list | None = None,
) -> dict:
	"""Assign Technical Evaluator Group / Evaluators to the linked Technical Evaluation from Supplier Quotation."""
	sq = frappe.get_doc("Supplier Quotation", supplier_quotation)
	if not sq.has_permission("write"):
		frappe.throw(
			_("Not permitted to update Supplier Quotation {0}.").format(sq.name), frappe.PermissionError
		)

	users = _parse_user_list(assigned_evaluators)
	if not evaluator_group and not users:
		frappe.throw(_("Please assign a Technical Evaluator Group or at least one Technical Evaluator."))

	te_name = sq.get("custom_technical_evaluation") or frappe.db.get_value(
		"Technical Evaluation",
		{"supplier_quotation": sq.name, "docstatus": ["<", 2]},
		"name",
	)
	if not te_name:
		frappe.throw(_("No active Technical Evaluation found for Supplier Quotation {0}.").format(sq.name))

	te = frappe.get_doc("Technical Evaluation", te_name)
	te.evaluator_group = evaluator_group or None
	te.set("assigned_evaluators", [{"user": u} for u in users])
	te.assigned_on = frappe.utils.now_datetime()
	if (te.get("workflow_state") or "") in ("", "Draft"):
		te.workflow_state = "Awaiting Evaluation"
	te.flags.from_assign_technical_evaluators = True
	te.save(ignore_permissions=True)

	frappe.db.set_value(
		"Supplier Quotation",
		sq.name,
		"custom_technical_evaluation",
		te.name,
		update_modified=False,
	)

	sq.reload()
	return {"technical_evaluation": te.name, "modified": str(sq.modified)}


@frappe.whitelist()
def submit_for_technical_evaluation(
	supplier_quotation: str,
	technical_proposal: str,
	evaluator_group: str | None = None,
	assigned_evaluators: str | list | None = None,
	technical_notes: str | None = None,
) -> dict:
	"""Attach Technical Proposal on Supplier Quotation and create/update Technical Evaluation."""
	sq = frappe.get_doc("Supplier Quotation", supplier_quotation)
	if not sq.has_permission("write"):
		frappe.throw(
			_("Not permitted to update Supplier Quotation {0}.").format(sq.name), frappe.PermissionError
		)

	if not technical_proposal:
		frappe.throw(_("Please attach the Technical Proposal before sending for Technical Evaluation."))

	users = _parse_user_list(assigned_evaluators)
	if not evaluator_group and not users:
		frappe.throw(_("Please assign a Technical Evaluator Group or at least one Technical Evaluator."))

	rfq = next(
		(row.get("request_for_quotation") for row in (sq.items or []) if row.get("request_for_quotation")),
		None,
	)

	if sq.get("custom_technical_evaluation") and frappe.db.exists(
		"Technical Evaluation", sq.custom_technical_evaluation
	):
		te = frappe.get_doc("Technical Evaluation", sq.custom_technical_evaluation)
	else:
		te = frappe.new_doc("Technical Evaluation")
		te.supplier_quotation = sq.name
		te.buyer = sq.owner

	te.request_for_quotation = rfq
	te.company = sq.company
	te.technical_proposal = technical_proposal
	te.technical_notes = technical_notes or ""
	te.evaluator_group = evaluator_group or None
	te.set("assigned_evaluators", [{"user": u} for u in users])
	te.assigned_on = frappe.utils.now_datetime()
	te.workflow_state = "Awaiting Evaluation"
	te.save(ignore_permissions=True)

	frappe.db.set_value("Supplier Quotation", sq.name, "custom_technical_evaluation", te.name)
	sq.reload()

	return {"technical_evaluation": te.name, "modified": str(sq.modified)}


@frappe.whitelist()
def set_commercial_assignment(
	supplier_quotation: str,
	commercial_group: str | None = None,
	commercial_evaluators: str | list | None = None,
) -> dict:
	"""Assign Commercial Committee / Evaluators on Supplier Quotation before commercial review."""
	sq = frappe.get_doc("Supplier Quotation", supplier_quotation)
	if not sq.has_permission("write"):
		frappe.throw(
			_("Not permitted to update Supplier Quotation {0}.").format(sq.name), frappe.PermissionError
		)

	users = _parse_user_list(commercial_evaluators)
	if not commercial_group and not users:
		frappe.throw(_("Please select a Commercial Committee / Group or at least one Commercial Evaluator."))

	sq.custom_commercial_group = commercial_group or None
	sq.set("custom_commercial_evaluators", [{"user": u} for u in users])
	sq.save(ignore_permissions=True)

	return {"supplier_quotation": sq.name, "modified": str(sq.modified)}


def validate_technical_evaluation(doc, method=None):
	"""Enforce assignee presence, justification, and evaluator authorization."""
	if (doc.get("evaluator_group") or doc.get("assigned_evaluators")) and not doc.get("assigned_on"):
		doc.assigned_on = frappe.utils.now_datetime()

	state = doc.get("workflow_state") or ""
	if state == "Awaiting Evaluation":
		if not get_assigned_users_for_evaluation(doc.get("evaluator_group"), doc.get("assigned_evaluators")):
			frappe.throw(_("Please assign a Technical Evaluator Group or at least one Technical Evaluator."))

	if state in ("Approved", "Rejected") or doc.docstatus == 1:
		if not (doc.get("justification") or "").strip():
			frappe.throw(
				_("Justification is mandatory for Technical Evaluation {0}.").format(state or "submission")
			)

		user = frappe.session.user
		if (
			user
			and user != "Administrator"
			and not (set(frappe.get_roles(user)) & PROCUREMENT_FULL_ACCESS_ROLES)
		):
			assigned = get_assigned_users_for_evaluation(
				doc.get("evaluator_group"), doc.get("assigned_evaluators")
			)
			if user not in assigned:
				frappe.throw(
					_(
						"Only assigned Technical Evaluators or Purchase Manager can approve or reject Technical Evaluation."
					),
					frappe.PermissionError,
				)


def link_technical_evaluation_to_supplier_quotation(doc, method=None):
	"""Ensure Supplier Quotation points to the latest active/amended Technical Evaluation."""
	if doc.docstatus == 2 or not doc.get("supplier_quotation"):
		return
	if not frappe.db.exists("Supplier Quotation", doc.supplier_quotation):
		return
	sq_vals = frappe.db.get_value(
		"Supplier Quotation",
		doc.supplier_quotation,
		["custom_technical_evaluation", "workflow_state", "docstatus"],
		as_dict=True,
	)
	if not sq_vals:
		return
	if sq_vals.custom_technical_evaluation != doc.name:
		frappe.db.set_value(
			"Supplier Quotation",
			doc.supplier_quotation,
			"custom_technical_evaluation",
			doc.name,
			update_modified=False,
		)
	if getattr(doc.flags, "from_assign_technical_evaluators", False):
		return
	has_evaluators = bool(doc.get("evaluator_group") or doc.get("assigned_evaluators"))
	if has_evaluators:
		target_sq_state = "Awaiting Technical Evaluation"
	elif frappe.db.exists("Workflow State", "Awaiting Technical Evaluator"):
		target_sq_state = "Awaiting Technical Evaluator"
	else:
		target_sq_state = "Awaiting Technical Evaluation"

	if (
		(doc.get("workflow_state") or "") in ("", "Draft", "Awaiting Evaluation")
		and sq_vals.docstatus == 0
		and sq_vals.workflow_state in ("Draft", "Awaiting Technical Evaluator", "Rejected")
	):
		if frappe.get_meta("Supplier Quotation").has_field("workflow_state"):
			frappe.db.set_value(
				"Supplier Quotation",
				doc.supplier_quotation,
				"workflow_state",
				target_sq_state,
				update_modified=False,
			)


def on_cancel_technical_evaluation(doc, method=None):
	"""Mark cancelled Technical Evaluation as Cancelled and reset linked Supplier Quotation."""
	doc.db_set("workflow_state", "Cancelled")
	if not doc.get("supplier_quotation") or not frappe.db.exists(
		"Supplier Quotation", doc.supplier_quotation
	):
		return
	sq_vals = frappe.db.get_value(
		"Supplier Quotation",
		doc.supplier_quotation,
		["custom_technical_evaluation", "workflow_state", "docstatus"],
		as_dict=True,
	)
	if not sq_vals or sq_vals.docstatus != 0:
		return
	if sq_vals.custom_technical_evaluation == doc.name:
		frappe.db.set_value(
			"Supplier Quotation",
			doc.supplier_quotation,
			"custom_technical_evaluation",
			None,
			update_modified=False,
		)
		if sq_vals.workflow_state in (
			"Awaiting Technical Evaluation",
			"Awaiting Commercial Assignment",
			"Awaiting Commercial Committee",
			"Rejected",
		):
			frappe.db.set_value("Supplier Quotation", doc.supplier_quotation, "workflow_state", "Draft")


def sync_technical_evaluation_to_supplier_quotation(doc, method=None):
	"""Sync Technical Evaluation outcome (Approved/Rejected) to linked Supplier Quotation."""
	if getattr(frappe.flags, "in_te_sq_sync", False):
		return
	if not doc.get("supplier_quotation") or not frappe.db.exists(
		"Supplier Quotation", doc.supplier_quotation
	):
		return

	state = doc.get("workflow_state")
	if state not in ("Approved", "Rejected"):
		return

	sq = frappe.get_doc("Supplier Quotation", doc.supplier_quotation)
	if sq.docstatus != 0:
		return

	target_state = "Rejected" if state == "Rejected" else "Awaiting Commercial Assignment"
	if state == "Approved" and sq.get("workflow_state") not in (
		"Awaiting Technical Evaluation",
		"Awaiting Technical Proposal",
		"Draft",
		None,
		"",
	):
		return
	if sq.get("workflow_state") == target_state:
		return

	frappe.flags.in_te_sq_sync = True
	prev_user = frappe.session.user
	try:
		frappe.set_user("Administrator")
		sq.workflow_state = target_state
		sq.save(ignore_permissions=True)
		comment = frappe.get_doc(
			{
				"doctype": "Comment",
				"comment_type": "Workflow",
				"reference_doctype": "Supplier Quotation",
				"reference_name": sq.name,
				"content": target_state,
			}
		)
		comment.insert(ignore_permissions=True)
		if prev_user:
			frappe.db.set_value("Comment", comment.name, "owner", prev_user, update_modified=False)
	finally:
		frappe.set_user(prev_user)
		frappe.flags.in_te_sq_sync = False


def validate_supplier_quotation_evaluation(doc, method=None):
	"""Enforce Technical Evaluation & Commercial Assignment gates on Supplier Quotation."""
	state = doc.get("workflow_state") or ""
	has_active_workflow = bool(
		frappe.db.exists("Workflow", {"document_type": "Supplier Quotation", "is_active": 1})
	)

	if not state and not has_active_workflow:
		return

	if state == "Awaiting Technical Evaluation":
		if not doc.get("custom_technical_evaluation"):
			frappe.throw(
				_("Technical Evaluation record is required before moving to Awaiting Technical Evaluation.")
			)

	if state in (
		"Awaiting Commercial Assignment",
		"Awaiting Commercial Committee",
		"Awaiting CEO Approval",
		"Approved",
	) or (method == "before_submit" and has_active_workflow):
		te_name = doc.get("custom_technical_evaluation")
		if not te_name or not frappe.db.exists("Technical Evaluation", te_name):
			frappe.throw(
				_(
					"Supplier Quotation cannot be accepted or processed commercially before Technical Evaluation."
				)
			)
		te_state = frappe.db.get_value("Technical Evaluation", te_name, "workflow_state")
		if te_state != "Approved":
			frappe.throw(
				_(
					"Supplier Quotation cannot proceed because Technical Evaluation {0} is in '{1}' state (must be Approved)."
				).format(te_name, te_state or "Pending")
			)

	if state in ("Awaiting Commercial Committee", "Awaiting CEO Approval", "Approved"):
		assigned_commercial = get_assigned_users_for_evaluation(
			doc.get("custom_commercial_group"), doc.get("custom_commercial_evaluators")
		)
		if not assigned_commercial:
			frappe.throw(_("Please assign a Commercial Committee / Group or Commercial Evaluators first."))

		if state in ("Awaiting CEO Approval", "Approved") or method == "before_submit":
			if not doc.get("custom_supplier_priority"):
				frappe.throw(_("Please select a Priority before submitting this Supplier Quotation."))

		if state == "Awaiting CEO Approval":
			user = frappe.session.user
			if (
				user
				and user != "Administrator"
				and not (set(frappe.get_roles(user)) & (PROCUREMENT_FULL_ACCESS_ROLES | {"CEO"}))
			):
				if user not in assigned_commercial:
					frappe.throw(
						_(
							"Only assigned Commercial Evaluators or Purchase Manager can submit for CEO Approval."
						),
						frappe.PermissionError,
					)

		if state == "Approved" or method == "before_submit":
			user = frappe.session.user
			if (
				user
				and user != "Administrator"
				and "CEO" not in frappe.get_roles(user)
				and "System Manager" not in frappe.get_roles(user)
			):
				if frappe.db.exists("Workflow State", "Awaiting CEO Approval"):
					frappe.throw(
						_("Only CEO can give final approval on Supplier Quotation."),
						frappe.PermissionError,
					)
				if (
					not (set(frappe.get_roles(user)) & PROCUREMENT_FULL_ACCESS_ROLES)
					and user not in assigned_commercial
				):
					frappe.throw(
						_(
							"Only assigned Commercial Evaluators or Purchase Manager can approve this Supplier Quotation."
						),
						frappe.PermissionError,
					)


def handle_supplier_quotation_cancel(doc, method=None):
	"""Cancel linked Technical Evaluation records when a Supplier Quotation is cancelled."""
	doc.ignore_linked_doctypes = list(set(doc.get("ignore_linked_doctypes") or []) | {"Technical Evaluation"})
	if not frappe.db.exists("DocType", "Technical Evaluation"):
		return
	linked_tes = frappe.get_all(
		"Technical Evaluation",
		filters={"supplier_quotation": doc.name, "docstatus": ["<", 2]},
		fields=["name", "docstatus"],
	)
	for row in linked_tes:
		te = frappe.get_doc("Technical Evaluation", row.name)
		te.flags.ignore_permissions = True
		te.ignore_linked_doctypes = list(set(te.get("ignore_linked_doctypes") or []) | {"Supplier Quotation"})
		if te.docstatus == 1:
			te.cancel()
		else:
			frappe.db.set_value(
				"Technical Evaluation",
				te.name,
				{"docstatus": 2, "workflow_state": "Cancelled"},
				update_modified=False,
			)


def handle_supplier_quotation_trash(doc, method=None):
	"""Delete linked Technical Evaluation records when a Supplier Quotation is deleted."""
	if not frappe.db.exists("DocType", "Technical Evaluation"):
		return
	if frappe.get_meta("Supplier Quotation").has_field("custom_technical_evaluation"):
		frappe.db.set_value(
			"Supplier Quotation", doc.name, "custom_technical_evaluation", None, update_modified=False
		)
	linked_tes = frappe.get_all(
		"Technical Evaluation",
		filters={"supplier_quotation": doc.name},
		fields=["name", "docstatus"],
	)
	for row in linked_tes:
		if row.docstatus == 1:
			te = frappe.get_doc("Technical Evaluation", row.name)
			te.flags.ignore_permissions = True
			te.ignore_linked_doctypes = list(
				set(te.get("ignore_linked_doctypes") or []) | {"Supplier Quotation"}
			)
			te.cancel()
		frappe.delete_doc("Technical Evaluation", row.name, ignore_permissions=True, force=True)


def populate_purchase_request_reference(doc, method=None):
	"""Auto-populate Purchase Request, Supplier, and Date on TE, RFQ, SQ, and PO."""
	if doc.doctype == "Technical Evaluation":
		if not doc.get("evaluation_date") and doc.meta.has_field("evaluation_date"):
			doc.evaluation_date = frappe.utils.nowdate()
		if doc.get("supplier_quotation") and frappe.db.exists("Supplier Quotation", doc.supplier_quotation):
			sq_info = frappe.db.get_value(
				"Supplier Quotation",
				doc.supplier_quotation,
				["supplier", "supplier_name"],
				as_dict=True,
			)
			if sq_info:
				if not doc.get("supplier") and doc.meta.has_field("supplier"):
					doc.supplier = sq_info.supplier
				if not doc.get("supplier_name") and doc.meta.has_field("supplier_name"):
					doc.supplier_name = sq_info.supplier_name
		if not doc.get("purchase_request"):
			pr = None
			if doc.get("supplier_quotation") and frappe.db.exists(
				"Supplier Quotation", doc.supplier_quotation
			):
				pr = frappe.db.get_value(
					"Supplier Quotation Item",
					{"parent": doc.supplier_quotation, "material_request": ["is", "set"]},
					"material_request",
				)
			if (
				not pr
				and doc.get("request_for_quotation")
				and frappe.db.exists("Request for Quotation", doc.request_for_quotation)
			):
				pr = frappe.db.get_value(
					"Request for Quotation Item",
					{"parent": doc.request_for_quotation, "material_request": ["is", "set"]},
					"material_request",
				)
			if pr:
				doc.purchase_request = pr
		return

	if frappe.get_meta(doc.doctype).has_field("custom_purchase_request"):
		pr = next(
			(row.get("material_request") for row in (doc.get("items") or []) if row.get("material_request")),
			None,
		)
		bo = next(
			(row.get("blanket_order") for row in (doc.get("items") or []) if row.get("blanket_order")),
			None,
		)
		if not pr and doc.doctype == "Purchase Order" and bo:
			pr = frappe.db.get_value("Blanket Order", bo, "custom_purchase_request")
		if pr:
			doc.custom_purchase_request = pr

		if doc.doctype == "Purchase Order":
			sq = next(
				(
					row.get("supplier_quotation")
					for row in (doc.get("items") or [])
					if row.get("supplier_quotation")
				),
				None,
			)
			if not sq and bo:
				sq = frappe.db.get_value("Blanket Order", bo, "custom_supplier_quotation")
			if sq and frappe.get_meta("Purchase Order").has_field("custom_supplier_quotation"):
				doc.custom_supplier_quotation = sq

			rfq = None
			if sq:
				rfq = frappe.db.get_value(
					"Supplier Quotation Item",
					{"parent": sq, "request_for_quotation": ["is", "set"]},
					"request_for_quotation",
				)
			if rfq and frappe.get_meta("Purchase Order").has_field("custom_request_for_quotation"):
				doc.custom_request_for_quotation = rfq


def validate_rfq_requirements(doc, method=None):
	"""Populate Purchase Request reference and enforce Valid Till deadline on RFQ."""
	populate_purchase_request_reference(doc)
	if not doc.get("custom_valid_till"):
		frappe.throw(_("Valid Till deadline is mandatory on Request for Quotation."))


def validate_rfq_not_expired_for_quotation(doc, method=None):
	"""Block creating or editing Supplier Quotation against an expired RFQ."""
	populate_purchase_request_reference(doc)
	rfq_names = {
		row.get("request_for_quotation")
		for row in (doc.get("items") or [])
		if row.get("request_for_quotation")
	}
	if not rfq_names:
		return
	today = frappe.utils.nowdate()
	for rfq_name in rfq_names:
		rfq_vals = frappe.db.get_value(
			"Request for Quotation",
			rfq_name,
			["status", "custom_valid_till"],
			as_dict=True,
		)
		if not rfq_vals:
			continue
		if rfq_vals.status == "Expired" or (
			rfq_vals.custom_valid_till and str(rfq_vals.custom_valid_till) < today
		):
			frappe.throw(
				_("Request for Quotation {0} has expired. Quotations cannot be created or updated.").format(
					rfq_name
				)
			)


def process_rfq_deadlines():
	"""Daily scheduler: send 1-day-before RFQ deadline reminders and expire overdue RFQs."""
	if not frappe.get_meta("Request for Quotation").has_field("custom_valid_till"):
		return
	today = frappe.utils.nowdate()
	tomorrow = frappe.utils.add_days(today, 1)

	# 1. Reminders 1 day before Valid Till
	upcoming = frappe.get_all(
		"Request for Quotation",
		filters={
			"docstatus": 1,
			"status": ["not in", ["Cancelled", "Expired"]],
			"custom_valid_till": tomorrow,
			"custom_deadline_reminder_sent": 0,
		},
		fields=["name", "owner", "custom_valid_till"],
	)
	for rfq in upcoming:
		quoted_suppliers = set(
			frappe.db.sql(
				"""
				SELECT DISTINCT sq.supplier
				FROM `tabSupplier Quotation` sq
				INNER JOIN `tabSupplier Quotation Item` sqi ON sqi.parent = sq.name
				WHERE sq.docstatus < 2 AND sqi.request_for_quotation = %s
				""",
				(rfq.name,),
				pluck=True,
			)
		)
		invited = frappe.get_all(
			"Request for Quotation Supplier",
			filters={"parent": rfq.name, "parenttype": "Request for Quotation"},
			fields=["supplier", "email_id"],
		)
		for sup in invited:
			if sup.supplier in quoted_suppliers or not sup.email_id:
				continue
			frappe.sendmail(
				recipients=[sup.email_id],
				subject=_("Reminder: RFQ {0} Deadline Tomorrow ({1})").format(
					rfq.name, rfq.custom_valid_till
				),
				message=_("Please submit your quotation for Request for Quotation {0} before {1}.").format(
					rfq.name, rfq.custom_valid_till
				),
				delayed=True,
			)
		if rfq.owner and frappe.db.exists("User", rfq.owner):
			frappe.get_doc(
				{
					"doctype": "Notification Log",
					"for_user": rfq.owner,
					"type": "Alert",
					"document_type": "Request for Quotation",
					"document_name": rfq.name,
					"subject": _("RFQ {0} deadline is tomorrow ({1})").format(
						rfq.name, rfq.custom_valid_till
					),
				}
			).insert(ignore_permissions=True)
		frappe.db.set_value(
			"Request for Quotation", rfq.name, "custom_deadline_reminder_sent", 1, update_modified=False
		)

	# 2. Expire RFQs past Valid Till
	overdue = frappe.get_all(
		"Request for Quotation",
		filters={
			"docstatus": 1,
			"status": ["not in", ["Cancelled", "Expired"]],
			"custom_valid_till": ["<", today],
		},
		pluck="name",
	)
	for rfq_name in overdue:
		frappe.db.set_value("Request for Quotation", rfq_name, "status", "Expired", update_modified=False)


@frappe.whitelist()
def make_blanket_order(source_name: str, target_doc=None):
	"""Map an approved Supplier Quotation into a Purchasing Blanket Order."""
	from frappe.model.mapper import get_mapped_doc

	def set_missing_values(source, target):
		target.blanket_order_type = "Purchasing"
		target.custom_supplier_quotation = source.name
		pr = source.get("custom_purchase_request") or next(
			(r.get("material_request") for r in (source.get("items") or []) if r.get("material_request")),
			None,
		)
		if pr:
			target.custom_purchase_request = pr
		target.from_date = source.transaction_date or frappe.utils.nowdate()
		target.to_date = source.valid_till or frappe.utils.add_months(target.from_date, 12)
		target.tc_name = source.tc_name
		target.terms = source.terms

	return get_mapped_doc(
		"Supplier Quotation",
		source_name,
		{
			"Supplier Quotation": {
				"doctype": "Blanket Order",
				"field_map": {
					"supplier": "supplier",
					"company": "company",
				},
			},
			"Supplier Quotation Item": {
				"doctype": "Blanket Order Item",
				"field_map": {
					"item_code": "item_code",
					"item_name": "item_name",
					"qty": "qty",
					"rate": "rate",
				},
			},
		},
		target_doc,
		set_missing_values,
	)


def set_purchase_order_defaults_and_validate(doc, method=None):
	"""Default Order Type from Blanket Order or Purchase Request, propagate links, and enforce PO workflow."""
	populate_purchase_request_reference(doc)

	linked_sqs = {
		row.get("supplier_quotation") for row in (doc.get("items") or []) if row.get("supplier_quotation")
	}
	if doc.get("custom_supplier_quotation"):
		linked_sqs.add(doc.get("custom_supplier_quotation"))
	for sq_name in linked_sqs:
		sq_state = frappe.db.get_value("Supplier Quotation", sq_name, "workflow_state")
		if sq_state != "Awarded":
			frappe.throw(
				_(
					"Purchase Order can only be created against a CEO-Awarded Supplier Quotation ({0} is currently '{1}')."
				).format(sq_name, sq_state or "Draft")
			)

	has_blanket = any(row.get("blanket_order") for row in (doc.get("items") or []))
	if has_blanket and (
		doc.is_new() or not doc.get("custom_po_type") or doc.get("custom_po_type") == "Material"
	):
		doc.custom_po_type = "Blanket Order"
	elif (not doc.get("custom_po_type") or doc.is_new()) and doc.get("custom_purchase_request"):
		req_type = frappe.db.get_value("Material Request", doc.custom_purchase_request, "jabeen_request_type")
		if req_type in ("Service", "Material"):
			doc.custom_po_type = req_type

	state = doc.get("workflow_state") or ""
	user = frappe.session.user
	is_admin = not user or user == "Administrator" or "System Manager" in frappe.get_roles(user)

	if state == "Awaiting End User":
		end_user = doc.get("custom_end_user")
		if not end_user:
			frappe.throw(_("Please select an End User before sending Purchase Order for confirmation."))
		if not doc.is_new():
			frappe.share.add("Purchase Order", doc.name, end_user, read=1, write=1, notify=1)

	if state in ("Awaiting Buyer", "Draft") and doc.has_value_changed("workflow_state"):
		prev_state = (doc.get_doc_before_save() or {}).get("workflow_state")
		if prev_state == "Awaiting End User" and not is_admin:
			if user != doc.get("custom_end_user"):
				frappe.throw(
					_("Only the assigned End User ({0}) can confirm or return this Purchase Order.").format(
						doc.get("custom_end_user")
					),
					frappe.PermissionError,
				)

	if state == "Awaiting Direct Manager" and doc.has_value_changed("workflow_state") and not is_admin:
		if not (set(frappe.get_roles(user)) & {"Buyer", "Purchase Manager"}):
			frappe.throw(
				_(
					"Only the assigned Buyer or Purchase Manager can send this Purchase Order to Direct Manager."
				),
				frappe.PermissionError,
			)

	prev_state = (doc.get_doc_before_save() or {}).get("workflow_state") or ""
	is_finance_approving = doc.has_value_changed("workflow_state") and (
		(prev_state == "Awaiting Finance Specialist" and state in ("Awaiting CEO Approval", "Approved"))
		or ("Finance Specialist" in frappe.get_roles(user) and state in ("Awaiting CEO Approval", "Approved"))
	)
	if is_finance_approving:
		missing_cc = not doc.get("cost_center") and any(
			not row.get("cost_center") for row in (doc.get("items") or [])
		)
		if missing_cc:
			frappe.throw(_("Please select Cost Center before approving this Purchase Order."))


def retrigger_po_workflow_on_update_items(doc, method=None):
	"""Reset Purchase Order to Awaiting End User (docstatus=0) when updated via Update Items."""
	if doc.docstatus != 1:
		return

	wf_name = frappe.db.get_value("Workflow", {"document_type": "Purchase Order", "is_active": 1}, "name")
	if not wf_name:
		return

	wf_state_field = frappe.db.get_value("Workflow", wf_name, "workflow_state_field") or "workflow_state"

	# Auto-resume On Hold Purchase Order once Re-Approval reaches Approved
	if doc.has_value_changed(wf_state_field) and doc.get(wf_state_field) == "Approved":
		if doc.status == "On Hold":
			doc.status = None
			doc.set_status(update=True)
			doc.db_set("status", doc.status, update_modified=False)
			doc.add_comment("Workflow", _("Purchase Order resumed after final Re-Approval."))
		return

	cmd = (frappe.form_dict.get("cmd") or "") if hasattr(frappe, "form_dict") and frappe.form_dict else ""
	req_path = getattr(getattr(frappe, "request", None), "path", "") or ""
	is_update_items = (
		cmd == "erpnext.controllers.accounts_controller.update_child_qty_rate"
		or req_path.endswith("update_child_qty_rate")
		or frappe.flags.get("in_po_update_items")
		or (doc.get(wf_state_field) == "Approved" and not doc.has_value_changed(wf_state_field))
	)
	if not is_update_items:
		return

	target_state = (
		frappe.db.get_value(
			"Workflow Document State",
			{"parent": wf_name, "state": "Re: Awaiting End User"},
			"state",
		)
		or "Re: Awaiting End User"
	)

	doc.db_set(wf_state_field, target_state, update_modified=False)
	doc.db_set("status", "On Hold", update_modified=False)
	doc.set(wf_state_field, target_state)
	doc.status = "On Hold"
	doc.add_comment(
		"Workflow",
		_("Purchase Order items updated via Update Items; put On Hold pending {0}.").format(target_state),
	)


@frappe.whitelist()
def make_contract_from_sq(source_name: str, target_doc=None):
	"""Map an Awarded Supplier Quotation to a Contract."""
	sq = frappe.get_doc("Supplier Quotation", source_name)
	if sq.get("workflow_state") != "Awarded":
		frappe.throw(_("Only CEO-Awarded Supplier Quotations can create a Contract."))

	contract = frappe.new_doc("Contract")
	contract.party_type = "Supplier"
	contract.party_name = sq.supplier
	contract.custom_supplier_quotation = sq.name
	contract.custom_purchase_request = sq.get("custom_purchase_request")
	contract.custom_payment_terms_template = sq.get("payment_terms_template")
	contract.custom_contract_amount = flt(sq.grand_total)
	contract.contract_terms = sq.get("terms") or ""
	return contract


@frappe.whitelist()
def make_purchase_invoice_from_contract(source_name: str, target_doc=None):
	"""Create a Purchase Invoice linked to a Contract, auto-filling items & rates from Supplier Quotation."""
	contract = frappe.get_doc("Contract", source_name)
	pi = frappe.new_doc("Purchase Invoice")
	pi.supplier = contract.party_name
	pi.custom_contract = contract.name
	if contract.get("custom_payment_terms_template"):
		pi.payment_terms_template = contract.custom_payment_terms_template
	if contract.get("custom_supplier_quotation"):
		pi.custom_supplier_quotation = contract.custom_supplier_quotation
	if contract.get("custom_purchase_request"):
		pi.custom_purchase_request = contract.custom_purchase_request

	sq_name = contract.get("custom_supplier_quotation")
	if sq_name and frappe.db.exists("Supplier Quotation", sq_name):
		sq = frappe.get_doc("Supplier Quotation", sq_name)
		if sq.company:
			pi.company = sq.company
		if sq.currency:
			pi.currency = sq.currency
		if sq.buying_price_list:
			pi.buying_price_list = sq.buying_price_list
		if not pi.get("custom_purchase_request") and sq.get("custom_purchase_request"):
			pi.custom_purchase_request = sq.custom_purchase_request

		for item in sq.items or []:
			pi.append(
				"items",
				{
					"item_code": item.item_code,
					"item_name": item.item_name,
					"description": item.description,
					"qty": item.qty,
					"uom": item.uom,
					"stock_uom": item.stock_uom,
					"conversion_factor": item.conversion_factor,
					"rate": item.rate,
					"cost_center": item.cost_center,
					"warehouse": item.warehouse,
					"material_request": item.material_request or pi.get("custom_purchase_request"),
					"material_request_item": item.material_request_item,
				},
			)
		if sq.get("taxes_and_charges"):
			pi.taxes_and_charges = sq.taxes_and_charges
		for tax in sq.get("taxes") or []:
			pi.append(
				"taxes",
				{
					"charge_type": tax.charge_type,
					"account_head": tax.account_head,
					"description": tax.description,
					"rate": tax.rate,
					"cost_center": tax.cost_center,
					"included_in_print_rate": tax.included_in_print_rate,
				},
			)

	pi.run_method("set_missing_values")
	pi.run_method("calculate_taxes_and_totals")
	return pi


def validate_payment_entry_attachment(doc, method=None):
	"""Require at least one attached File before submitting a Payment Entry."""
	if not frappe.db.exists("File", {"attached_to_doctype": "Payment Entry", "attached_to_name": doc.name}):
		frappe.throw(_("Please attach at least one supporting document before submitting Payment Entry."))


def get_contract_attachment_pages(contract_name: str) -> list[dict]:
	"""Render attached PDFs and images on a Contract into page images for Print Format display."""
	import base64
	import os

	if not contract_name:
		return []

	files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": "Contract", "attached_to_name": contract_name},
		fields=["name", "file_name", "file_url"],
		order_by="creation asc",
	)
	pages: list[dict] = []
	for f in files:
		url = (f.file_url or "").strip()
		lower = url.lower()
		if lower.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif")):
			pages.append(
				{
					"file_name": f.file_name or url,
					"page": 1,
					"total_pages": 1,
					"data_uri": url,
				}
			)
			continue
		if not lower.endswith(".pdf"):
			continue
		try:
			file_doc = frappe.get_doc("File", f.name)
			full_path = file_doc.get_full_path()
			if not full_path or not os.path.exists(full_path):
				continue
			import pymupdf

			with pymupdf.open(full_path) as pdf_doc:
				total = len(pdf_doc)
				for idx, page in enumerate(pdf_doc, start=1):
					png_bytes = page.get_pixmap(dpi=120).tobytes("png")
					b64 = base64.b64encode(png_bytes).decode("ascii")
					pages.append(
						{
							"file_name": f.file_name or url,
							"page": idx,
							"total_pages": total,
							"data_uri": f"data:image/png;base64,{b64}",
						}
					)
		except Exception:
			frappe.log_error(frappe.get_traceback(), "Contract PDF Print Render Error")
	return pages


def populate_procurement_department(doc, method=None):
	"""Populate department on PO/Contract/PR/PI from End User, linked PR/PO/Contract, or requester."""
	if not doc or not doc.meta.has_field("department") or doc.get("department"):
		return

	dept = None
	if doc.get("custom_end_user"):
		dept = frappe.db.get_value("Employee", {"user_id": doc.custom_end_user}, "department")

	if not dept and doc.get("custom_purchase_request"):
		dept = frappe.db.get_value("Material Request", doc.custom_purchase_request, "department")

	if not dept and doc.get("custom_contract"):
		dept = frappe.db.get_value("Contract", doc.custom_contract, "department")

	if not dept and doc.get("custom_supplier_quotation"):
		pr = frappe.db.get_value(
			"Supplier Quotation", doc.custom_supplier_quotation, "custom_purchase_request"
		)
		if pr:
			dept = frappe.db.get_value("Material Request", pr, "department")

	if not dept:
		for row in doc.get("items") or []:
			if row.get("material_request"):
				dept = frappe.db.get_value("Material Request", row.material_request, "department")
				if dept:
					break
			if row.get("purchase_order"):
				dept = frappe.db.get_value("Purchase Order", row.purchase_order, "department")
				if dept:
					break

	if not dept:
		requester = (
			doc.get("owner")
			if doc.get("owner") and doc.get("owner") != "Administrator"
			else frappe.session.user
		)
		if requester and requester != "Administrator":
			dept = frappe.db.get_value("Employee", {"user_id": requester}, "department")

	if dept:
		doc.department = dept
