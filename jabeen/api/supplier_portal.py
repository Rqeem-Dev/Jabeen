"""APIs for the modern Frappe UI Supplier Portal (/supplier-portal) and Supplier Portal Invitations."""

import json

import frappe
from erpnext.controllers.website_list_for_contact import get_parents_for_user
from frappe import _
from frappe.utils import cint, flt, nowdate

INVITE_ALLOWED_ROLES = {"System Manager", "Purchase Manager", "Buyer"}


def _get_cr_fieldname() -> str | None:
	"""Detect the existing CR No fieldname on Supplier (e.g. from zatca_integration / saudi_compliance)."""
	meta = frappe.get_meta("Supplier")
	for candidate in ("custom_cr_no", "cr_no", "custom_cr_number", "cr_number"):
		if meta.has_field(candidate):
			return candidate
	for df in meta.fields:
		if (df.label or "").strip().lower() in ("cr no", "cr number", "commercial registration"):
			return df.fieldname
	return None


def _awaiting_evaluator_state() -> str:
	"""Return 'Awaiting Technical Evaluator' if configured on Supplier Quotation workflow, else 'Awaiting Technical Evaluation'."""
	if frappe.db.exists("Workflow State", "Awaiting Technical Evaluator"):
		return "Awaiting Technical Evaluator"
	return "Awaiting Technical Evaluation"


def _portal_proposal_stage(workflow_state: str | None, status: str | None) -> str:
	stage = (workflow_state or status or "Draft").strip()
	return "Submitted" if stage == "Draft" else stage


def _get_portal_supplier(user: str | None = None) -> str:
	"""Resolve the Supplier linked to the logged-in Website User via standard ERPNext Portal/Contact or User Permission."""
	user = user or frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Please log in to access the Supplier Portal."), frappe.PermissionError)

	suppliers = get_parents_for_user("Supplier", user)
	if suppliers:
		return suppliers[0]

	permitted = frappe.get_all(
		"User Permission",
		filters={"user": user, "allow": "Supplier"},
		pluck="for_value",
		limit=1,
	)
	if permitted:
		return permitted[0]

	if user == "Administrator" or (set(frappe.get_roles(user)) & {"System Manager", "Purchase Manager"}):
		preview_supplier = frappe.db.get_value("Supplier", {}, "name")
		if preview_supplier:
			return preview_supplier

	frappe.throw(
		_("Your account ({0}) is not linked to any Supplier. Please contact Procurement.").format(user),
		frappe.PermissionError,
	)


def _get_primary_address(supplier: str) -> dict:
	primary_addr = frappe.db.get_value("Supplier", supplier, "supplier_primary_address")
	if not primary_addr:
		linked = frappe.db.sql(
			"""
			SELECT dl.parent
			FROM `tabDynamic Link` dl
			INNER JOIN `tabAddress` addr ON addr.name = dl.parent
			WHERE dl.parenttype = 'Address' AND dl.link_doctype = 'Supplier' AND dl.link_name = %s
			ORDER BY addr.is_primary_address DESC, addr.creation ASC
			LIMIT 1
			""",
			(supplier,),
			pluck=True,
		)
		primary_addr = linked[0] if linked else None

	if not primary_addr or not frappe.db.exists("Address", primary_addr):
		return {}

	return (
		frappe.db.get_value(
			"Address",
			primary_addr,
			[
				"name",
				"address_line1",
				"address_line2",
				"city",
				"county",
				"state",
				"pincode",
				"country",
				"phone",
			],
			as_dict=True,
		)
		or {}
	)


def _get_default_bank_account(supplier: str) -> dict:
	default_ba = frappe.db.get_value("Supplier", supplier, "default_bank_account")
	if not default_ba:
		default_ba = frappe.db.get_value(
			"Bank Account",
			{"party_type": "Supplier", "party": supplier},
			"name",
			order_by="is_default desc, creation asc",
		)
	if not default_ba or not frappe.db.exists("Bank Account", default_ba):
		return {}

	return (
		frappe.db.get_value(
			"Bank Account",
			default_ba,
			["name", "account_name", "bank", "bank_account_no", "iban", "branch_code"],
			as_dict=True,
		)
		or {}
	)


def _get_portal_master_lists() -> tuple[list[str], list[str], list[str]]:
	"""Return cached (banks, countries, saudi_cities) to avoid querying 400+ rows per portal refresh."""
	cache_key = "jabeen_supplier_portal_masters"
	cached = frappe.cache.get_value(cache_key)
	if isinstance(cached, dict):
		return (
			cached.get("banks") or [],
			cached.get("countries") or [],
			cached.get("saudi_cities") or [],
		)

	banks = frappe.get_all("Bank", pluck="name", order_by="name asc", limit=100)
	countries = frappe.get_all("Country", pluck="name", order_by="name asc", limit=300)
	saudi_cities = _get_saudi_cities()
	frappe.cache.set_value(
		cache_key,
		{"banks": banks, "countries": countries, "saudi_cities": saudi_cities},
		expires_in_sec=3600,
	)
	return banks, countries, saudi_cities


def _get_saudi_cities() -> list[str]:
	try:
		from zatca_integration.saudi_arabia_electronic_invoicing.saudi_national_address import city_options

		return list(city_options() or [])
	except Exception:
		return []


STEP_KEY_TO_NUM = {
	"Company & Tax": 1,
	"National Address": 2,
	"Bank Account": 3,
	"Onboarding Documents": 4,
}


def _get_supplier_template_steps(supplier_doc) -> list[int]:
	"""Return ordered list of step numbers (1-4) configured on the Supplier's Onboarding Template."""
	if not frappe.db.exists("DocType", "Supplier Onboarding Template"):
		return [1, 2, 3, 4]
	template_name = supplier_doc.get("custom_onboarding_template") or frappe.db.get_value(
		"Supplier Onboarding Template", {"is_default": 1}, "name"
	)
	if not template_name or not frappe.db.exists("Supplier Onboarding Template", template_name):
		return [1, 2, 3, 4]

	rows = frappe.get_all(
		"Supplier Onboarding Step",
		filters={"parent": template_name, "parenttype": "Supplier Onboarding Template"},
		fields=["step_name", "is_mandatory"],
		order_by="idx asc",
	)
	steps = []
	for row in rows:
		num = STEP_KEY_TO_NUM.get(row.step_name)
		if num and num not in steps:
			steps.append(num)
	if (
		4 not in steps
		and frappe.db.exists("DocType", "Supplier Onboarding Document")
		and frappe.db.exists(
			"Supplier Onboarding Document",
			{"parent": template_name, "parenttype": "Supplier Onboarding Template"},
		)
	):
		steps.append(4)
	return steps or [1, 2, 3, 4]


