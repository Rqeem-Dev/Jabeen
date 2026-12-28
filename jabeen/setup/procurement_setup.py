"""Procurement roles, permissions, and reference data backfills."""

import frappe


def _ensure_role(role_name: str):
	if not frappe.db.exists("Role", role_name):
		frappe.get_doc({"doctype": "Role", "role_name": role_name, "desk_access": 1}).insert(
			ignore_permissions=True
		)


def sync_procurement_setup():
	"""Ensure procurement roles/permissions and backfill reference fields on TE and PO."""
	from frappe.permissions import add_permission, update_permission_property

	for role in (
		"CEO",
		"Purchase Master Manager",
		"Purchase Manager",
		"Buyer",
		"Direct Manager",
		"Section Head",
	):
		_ensure_role(role)

	for dt in ("Supplier Quotation", "Purchase Order"):
		if not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": "CEO", "permlevel": 0}):
			add_permission(dt, "CEO", 0)
		update_permission_property(dt, "CEO", 0, "read", 1)
		update_permission_property(dt, "CEO", 0, "write", 1)
		update_permission_property(dt, "CEO", 0, "submit", 1)
	for dt in ("Item", "Account"):
		if not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": "CEO", "permlevel": 0}):
			add_permission(dt, "CEO", 0)
		update_permission_property(dt, "CEO", 0, "read", 1)

	backfill_technical_evaluation_metadata()
	backfill_purchase_order_references()


def backfill_technical_evaluation_metadata():
	"""Backfill supplier, supplier_name, evaluation_date, and purchase_request on existing Technical Evaluations."""
	if not frappe.db.exists("DocType", "Technical Evaluation"):
		return
	rows = frappe.get_all(
		"Technical Evaluation",
		filters={"supplier_quotation": ["is", "set"]},
		fields=[
			"name",
			"supplier_quotation",
			"supplier",
			"supplier_name",
			"evaluation_date",
			"purchase_request",
			"creation",
		],
	)
	for row in rows:
		updates = {}
		if not row.evaluation_date and row.creation:
			updates["evaluation_date"] = str(row.creation)[:10]
		if not row.supplier or not row.supplier_name:
			sq_info = frappe.db.get_value(
				"Supplier Quotation", row.supplier_quotation, ["supplier", "supplier_name"], as_dict=True
			)
			if sq_info:
				if not row.supplier and sq_info.supplier:
					updates["supplier"] = sq_info.supplier
				if not row.supplier_name and sq_info.supplier_name:
					updates["supplier_name"] = sq_info.supplier_name
		if not row.purchase_request:
			pr = frappe.db.get_value(
				"Supplier Quotation Item",
				{"parent": row.supplier_quotation, "material_request": ["is", "set"]},
				"material_request",
			)
			if pr:
				updates["purchase_request"] = pr
		if updates:
			frappe.db.set_value("Technical Evaluation", row.name, updates, update_modified=False)


def backfill_purchase_order_references():
	"""Backfill Purchase Request, Supplier Quotation, RFQ, and Order Type on existing Purchase Orders."""
	if not frappe.db.exists("DocType", "Purchase Order"):
		return
	po_meta = frappe.get_meta("Purchase Order")
	if not po_meta.has_field("custom_supplier_quotation"):
		return

	pos = frappe.get_all(
		"Purchase Order",
		filters={"docstatus": ["<", 2]},
		fields=[
			"name",
			"custom_po_type",
			"custom_purchase_request",
			"custom_supplier_quotation",
			"custom_request_for_quotation",
		],
	)
	for po in pos:
		updates = {}
		items = frappe.get_all(
			"Purchase Order Item",
			filters={"parent": po.name, "parenttype": "Purchase Order"},
			fields=["material_request", "supplier_quotation", "blanket_order"],
		)
		bo = next((i.blanket_order for i in items if i.blanket_order), None)
		pr = po.custom_purchase_request or next(
			(i.material_request for i in items if i.material_request), None
		)
		if not pr and bo:
			pr = frappe.db.get_value("Blanket Order", bo, "custom_purchase_request")
		if pr and not po.custom_purchase_request:
			updates["custom_purchase_request"] = pr

		sq = po.custom_supplier_quotation or next(
			(i.supplier_quotation for i in items if i.supplier_quotation), None
		)
		if not sq and bo:
			sq = frappe.db.get_value("Blanket Order", bo, "custom_supplier_quotation")
		if sq and not po.custom_supplier_quotation:
			updates["custom_supplier_quotation"] = sq

		rfq = po.custom_request_for_quotation
		if not rfq and sq:
			rfq = frappe.db.get_value(
				"Supplier Quotation Item",
				{"parent": sq, "request_for_quotation": ["is", "set"]},
				"request_for_quotation",
			)
		if rfq and not po.custom_request_for_quotation:
			updates["custom_request_for_quotation"] = rfq

		if bo and po.custom_po_type != "Blanket Order":
			updates["custom_po_type"] = "Blanket Order"
		elif po.custom_po_type == "PO Material":
			updates["custom_po_type"] = "Material"
		elif po.custom_po_type == "PO Service":
			updates["custom_po_type"] = "Service"

		if updates:
			frappe.db.set_value("Purchase Order", po.name, updates, update_modified=False)