def _get_template_onboarding_documents(supplier_doc) -> list[dict]:
	"""Return required onboarding documents from the Supplier's Onboarding Template + any uploaded URLs."""
	if not frappe.db.exists("DocType", "Supplier Onboarding Document"):
		return []
	template_name = supplier_doc.get("custom_onboarding_template") or frappe.db.get_value(
		"Supplier Onboarding Template", {"is_default": 1}, "name"
	)
	if not template_name or not frappe.db.exists("Supplier Onboarding Template", template_name):
		return []
	tpl_docs = frappe.get_all(
		"Supplier Onboarding Document",
		filters={"parent": template_name, "parenttype": "Supplier Onboarding Template"},
		fields=["document_name", "mandatory"],
		order_by="idx asc",
	)
	uploads = {}
	raw_uploads = supplier_doc.get("custom_onboarding_uploads")
	if raw_uploads:
		try:
			uploads = json.loads(raw_uploads) or {}
		except Exception:
			uploads = {}
	return [
		{
			"document_name": row.document_name,
			"mandatory": cint(row.mandatory),
			"attachment": uploads.get(row.document_name, ""),
		}
		for row in tpl_docs
	]


def _compute_onboarding_progress(
	supplier_doc, cr_fieldname: str | None, address: dict, bank_account: dict
) -> dict:
	cr_val = supplier_doc.get(cr_fieldname) if cr_fieldname else None
	template_steps = _get_supplier_template_steps(supplier_doc)
	has_addr = bool(
		address.get("address_line1")
		and address.get("address_line2")
		and address.get("city")
		and (address.get("county") or address.get("city"))
		and address.get("pincode")
	)
	doc_rows = _get_template_onboarding_documents(supplier_doc)
	mandatory_docs = [d for d in doc_rows if cint(d.get("mandatory"))]
	docs_done = (
		all(bool((d.get("attachment") or "").strip()) for d in mandatory_docs)
		if mandatory_docs
		else all(bool((d.get("attachment") or "").strip()) for d in doc_rows)
	)
	all_items = [
		{
			"step": 1,
			"label": _("VAT No (Tax ID)"),
			"description": _("Enter 15-digit VAT / Tax ID"),
			"done": bool((supplier_doc.get("tax_id") or "").strip()),
		},
		(
			{
				"step": 1,
				"label": _("CR No"),
				"description": _("Enter Commercial Registration Number"),
				"done": bool((cr_val or "").strip()),
			}
			if cr_fieldname
			else {
				"step": 1,
				"label": _("Country"),
				"description": _("Select Company Country"),
				"done": bool(supplier_doc.get("country")),
			}
		),
		{
			"step": 2,
			"label": _("National Address"),
			"description": _("Street Name, Building No, District, City Name & Postal Code"),
			"done": has_addr,
		},
		{
			"step": 3,
			"label": _("Bank Account & IBAN"),
			"description": _("Bank Name, Account Number & IBAN"),
			"done": bool(
				bank_account.get("bank") and (bank_account.get("iban") or bank_account.get("bank_account_no"))
			),
		},
		{
			"step": 4,
			"label": _("Onboarding Documents"),
			"description": _("Upload required company & compliance documents"),
			"done": docs_done,
		},
	]
	checklist = [item for item in all_items if item["step"] in template_steps]
	completed = sum(1 for item in checklist if item["done"])
	total = len(checklist)
	pct = round((completed / total) * 100) if total else 0
	current_state = (supplier_doc.get("workflow_state") or "").strip()
	if current_state == "Approved":
		status = "Approved"
	elif completed == total and total > 0:
		status = "Awaiting Confirmation"
	elif completed > 0:
		status = "In Progress"
	else:
		status = "Pending"
	return {
		"percentage": pct,
		"completed_steps": completed,
		"total_steps": total,
		"status": status,
		"template_steps": template_steps,
		"checklist": checklist,
	}


def _get_portal_enabled_sections(user: str | None = None) -> dict:
	"""Read Portal Settings menu items enabled for the current user's roles."""
	user = user or frappe.session.user
	user_roles = set(frappe.get_roles(user))
	settings = frappe.get_cached_doc("Portal Settings")

	sections = {}
	for row in list(settings.get("menu") or []) + list(settings.get("custom_menu") or []):
		if not cint(row.get("enabled")):
			continue
		if row.get("role") and row.get("role") not in user_roles:
			continue
		ref_dt = row.get("reference_doctype")
		if ref_dt:
			sections[ref_dt] = {
				"title": row.get("title") or ref_dt,
				"route": row.get("route") or "",
			}
	return sections


@frappe.whitelist()
def get_supplier_portal_data() -> dict:
	"""Return dashboard data for the logged-in Supplier portal user."""
	supplier_name = _get_portal_supplier()
	supplier_doc = frappe.get_doc("Supplier", supplier_name)
	cr_fieldname = _get_cr_fieldname()
	address = _get_primary_address(supplier_name)
	bank_account = _get_default_bank_account(supplier_name)
	onboarding = _compute_onboarding_progress(supplier_doc, cr_fieldname, address, bank_account)
	enabled_sections = _get_portal_enabled_sections()

	# Open RFQs invited to
	rfq_names = frappe.db.sql(
		"""
		SELECT DISTINCT rfq.name
		FROM `tabRequest for Quotation` rfq
		INNER JOIN `tabRequest for Quotation Supplier` rfqs ON rfqs.parent = rfq.name
		WHERE rfq.docstatus = 1 AND rfq.status != 'Cancelled' AND rfqs.supplier = %s
		ORDER BY rfq.transaction_date DESC, rfq.creation DESC
		LIMIT 50
		""",
		(supplier_name,),
		pluck=True,
	)

	sq_meta = frappe.get_meta("Supplier Quotation")
	has_sq_wf = sq_meta.has_field("workflow_state")

	sq_by_rfq = {}
	if rfq_names:
		wf_col = ", sq.workflow_state" if has_sq_wf else ""
		for row in frappe.db.sql(
			f"""
			SELECT DISTINCT sqi.request_for_quotation, sq.name, sq.status{wf_col}
			FROM `tabSupplier Quotation Item` sqi
			INNER JOIN `tabSupplier Quotation` sq ON sq.name = sqi.parent
			WHERE sq.supplier = %s AND sq.docstatus < 2 AND sqi.request_for_quotation IN %s
			""",
			(supplier_name, tuple(rfq_names)),
			as_dict=True,
		):
			sq_by_rfq[row.request_for_quotation] = row

	open_rfqs = []
	if rfq_names:
		rfq_meta = frappe.get_meta("Request for Quotation")
		rfq_fields = ["name", "company", "transaction_date", "status", "message_for_supplier"]
		if rfq_meta.has_field("custom_valid_till"):
			rfq_fields.append("custom_valid_till")
		rfqs = frappe.get_all(
			"Request for Quotation",
			filters={"name": ["in", rfq_names]},
			fields=rfq_fields,
			order_by="transaction_date desc",
		)
		for rfq in rfqs:
			linked_sq = sq_by_rfq.get(rfq.name)
			rfq["commercial_proposal"] = linked_sq.name if linked_sq else None
			rfq["proposal_state"] = (
				_portal_proposal_stage(linked_sq.get("workflow_state"), linked_sq.status)
				if linked_sq
				else None
			)
			rfq["is_expired"] = bool(
				rfq.status == "Expired"
				or (rfq.get("custom_valid_till") and str(rfq.get("custom_valid_till")) < nowdate())
			)
			open_rfqs.append(rfq)

	base_sq_fields = [
		"name",
		"company",
		"transaction_date",
		"valid_till",
		"grand_total",
		"currency",
		"status",
	]
	optional_sq_fields = ["workflow_state", "custom_supplier_priority", "custom_technical_evaluation"]
	sq_fields = base_sq_fields + [f for f in optional_sq_fields if sq_meta.has_field(f)]

	commercial_proposals = frappe.get_all(
		"Supplier Quotation",
		filters={"supplier": supplier_name, "docstatus": ["<", 2]},
		fields=sq_fields,
		order_by="modified desc",
		limit=50,
	)

	for p in commercial_proposals:
		stage = _portal_proposal_stage(p.get("workflow_state"), p.get("status"))
		p["workflow_state"] = stage
		p["status"] = stage

	purchase_orders = frappe.get_all(
		"Purchase Order",
		filters={"supplier": supplier_name, "docstatus": 1},
		fields=[
			"name",
			"company",
			"transaction_date",
			"schedule_date",
			"grand_total",
			"currency",
			"status",
			"per_billed",
			"docstatus",
		],
		order_by="transaction_date desc",
		limit=50,
	)
	po_names = [po.name for po in purchase_orders]
	po_items_map: dict[str, list[dict]] = {}
	if po_names:
		for row in frappe.get_all(
			"Purchase Order Item",
			filters={"parent": ["in", po_names], "parenttype": "Purchase Order"},
			fields=["name", "parent", "item_code", "item_name", "qty", "billed_amt", "rate", "uom", "amount"],
			order_by="idx asc",
		):
			qty = flt(row.qty)
			rate = flt(row.rate)
			billed_qty = (flt(row.billed_amt) / rate) if rate > 0 else 0.0
			rem_qty = max(0.0, flt(qty - billed_qty, 4))
			if rem_qty > 0:
				po_items_map.setdefault(row.parent, []).append(
					{
						"po_detail": row.name,
						"item_code": row.item_code,
						"item_name": row.item_name or row.item_code,
						"qty": qty,
						"remaining_qty": rem_qty,
						"rate": rate,
						"uom": row.uom or "",
						"amount": flt(rem_qty * rate, 2),
					}
				)
	for po in purchase_orders:
		po["items"] = po_items_map.get(po.name, [])

	pi_fields = [
		"name",
		"company",
		"posting_date",
		"due_date",
		"bill_no",
		"bill_date",
		"grand_total",
		"outstanding_amount",
		"currency",
		"status",
		"docstatus",
	]
	pi_meta = frappe.get_meta("Purchase Invoice")
	if pi_meta.has_field("workflow_state"):
		pi_fields.append("workflow_state")
	if pi_meta.has_field("custom_attach"):
		pi_fields.append("custom_attach")

	purchase_invoices = frappe.get_all(
		"Purchase Invoice",
		filters={"supplier": supplier_name, "docstatus": ["<", 2]},
		fields=pi_fields,
		order_by="posting_date desc",
		limit=50,
	)
	pi_names = [inv.name for inv in purchase_invoices]
	pi_items_map: dict[str, list[dict]] = {}
	if pi_names:
		for row in frappe.get_all(
			"Purchase Invoice Item",
			filters={"parent": ["in", pi_names], "parenttype": "Purchase Invoice"},
			fields=[
				"name",
				"parent",
				"po_detail",
				"purchase_order",
				"item_code",
				"item_name",
				"qty",
				"rate",
				"uom",
				"amount",
			],
			order_by="idx asc",
		):
			pi_items_map.setdefault(row.parent, []).append(
				{
					"pi_detail": row.name,
					"po_detail": row.po_detail or "",
					"purchase_order": row.purchase_order or "",
					"item_code": row.item_code,
					"item_name": row.item_name or row.item_code,
					"qty": flt(row.qty),
					"remaining_qty": flt(row.qty),
					"rate": flt(row.rate),
					"uom": row.uom or "",
					"amount": flt(row.amount, 2),
				}
			)
	for inv in purchase_invoices:
		inv["items"] = pi_items_map.get(inv.name, [])
		inv["workflow_state"] = inv.get("workflow_state") or ("Submitted" if inv.docstatus == 1 else "Draft")

	supplier_status = (
		"Disabled" if cint(supplier_doc.disabled) else ("On Hold" if cint(supplier_doc.on_hold) else "Active")
	)
	pending_proposals = sum(
		1
		for p in commercial_proposals
		if (p.get("workflow_state") or p.get("status") or "").lower().startswith("awaiting")
	)
	total_po_amount = sum(flt(o.get("grand_total")) for o in purchase_orders)
	total_outstanding = sum(flt(inv.get("outstanding_amount")) for inv in purchase_invoices)
	currency = (
		(purchase_orders[0].get("currency") if purchase_orders else None)
		or (commercial_proposals[0].get("currency") if commercial_proposals else None)
		or supplier_doc.default_currency
		or "SAR"
	)

	banks, countries, saudi_cities = _get_portal_master_lists()

	onboarding_docs = _get_template_onboarding_documents(supplier_doc)

	tax_withholding_categories = frappe.get_all(
		"Tax Withholding Category",
		fields=["name", "category_name"],
		order_by="name asc",
	)

	return {
		"supplier": {
			"name": supplier_doc.name,
			"supplier_name": supplier_doc.supplier_name,
			"custom_supplier_name_ar": supplier_doc.get("custom_supplier_name_ar") or "",
			"supplier_group": supplier_doc.supplier_group,
			"supplier_type": supplier_doc.supplier_type,
			"supplier_status": supplier_status,
			"country": supplier_doc.country,
			"tax_withholding_category": supplier_doc.tax_withholding_category,
			"website": supplier_doc.website,
			"tax_id": supplier_doc.tax_id,
			"cr_no": supplier_doc.get(cr_fieldname) if cr_fieldname else "",
			"has_cr_field": bool(cr_fieldname),
			"workflow_state": supplier_doc.get("workflow_state") or onboarding["status"],
		},
		"address": address,
		"bank_account": bank_account,
		"onboarding": onboarding,
		"onboarding_documents": onboarding_docs,
		"banks": banks,
		"countries": countries,
		"saudi_cities": saudi_cities,
		"tax_withholding_categories": tax_withholding_categories,
		"open_rfqs": open_rfqs,
		"commercial_proposals": commercial_proposals,
		"purchase_orders": purchase_orders,
		"purchase_invoices": purchase_invoices,
		"enabled_sections": enabled_sections,
		"summary": {
			"pending_proposals": pending_proposals,
			"total_po_amount": total_po_amount,
			"total_outstanding": total_outstanding,
			"currency": currency,
		},
		"counts": {
			"open_rfqs": len(open_rfqs),
			"commercial_proposals": len(commercial_proposals),
			"purchase_orders": len(purchase_orders),
			"purchase_invoices": len(purchase_invoices),
		},
	}


@frappe.whitelist()
def get_rfq_details(rfq_name: str) -> dict:
	"""Return RFQ items for the invited Supplier."""
	supplier_name = _get_portal_supplier()
	if not frappe.db.exists(
		"Request for Quotation Supplier", {"parent": rfq_name, "supplier": supplier_name}
	):
		frappe.throw(
			_("You are not invited to Request for Quotation {0}.").format(rfq_name), frappe.PermissionError
		)

	rfq = frappe.get_doc("Request for Quotation", rfq_name)
	if rfq.docstatus != 1:
		frappe.throw(_("Request for Quotation {0} is not open.").format(rfq_name))

	return {
		"name": rfq.name,
		"company": rfq.company,
		"transaction_date": str(rfq.transaction_date),
		"message_for_supplier": rfq.message_for_supplier or "",
		"payment_terms_template": rfq.get("custom_payment_terms_template") or "",
		"incoterm": rfq.get("incoterm") or "",
		"tc_name": rfq.get("tc_name") or "",
		"terms": rfq.get("terms") or "",
		"items": [
			{
				"name": row.name,
				"item_code": row.item_code,
				"item_name": row.item_name,
				"description": row.description,
				"qty": row.qty,
				"uom": row.uom,
				"warehouse": row.warehouse,
			}
			for row in rfq.items
		],
	}


@frappe.whitelist()
def upload_portal_file() -> dict:
	"""Allow an authenticated Supplier Portal user to upload a private attachment."""
	supplier_name = _get_portal_supplier()
	uploaded = frappe.request.files.get("file") if frappe.request and frappe.request.files else None
	if not uploaded or not uploaded.filename:
		frappe.throw(_("Please select a file to upload."))

	content = uploaded.stream.read()
	if not content:
		frappe.throw(_("Uploaded file is empty."))

	current_user = frappe.session.user
	try:
		frappe.set_user("Administrator")
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": uploaded.filename,
				"content": content,
				"is_private": 1,
				"attached_to_doctype": "Supplier",
				"attached_to_name": supplier_name,
			}
		)
		file_doc.save(ignore_permissions=True)
	finally:
		frappe.set_user(current_user)

	return {"file_url": file_doc.file_url, "file_name": file_doc.file_name}


def _validate_pdf_attachment(file_url: str | None, label: str) -> None:
	if not (file_url or "").strip():
		frappe.throw(_("{0} (PDF) is required before submitting.").format(label))
	clean = file_url.split("?")[0].strip().lower()
	if not clean.endswith(".pdf"):
		frappe.throw(_("{0} must be a PDF file (.pdf).").format(label))


@frappe.whitelist()
def submit_rfq_quotation(
	rfq_name: str,
	items,
	valid_till: str | None = None,
	quotation_number: str | None = None,
	technical_proposal: str | None = None,
	commercial_proposal: str | None = None,
	technical_notes: str | None = None,
	terms: str | None = None,
) -> dict:
	"""Create Commercial Proposal (Supplier Quotation) + Technical Evaluation from an invited RFQ."""
	supplier_name = _get_portal_supplier()
	if not frappe.db.exists(
		"Request for Quotation Supplier", {"parent": rfq_name, "supplier": supplier_name}
	):
		frappe.throw(
			_("You are not invited to Request for Quotation {0}.").format(rfq_name), frappe.PermissionError
		)

	rfq = frappe.get_doc("Request for Quotation", rfq_name)
	if rfq.docstatus != 1:
		frappe.throw(_("Request for Quotation {0} is not open.").format(rfq_name))
	if rfq.status == "Expired" or (
		rfq.get("custom_valid_till") and str(rfq.get("custom_valid_till")) < nowdate()
	):
		frappe.throw(
			_("Request for Quotation {0} has expired. Quotation submission is closed.").format(rfq_name)
		)

	_validate_pdf_attachment(technical_proposal, _("Technical Proposal"))
	_validate_pdf_attachment(commercial_proposal, _("Commercial Proposal"))

	if isinstance(items, str):
		items = json.loads(items)
	if not items:
		frappe.throw(_("Please enter at least one item rate."))

	rfq_item_map = {row.name: row for row in rfq.items}
	sq = frappe.new_doc("Supplier Quotation")
	sq.supplier = supplier_name
	sq.company = rfq.company
	sq.transaction_date = nowdate()
	if valid_till:
		sq.valid_till = valid_till
	if quotation_number:
		sq.quotation_number = quotation_number
	if terms:
		sq.terms = terms
	elif rfq.get("terms"):
		sq.terms = rfq.get("terms")
	if rfq.get("tc_name") and frappe.get_meta("Supplier Quotation").has_field("tc_name"):
		sq.tc_name = rfq.get("tc_name")
	if rfq.get("custom_payment_terms_template") and frappe.get_meta("Supplier Quotation").has_field(
		"payment_terms_template"
	):
		sq.payment_terms_template = rfq.get("custom_payment_terms_template")
	if frappe.get_meta("Supplier Quotation").has_field("custom_commercial_proposal"):
		sq.custom_commercial_proposal = commercial_proposal

	for item_row in items:
		rfq_item = rfq_item_map.get(item_row.get("rfq_item_name"))
		if not rfq_item:
			continue
		rate = flt(item_row.get("rate"))
		if rate < 0:
			frappe.throw(_("Rate cannot be negative for {0}.").format(rfq_item.item_code))
		sq.append(
			"items",
			{
				"item_code": rfq_item.item_code,
				"item_name": rfq_item.item_name,
				"description": rfq_item.description,
				"qty": flt(item_row.get("qty") or rfq_item.qty),
				"uom": rfq_item.uom,
				"warehouse": rfq_item.warehouse,
				"rate": rate,
				"request_for_quotation": rfq.name,
				"request_for_quotation_item": rfq_item.name,
				"material_request": rfq_item.material_request,
				"material_request_item": rfq_item.material_request_item,
			},
		)

	if not sq.items:
		frappe.throw(_("No valid RFQ items were provided."))

	sq.owner = rfq.owner
	sq.workflow_state = "Draft"
	te_name = None
	current_user = frappe.session.user
	try:
		frappe.set_user("Administrator")
		sq.insert(ignore_permissions=True)

		if technical_proposal or technical_notes:
			te = frappe.new_doc("Technical Evaluation")
			te.supplier_quotation = sq.name
			te.request_for_quotation = rfq.name
			te.company = rfq.company
			te.buyer = rfq.owner
			te.technical_proposal = technical_proposal or ""
			te.technical_notes = technical_notes or ""
			te.flags.ignore_validate = True
			te.insert(ignore_permissions=True)
			te_name = te.name

			sq_updates = {"custom_technical_evaluation": te.name}
			if frappe.get_meta("Supplier Quotation").has_field("workflow_state"):
				sq_updates["workflow_state"] = _awaiting_evaluator_state()
			frappe.db.set_value("Supplier Quotation", sq.name, sq_updates)
	finally:
		frappe.set_user(current_user)

	return {
		"commercial_proposal": sq.name,
		"technical_evaluation": te_name,
	}


def _notify_procurement_onboarding_submission(supplier_doc) -> None:
	"""Notify Purchase Manager / Purchase Master Manager when a Supplier submits onboarding."""
	users = frappe.db.sql(
		"""
		SELECT DISTINCT u.name
		FROM `tabUser` u
		INNER JOIN `tabHas Role` hr ON hr.parent = u.name AND hr.parenttype = 'User'
		WHERE u.enabled = 1
		  AND u.name NOT IN ('Administrator', 'Guest')
		  AND hr.role IN ('Purchase Manager', 'Purchase Master Manager')
		""",
		pluck=True,
	)
	for user in users:
		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"for_user": user,
				"type": "Alert",
				"document_type": "Supplier",
				"document_name": supplier_doc.name,
				"subject": _("Supplier {0} onboarding is Awaiting Confirmation").format(
					supplier_doc.supplier_name
				),
			}
		).insert(ignore_permissions=True)


@frappe.whitelist()
def update_supplier_onboarding(
	tax_id: str | None = None,
	cr_no: str | None = None,
	custom_supplier_name_ar: str | None = None,
	country: str | None = None,
	tax_withholding_category: str | None = None,
	website: str | None = None,
	address_line1: str | None = None,
	address_line2: str | None = None,
	city: str | None = None,
	county: str | None = None,
	state: str | None = None,
	pincode: str | None = None,
	phone: str | None = None,
	bank_name: str | None = None,
	bank_account_no: str | None = None,
	iban: str | None = None,
	documents=None,
) -> dict:
	"""Update Supplier VAT/CR, standard National Address, Bank Account, and Onboarding Documents."""
	supplier_name = _get_portal_supplier()
	prev_user = frappe.session.user
	prev_partial = frappe.flags.get("in_portal_partial_save")
	if country is None and tax_withholding_category is None:
		frappe.flags.in_portal_partial_save = True
	try:
		frappe.set_user("Administrator")
		supplier_doc = frappe.get_doc("Supplier", supplier_name)
		cr_fieldname = _get_cr_fieldname()

		if documents:
			if isinstance(documents, str):
				documents = json.loads(documents)
			existing_uploads = {}
			if supplier_doc.get("custom_onboarding_uploads"):
				try:
					existing_uploads = json.loads(supplier_doc.custom_onboarding_uploads) or {}
				except Exception:
					existing_uploads = {}
			for d in documents or []:
				doc_name = (d.get("document_name") or "").strip()
				att = (d.get("attachment") or "").strip()
				if doc_name:
					existing_uploads[doc_name] = att
					if att:
						file_name = frappe.db.get_value("File", {"file_url": att}, "name")
						if file_name:
							frappe.db.set_value(
								"File",
								file_name,
								{"attached_to_doctype": "Supplier", "attached_to_name": supplier_name},
								update_modified=False,
							)
			if frappe.get_meta("Supplier").has_field("custom_onboarding_uploads"):
				supplier_doc.custom_onboarding_uploads = json.dumps(existing_uploads)

		if tax_id is not None:
			supplier_doc.tax_id = tax_id.strip()
		if cr_fieldname and cr_no is not None:
			supplier_doc.set(cr_fieldname, cr_no.strip())
		if custom_supplier_name_ar is not None and supplier_doc.meta.has_field("custom_supplier_name_ar"):
			supplier_doc.custom_supplier_name_ar = custom_supplier_name_ar.strip()
		if country:
			supplier_doc.country = country
		if tax_withholding_category is not None:
			supplier_doc.tax_withholding_category = tax_withholding_category.strip() or None
		if website is not None:
			supplier_doc.website = website.strip()

		# Standard Address (ZATCA National Address)
		if any(v for v in (address_line1, address_line2, city, county, pincode, phone)):
			existing_addr = _get_primary_address(supplier_name)
			if existing_addr.get("name"):
				addr_doc = frappe.get_doc("Address", existing_addr["name"])
			else:
				addr_doc = frappe.new_doc("Address")
				addr_doc.address_title = supplier_doc.supplier_name
				addr_doc.address_type = "Billing"
				addr_doc.is_primary_address = 1
				addr_doc.append("links", {"link_doctype": "Supplier", "link_name": supplier_name})

			addr_doc.address_line1 = (address_line1 or addr_doc.address_line1 or "").strip()
			addr_doc.address_line2 = (address_line2 or addr_doc.address_line2 or "").strip()
			addr_doc.city = (city or addr_doc.city or "").strip()
			if hasattr(addr_doc, "county"):
				addr_doc.county = (county or addr_doc.county or "").strip()
			addr_doc.state = (state or addr_doc.state or "").strip()
			addr_doc.pincode = (pincode or addr_doc.pincode or "").strip()
			addr_doc.country = country or supplier_doc.country or addr_doc.country or "Saudi Arabia"
			addr_doc.phone = (phone or addr_doc.phone or "").strip()
			addr_doc.save(ignore_permissions=True)
			supplier_doc.supplier_primary_address = addr_doc.name

		# Standard Bank Account
		if bank_name or bank_account_no or iban:
			bank_name_clean = (bank_name or "").strip()
			if bank_name_clean and not frappe.db.exists("Bank", bank_name_clean):
				frappe.get_doc({"doctype": "Bank", "bank_name": bank_name_clean}).insert(
					ignore_permissions=True
				)

			existing_ba = _get_default_bank_account(supplier_name)
			if existing_ba.get("name"):
				ba_doc = frappe.get_doc("Bank Account", existing_ba["name"])
			else:
				ba_doc = frappe.new_doc("Bank Account")
				ba_doc.account_name = f"{supplier_doc.supplier_name} - Primary"
				ba_doc.party_type = "Supplier"
				ba_doc.party = supplier_name
				ba_doc.is_default = 1

			if bank_name_clean:
				ba_doc.bank = bank_name_clean
			if bank_account_no is not None:
				ba_doc.bank_account_no = bank_account_no.strip()
			if iban is not None:
				ba_doc.iban = iban.strip()
			ba_doc.save(ignore_permissions=True)
			supplier_doc.default_bank_account = ba_doc.name

		address = _get_primary_address(supplier_name)
		bank_account = _get_default_bank_account(supplier_name)
		onboarding = _compute_onboarding_progress(supplier_doc, cr_fieldname, address, bank_account)
		prev_status = supplier_doc.get("workflow_state")
		if onboarding["status"] != "Approved":
			supplier_doc.disabled = 1
		supplier_doc.flags.from_onboarding_portal = True
		supplier_doc.save(ignore_permissions=True)
		if frappe.get_meta("Supplier").has_field("workflow_state"):
			frappe.db.set_value(
				"Supplier",
				supplier_name,
				{
					"workflow_state": onboarding["status"],
					"disabled": 1 if onboarding["status"] != "Approved" else 0,
				},
				update_modified=False,
			)
		if onboarding["status"] == "Awaiting Confirmation" and prev_status != "Awaiting Confirmation":
			_notify_procurement_onboarding_submission(supplier_doc)
	finally:
		frappe.flags.in_portal_partial_save = prev_partial
		frappe.set_user(prev_user)

	return {"onboarding": onboarding, "bank_account": bank_account}


ACTIVATION_OVERRIDE_ROLES = {"System Manager", "Purchase Manager", "Purchase Master Manager"}


def validate_supplier_onboarding_status(doc, method=None):
	"""Default Onboarding Template, keep Suppliers disabled until Procurement approves via Workflow."""
	if not frappe.db.exists("DocType", "Supplier Onboarding Template"):
		return

	if not doc.get("custom_onboarding_template"):
		default_tpl = frappe.db.get_value("Supplier Onboarding Template", {"is_default": 1}, "name")
		if default_tpl:
			doc.custom_onboarding_template = default_tpl

	if method == "before_insert":
		if (doc.get("workflow_state") or "Pending") != "Approved":
			doc.disabled = 1
		return

	country = (doc.get("country") or "").strip()
	is_enabling = not doc.get("disabled") or (doc.get("workflow_state") or "") == "Approved"
	if is_enabling and country and country != "Saudi Arabia" and not doc.get("tax_withholding_category"):
		frappe.throw(
			_(
				"Tax Withholding Category is mandatory before enabling a non-Saudi supplier "
				"(select 'Withholding Not Applicable' if exempt)."
			)
		)
	if (
		is_enabling
		and country == "Saudi Arabia"
		and (doc.get("supplier_type") or "") == "Company"
		and not doc.get("tax_id")
	):
		frappe.throw(_("VAT No (Tax ID) is mandatory before enabling a Saudi Company supplier."))

	if getattr(doc.flags, "from_onboarding_portal", False):
		return

	user = frappe.session.user
	can_override = (
		not user or user == "Administrator" or bool(set(frappe.get_roles(user)) & ACTIVATION_OVERRIDE_ROLES)
	)

	current_status = (doc.get("workflow_state") or "Pending").strip()
	if current_status == "Approved":
		if doc.has_value_changed("workflow_state") and not can_override:
			frappe.throw(
				_("Only Procurement (Purchase Manager / Purchase Master Manager) can approve a Supplier."),
				frappe.PermissionError,
			)
		doc.disabled = 0
		return

	if not cint(doc.disabled) and not can_override:
		frappe.throw(
			_("Supplier remains disabled until approved by Procurement."),
			frappe.PermissionError,
		)
	if current_status != "Approved":
		doc.disabled = 1


@frappe.whitelist()
def invite_supplier_to_portal(
	supplier: str,
	email: str,
	first_name: str | None = None,
	send_welcome_email: int = 1,
) -> dict:
	"""Create a Website User with Supplier role only and link them to Supplier Portal Users & Contact."""
	caller = frappe.session.user
	if caller != "Administrator" and not (set(frappe.get_roles(caller)) & INVITE_ALLOWED_ROLES):
		frappe.throw(
			_("Only Buyers, Purchase Managers, or System Managers can invite Suppliers."),
			frappe.PermissionError,
		)

	email = (email or "").strip().lower()
	if not email or "@" not in email:
		frappe.throw(_("Please enter a valid email address."))

	supplier_doc = frappe.get_doc("Supplier", supplier)

	if frappe.db.exists("User", email):
		user_doc = frappe.get_doc("User", email)
		if "Supplier" not in [r.role for r in user_doc.roles]:
			user_doc.append("roles", {"role": "Supplier"})
			user_doc.save(ignore_permissions=True)
	else:
		user_doc = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": (first_name or supplier_doc.supplier_name or email.split("@")[0]).strip(),
				"enabled": 1,
				"user_type": "Website User",
				"send_welcome_email": cint(send_welcome_email),
				"roles": [{"role": "Supplier"}],
			}
		)
		user_doc.insert(ignore_permissions=True)

	# Link in Supplier.portal_users
	if not any(row.user == email for row in (supplier_doc.portal_users or [])):
		supplier_doc.append("portal_users", {"user": email})
		supplier_doc.save(ignore_permissions=True)

	# Ensure Contact with Dynamic Link exists for standard ERPNext portal resolution
	contact_name = frappe.db.get_value("Contact", {"email_id": email}, "name") or frappe.db.get_value(
		"Contact", {"user": email}, "name"
	)
	if contact_name:
		contact = frappe.get_doc("Contact", contact_name)
		if not contact.user:
			contact.user = email
		if not any(l.link_doctype == "Supplier" and l.link_name == supplier_doc.name for l in contact.links):
			contact.append("links", {"link_doctype": "Supplier", "link_name": supplier_doc.name})
		contact.save(ignore_permissions=True)
	else:
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": (first_name or supplier_doc.supplier_name).strip(),
				"user": email,
				"email_ids": [{"email_id": email, "is_primary": 1}],
				"links": [{"link_doctype": "Supplier", "link_name": supplier_doc.name}],
			}
		)
		contact.insert(ignore_permissions=True)

	return {"user": email, "supplier": supplier_doc.name}


def get_supplier_home_page(user: str | None = None) -> str | None:
	"""Redirect Website Users with Supplier role to /portal on login."""
	user = user or frappe.session.user
	if user and user not in ("Guest", "Administrator"):
		roles = set(frappe.get_roles(user))
		if "Supplier" in roles and "System Manager" not in roles:
			return "portal"
	return None


@frappe.whitelist()
def get_commercial_proposal_details(name: str) -> dict:
	"""Return item-level and technical details of a Supplier Quotation (Proposal) owned by the Supplier."""
	supplier_name = _get_portal_supplier()
	sq = frappe.get_doc("Supplier Quotation", name)
	if sq.supplier != supplier_name:
		frappe.throw(_("Not permitted to view Proposal {0}.").format(name), frappe.PermissionError)

	te = None
	te_meta = (
		frappe.get_meta("Technical Evaluation")
		if frappe.db.exists("DocType", "Technical Evaluation")
		else None
	)
	if te_meta and sq.get("custom_technical_evaluation"):
		te_fields = ["name", "docstatus", "technical_proposal", "technical_notes"]
		if te_meta.has_field("workflow_state"):
			te_fields.append("workflow_state")
		te = frappe.db.get_value(
			"Technical Evaluation",
			sq.custom_technical_evaluation,
			te_fields,
			as_dict=True,
		)

	display_stage = _portal_proposal_stage(sq.get("workflow_state"), sq.status)
	can_edit = False
	can_edit_technical = False

	return {
		"name": sq.name,
		"transaction_date": str(sq.transaction_date or ""),
		"valid_till": str(sq.valid_till or ""),
		"quotation_number": sq.quotation_number or "",
		"currency": sq.currency or "SAR",
		"grand_total": flt(sq.grand_total),
		"docstatus": sq.docstatus,
		"display_stage": display_stage,
		"supplier_updated": False,
		"can_edit": can_edit,
		"can_edit_technical": can_edit_technical,
		"terms": sq.terms or "",
		"technical_evaluation": te.name if te else "",
		"technical_proposal": (te.technical_proposal or "") if te else "",
		"technical_notes": (te.technical_notes or "") if te else "",
		"technical_status": (te.get("workflow_state") or "") if te else "",
		"items": [
			{
				"name": row.name,
				"item_code": row.item_code,
				"item_name": row.item_name,
				"qty": row.qty,
				"uom": row.uom,
				"rate": flt(row.rate),
				"amount": flt(row.amount),
			}
			for row in sq.items
		],
	}


@frappe.whitelist()
def update_commercial_proposal(
	name: str,
	items,
	valid_till: str | None = None,
	quotation_number: str | None = None,
	terms: str | None = None,
	technical_proposal: str | None = None,
	technical_notes: str | None = None,
) -> dict:
	"""Allow Supplier to update Proposal rates/dates/terms/technical details once while editable."""
	supplier_name = _get_portal_supplier()
	sq = frappe.get_doc("Supplier Quotation", name)
	if sq.supplier != supplier_name:
		frappe.throw(_("Not permitted to update Proposal {0}.").format(name), frappe.PermissionError)
	frappe.throw(_("Submitted Proposals cannot be edited from the Supplier Portal."))

	if isinstance(items, str):
		items = json.loads(items)

	rate_map = {
		row.get("item_name_row"): flt(row.get("rate")) for row in (items or []) if row.get("item_name_row")
	}
	for row in sq.items:
		if row.name in rate_map:
			if rate_map[row.name] < 0:
				frappe.throw(_("Rate cannot be negative for {0}.").format(row.item_code))
			row.rate = rate_map[row.name]

	if valid_till is not None:
		sq.valid_till = valid_till or None
	if quotation_number is not None:
		sq.quotation_number = quotation_number.strip()
	if terms is not None:
		sq.terms = terms

	current_user = frappe.session.user
	try:
		frappe.set_user("Administrator")
		sq.save(ignore_permissions=True)

		te_name = sq.get("custom_technical_evaluation")
		te_meta_obj = (
			frappe.get_meta("Technical Evaluation")
			if frappe.db.exists("DocType", "Technical Evaluation")
			else None
		)
		if te_name and te_meta_obj and (technical_proposal is not None or technical_notes is not None):
			te_fields = ["docstatus"]
			if te_meta_obj.has_field("workflow_state"):
				te_fields.append("workflow_state")
			te_meta = frappe.db.get_value(
				"Technical Evaluation",
				te_name,
				te_fields,
				as_dict=True,
			)
			if (
				te_meta
				and te_meta.docstatus == 0
				and (te_meta.get("workflow_state") or "") not in ("Approved", "Rejected")
			):
				te_updates = {}
				if technical_proposal is not None:
					te_updates["technical_proposal"] = technical_proposal or ""
				if technical_notes is not None:
					te_updates["technical_notes"] = technical_notes or ""
				if te_updates:
					frappe.db.set_value("Technical Evaluation", te_name, te_updates)
		elif not te_name and (technical_proposal or technical_notes):
			rfq_name = next((r.request_for_quotation for r in sq.items if r.request_for_quotation), None)
			te = frappe.new_doc("Technical Evaluation")
			te.supplier_quotation = sq.name
			te.request_for_quotation = rfq_name
			te.company = sq.company
			te.buyer = sq.owner
			te.technical_proposal = technical_proposal or ""
			te.technical_notes = technical_notes or ""
			te.flags.ignore_validate = True
			te.insert(ignore_permissions=True)
			sq_updates = {"custom_technical_evaluation": te.name}
			if frappe.get_meta("Supplier Quotation").has_field("workflow_state"):
				sq_updates["workflow_state"] = _awaiting_evaluator_state()
			frappe.db.set_value("Supplier Quotation", sq.name, sq_updates)
	finally:
		frappe.set_user(current_user)
	return {"name": sq.name, "grand_total": flt(sq.grand_total)}


@frappe.whitelist()
def get_purchase_order_details(name: str) -> dict:
	"""Return item-level details of a Purchase Order belonging to the Supplier."""
	supplier_name = _get_portal_supplier()
	po = frappe.get_doc("Purchase Order", name)
	if po.supplier != supplier_name:
		frappe.throw(_("Not permitted to view Purchase Order {0}.").format(name), frappe.PermissionError)

	return {
		"name": po.name,
		"company": po.company,
		"transaction_date": str(po.transaction_date or ""),
		"schedule_date": str(po.schedule_date or ""),
		"currency": po.currency or "SAR",
		"grand_total": flt(po.grand_total),
		"status": po.status,
		"per_received": flt(po.per_received),
		"per_billed": flt(po.per_billed),
		"terms": po.terms or "",
		"items": [
			{
				"item_code": row.item_code,
				"item_name": row.item_name,
				"qty": row.qty,
				"uom": row.uom,
				"rate": flt(row.rate),
				"amount": flt(row.amount),
			}
			for row in po.items
		],
	}


@frappe.whitelist()
def create_purchase_invoice_from_po(
	purchase_order: str,
	bill_no: str,
	bill_date: str,
	items=None,
	attachments=None,
) -> dict:
	"""Create a Draft Purchase Invoice from a Purchase Order for the portal Supplier with partial qty and PDF."""
	supplier_name = _get_portal_supplier()
	if not (bill_no or "").strip():
		frappe.throw(_("Supplier Invoice No is mandatory."))
	if not (bill_date or "").strip():
		frappe.throw(_("Supplier Invoice Date is mandatory."))

	po = frappe.get_doc("Purchase Order", purchase_order)
	if po.supplier != supplier_name:
		frappe.throw(_("Not permitted to create invoice for Purchase Order {0}.").format(purchase_order))
	if po.docstatus != 1:
		frappe.throw(_("Purchase Order {0} is not submitted.").format(purchase_order))
	if flt(po.per_billed) >= 100 or po.status in ("Closed", "Cancelled", "Completed", "On Hold"):
		frappe.throw(_("Purchase Order {0} is already billed, closed, or on hold.").format(purchase_order))

	if isinstance(attachments, str):
		attachments = json.loads(attachments)
	file_urls = [u.strip() for u in (attachments or []) if isinstance(u, str) and u.strip()]
	if not file_urls:
		frappe.throw(_("Please attach the Purchase Invoice PDF before submitting."))

	if isinstance(items, str):
		items = json.loads(items)
	qty_by_po_detail: dict[str, float] = {}
	if items is not None:
		for entry in items or []:
			po_detail = (entry.get("po_detail") or "").strip()
			qty = flt(entry.get("qty"))
			if po_detail and qty > 0:
				qty_by_po_detail[po_detail] = qty
		if not qty_by_po_detail:
			frappe.throw(_("Please keep at least one item with a positive quantity."))

	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_invoice

	prev_user = frappe.session.user
	try:
		frappe.set_user("Administrator")
		pi = make_purchase_invoice(purchase_order)
		if items is not None:
			filtered_items = []
			for row in pi.items or []:
				if row.po_detail in qty_by_po_detail:
					new_qty = qty_by_po_detail[row.po_detail]
					if new_qty > flt(row.qty) + 1e-6:
						frappe.throw(
							_("Quantity for {0} cannot exceed remaining PO quantity ({1}).").format(
								row.item_code, row.qty
							)
						)
					row.qty = new_qty
					row.amount = flt(row.qty * flt(row.rate), 2)
					filtered_items.append(row)
			if not filtered_items:
				frappe.throw(_("No valid Purchase Order items selected."))
			pi.set("items", filtered_items)
			pi.run_method("calculate_taxes_and_totals")

		pi.bill_no = bill_no.strip()
		pi.bill_date = bill_date.strip()
		pi.docstatus = 0
		if pi.meta.has_field("workflow_state"):
			pi.workflow_state = "Draft"
		if pi.meta.has_field("custom_attach"):
			pi.custom_attach = file_urls[0]
		pi.flags.ignore_permissions = True
		pi.insert(ignore_permissions=True)

		for f_url in file_urls:
			file_name = frappe.db.get_value("File", {"file_url": f_url}, "name")
			if file_name:
				frappe.db.set_value(
					"File",
					file_name,
					{"attached_to_doctype": "Purchase Invoice", "attached_to_name": pi.name},
					update_modified=False,
				)
	finally:
		frappe.set_user(prev_user)

	return {"name": pi.name, "grand_total": flt(pi.grand_total)}


@frappe.whitelist()
def update_purchase_invoice_from_portal(
	purchase_invoice: str,
	bill_no: str,
	bill_date: str,
	items=None,
	attachments=None,
) -> dict:
	"""Update a portal-created Purchase Invoice only while docstatus == 0 and workflow_state == 'Draft'."""
	supplier_name = _get_portal_supplier()
	if not (bill_no or "").strip():
		frappe.throw(_("Supplier Invoice No is mandatory."))
	if not (bill_date or "").strip():
		frappe.throw(_("Supplier Invoice Date is mandatory."))

	pi = frappe.get_doc("Purchase Invoice", purchase_invoice)
	if pi.supplier != supplier_name:
		frappe.throw(_("Not permitted to edit Purchase Invoice {0}.").format(purchase_invoice))
	wf_state = (pi.get("workflow_state") or "Draft").strip()
	if pi.docstatus != 0 or wf_state != "Draft":
		frappe.throw(
			_("Purchase Invoice {0} is in '{1}' stage and cannot be modified.").format(
				purchase_invoice, wf_state
			)
		)

	if isinstance(attachments, str):
		attachments = json.loads(attachments)
	file_urls = [u.strip() for u in (attachments or []) if isinstance(u, str) and u.strip()]

	if isinstance(items, str):
		items = json.loads(items)

	prev_user = frappe.session.user
	try:
		frappe.set_user("Administrator")
		if items is not None:
			qty_by_key: dict[str, float] = {}
			for entry in items or []:
				key = (entry.get("pi_detail") or entry.get("po_detail") or "").strip()
				qty = flt(entry.get("qty"))
				if key and qty > 0:
					qty_by_key[key] = qty
			if not qty_by_key:
				frappe.throw(_("Please keep at least one item with a positive quantity."))

			kept = []
			for row in pi.items or []:
				key = row.name if row.name in qty_by_key else row.po_detail
				if key in qty_by_key:
					new_qty = qty_by_key[key]
					if row.po_detail:
						po_qty = flt(frappe.db.get_value("Purchase Order Item", row.po_detail, "qty"))
						if po_qty and new_qty > po_qty + 1e-6:
							frappe.throw(
								_("Quantity for {0} cannot exceed PO quantity ({1}).").format(
									row.item_code, po_qty
								)
							)
					row.qty = new_qty
					row.amount = flt(row.qty * flt(row.rate), 2)
					kept.append(row)
			if not kept:
				frappe.throw(_("No valid items selected."))
			pi.set("items", kept)
			pi.run_method("calculate_taxes_and_totals")

		pi.bill_no = bill_no.strip()
		pi.bill_date = bill_date.strip()
		if file_urls and pi.meta.has_field("custom_attach"):
			pi.custom_attach = file_urls[0]
		pi.flags.ignore_permissions = True
		pi.save(ignore_permissions=True)

		for f_url in file_urls:
			file_name = frappe.db.get_value("File", {"file_url": f_url}, "name")
			if file_name:
				frappe.db.set_value(
					"File",
					file_name,
					{"attached_to_doctype": "Purchase Invoice", "attached_to_name": pi.name},
					update_modified=False,
				)
	finally:
		frappe.set_user(prev_user)

	return {"name": pi.name, "grand_total": flt(pi.grand_total)}
