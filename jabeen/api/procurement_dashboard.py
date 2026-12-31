"""APIs for the Procurement Hub Desk Page (Purchase Request, Technical Evaluation, Commercial Proposals, Awarding)."""

import json

import frappe
from frappe import _
from frappe.model.workflow import apply_workflow, get_transitions
from frappe.utils import cint, flt, now_datetime

from jabeen.services.procurement_manager import (
	PROCUREMENT_FULL_ACCESS_ROLES,
	_parse_user_list,
	get_assigned_users_for_evaluation,
)


def _get_user_role_scope(user: str | None = None) -> dict:
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user)) if user else set()
	is_full_access = user == "Administrator" or bool(roles & PROCUREMENT_FULL_ACCESS_ROLES)
	is_tech_evaluator_only = (
		not is_full_access
		and "Technical Evaluator" in roles
		and not (roles & {"Buyer", "Direct Manager", "Section Head", "CEO", "Commercial Evaluator"})
	)
	is_ceo_only = not is_full_access and "CEO" in roles
	is_commercial_only = (
		not is_full_access and "Commercial Evaluator" in roles and not (roles & {"Buyer", "CEO"})
	)
	is_buyer_only = not is_full_access and "Buyer" in roles and not is_ceo_only

	if is_tech_evaluator_only:
		visible_tabs = ["te"]
	elif is_commercial_only:
		visible_tabs = ["commercial"]
	elif is_ceo_only:
		visible_tabs = ["awarding"]
	else:
		visible_tabs = ["pr", "te", "commercial", "awarding"]

	return {
		"is_full_access": is_full_access,
		"is_tech_evaluator_only": is_tech_evaluator_only,
		"is_buyer_only": is_buyer_only,
		"is_commercial_only": is_commercial_only,
		"is_ceo_only": is_ceo_only,
		"visible_tabs": visible_tabs,
	}


def _is_tech_evaluator_only(user: str | None = None) -> bool:
	return _get_user_role_scope(user)["is_tech_evaluator_only"]


def _get_po_transitions(po_doc) -> list[dict]:
	try:
		transitions = get_transitions(po_doc)
	except Exception:
		return []
	return [
		{"action": t.get("action"), "next_state": t.get("next_state")} for t in transitions if t.get("action")
	]


def _user_profile_map(users: set[str]) -> dict[str, dict]:
	if not users:
		return {}
	rows = frappe.get_all(
		"User",
		filters={"name": ["in", list(users)]},
		fields=["name", "full_name", "user_image"],
	)
	return {r.name: {"full_name": r.full_name or r.name, "user_image": r.user_image or ""} for r in rows}


def _user_full_name_map(users: set[str]) -> dict[str, str]:
	return {k: v["full_name"] for k, v in _user_profile_map(users).items()}


def _compute_pr_stage(
	pr_doc: dict,
	rfq_count: int,
	tes: list[dict],
	sqs: list[dict],
	pos: list[dict],
) -> str:
	if pr_doc.get("docstatus") == 0:
		return pr_doc.get("workflow_state") or "Draft"
	if any(po.get("docstatus") == 1 or po.get("workflow_state") == "Approved" for po in pos):
		return "Completed"
	if pos:
		return "PO Issued"
	if any(sq.get("workflow_state") == "Approved" or sq.get("docstatus") == 1 for sq in sqs):
		return "Awarded"
	if any(sq.get("workflow_state") == "Awaiting CEO Approval" for sq in sqs):
		return "Awaiting CEO Approval"
	if any(
		sq.get("workflow_state") in ("Awaiting Commercial Assignment", "Awaiting Commercial Committee")
		for sq in sqs
	):
		return "Commercial Committee"
	if sqs or tes:
		if any(te.get("workflow_state") in ("Draft", "Awaiting Evaluation", "") for te in tes):
			return "Technical Evaluation"
		return "Commercial Proposal"
	if rfq_count > 0:
		return "Pending under RFQ"
	return "New"


@frappe.whitelist()
def get_buyer_users(search: str | None = None) -> list[dict]:
	"""Return enabled System Users who hold the Buyer role."""
	return _get_users_by_role("Buyer", search)


@frappe.whitelist()
def get_technical_evaluator_users(search: str | None = None) -> list[dict]:
	"""Return enabled System Users who hold the Technical Evaluator role."""
	return _get_users_by_role("Technical Evaluator", search)


@frappe.whitelist()
def get_commercial_evaluator_users(search: str | None = None) -> list[dict]:
	"""Return enabled System Users who hold the Commercial Evaluator role."""
	return _get_users_by_role("Commercial Evaluator", search)


def _get_users_by_role(role: str, search: str | None = None) -> list[dict]:
	user_names = frappe.get_all(
		"Has Role",
		filters={"role": role, "parenttype": "User"},
		pluck="parent",
	)
	if not user_names:
		return []
	filters = {"name": ["in", list(set(user_names))], "enabled": 1, "user_type": "System User"}
	or_filters = None
	if (search or "").strip():
		q = f"%{search.strip()}%"
		or_filters = [["name", "like", q], ["full_name", "like", q]]
	users = frappe.get_all(
		"User",
		filters=filters,
		or_filters=or_filters,
		fields=["name", "full_name"],
		order_by="full_name asc",
		limit_page_length=50,
	)
	return [{"value": u.name, "description": u.full_name or u.name} for u in users]


@frappe.whitelist()
def get_procurement_dashboard_summary(
	search: str | None = None,
	company: str | None = None,
	request_type: str | None = None,
	status_filter: str | None = None,
) -> dict:
	"""Return Level-1 lists and KPIs for Purchase Request, Technical Evaluation, Commercial Proposals, and Awarding."""
	user = frappe.session.user
	scope = _get_user_role_scope(user)
	tech_only = scope["is_tech_evaluator_only"]

	pr_filters = {"material_request_type": "Purchase", "docstatus": 1, "workflow_state": "Approved"}
	if company:
		pr_filters["company"] = company
	if request_type:
		pr_filters["jabeen_request_type"] = request_type

	prs = frappe.get_list(
		"Material Request",
		filters=pr_filters,
		fields=[
			"name",
			"company",
			"department",
			"jabeen_request_type",
			"schedule_date",
			"transaction_date",
			"owner",
			"_assign",
			"per_ordered",
			"workflow_state",
			"docstatus",
		],
		order_by="modified desc",
		limit_page_length=200,
	)

	if scope["is_buyer_only"]:
		prs = [p for p in prs if user in (frappe.parse_json(p.get("_assign") or "[]") or [])]

	pr_names = [p.name for p in prs]
	rfq_by_pr: dict[str, list[str]] = {}
	te_by_pr: dict[str, list[dict]] = {}
	sq_by_pr: dict[str, list[dict]] = {}
	po_by_pr: dict[str, list[dict]] = {}

	te_eval_users_by_te: dict[str, list[str]] = {}
	comm_eval_users_by_sq: dict[str, list[str]] = {}
	all_users: set[str] = set()

	if pr_names:
		for r in frappe.get_all(
			"Request for Quotation",
			filters={"custom_purchase_request": ["in", pr_names], "docstatus": ["<", 2]},
			fields=["name", "custom_purchase_request", "status"],
		):
			rfq_by_pr.setdefault(r.custom_purchase_request, []).append(r.name)

		te_rows = frappe.get_all(
			"Technical Evaluation",
			filters={"purchase_request": ["in", pr_names], "docstatus": ["<", 2]},
			fields=[
				"name",
				"purchase_request",
				"supplier",
				"supplier_name",
				"workflow_state",
				"evaluator_group",
			],
		)
		te_names = [t.name for t in te_rows]
		assigned_by_te: dict[str, list[str]] = {}
		if te_names:
			for row in frappe.get_all(
				"Evaluation Assigned User",
				filters={"parent": ["in", te_names], "parenttype": "Technical Evaluation"},
				fields=["parent", "user"],
			):
				assigned_by_te.setdefault(row.parent, []).append(row.user)

		for t in te_rows:
			t_users = assigned_by_te.get(t.name, [])
			allowed_users = get_assigned_users_for_evaluation(
				t.evaluator_group, [{"user": u} for u in t_users]
			)
			te_eval_users_by_te[t.name] = allowed_users
			if tech_only and user not in allowed_users:
				continue
			all_users.update(allowed_users)
			te_by_pr.setdefault(t.purchase_request, []).append(t)

		if not tech_only:
			sq_rows = frappe.get_all(
				"Supplier Quotation",
				filters={"custom_purchase_request": ["in", pr_names], "docstatus": ["<", 2]},
				fields=[
					"name",
					"custom_purchase_request",
					"supplier",
					"supplier_name",
					"net_total",
					"grand_total",
					"currency",
					"custom_supplier_priority",
					"custom_technical_evaluation",
					"custom_commercial_group",
					"workflow_state",
					"docstatus",
				],
				order_by="net_total asc",
			)
			comm_users_by_sq: dict[str, list[str]] = {}
			if sq_rows:
				for row in frappe.get_all(
					"Evaluation Assigned User",
					filters={
						"parent": ["in", [s.name for s in sq_rows]],
						"parenttype": "Supplier Quotation",
					},
					fields=["parent", "user"],
				):
					comm_users_by_sq.setdefault(row.parent, []).append(row.user)

			for sq in sq_rows:
				allowed_comm = get_assigned_users_for_evaluation(
					sq.custom_commercial_group,
					[{"user": u} for u in comm_users_by_sq.get(sq.name, [])],
				)
				comm_eval_users_by_sq[sq.name] = allowed_comm
				if scope["is_commercial_only"] and user not in allowed_comm:
					continue
				all_users.update(allowed_comm)
				sq_by_pr.setdefault(sq.custom_purchase_request, []).append(sq)

		for po in frappe.get_all(
			"Purchase Order",
			filters={"custom_purchase_request": ["in", pr_names], "docstatus": ["<", 2]},
			fields=[
				"name",
				"custom_purchase_request",
				"supplier",
				"supplier_name",
				"custom_po_type",
				"custom_end_user",
				"grand_total",
				"currency",
				"workflow_state",
				"docstatus",
			],
			order_by="modified desc",
		):
			po_by_pr.setdefault(po.custom_purchase_request, []).append(po)

	for p in prs:
		if p.owner:
			all_users.add(p.owner)
		assignees = frappe.parse_json(p.get("_assign") or "[]") or []
		all_users.update(assignees)
	user_profiles = _user_profile_map(all_users)
	user_names = {k: v["full_name"] for k, v in user_profiles.items()}

	selected_statuses: list[str] | None = None
	filter_mode = "pending"
	if status_filter == "__all__":
		filter_mode = "all"
	elif status_filter and status_filter != "__pending__":
		if isinstance(status_filter, str) and status_filter.strip().startswith("["):
			parsed = frappe.parse_json(status_filter)
			if isinstance(parsed, list) and parsed:
				selected_statuses = [str(s) for s in parsed if s]
				filter_mode = "custom"
		elif isinstance(status_filter, list) and status_filter:
			selected_statuses = [str(s) for s in status_filter if s]
			filter_mode = "custom"
		else:
			selected_statuses = [str(status_filter)]
			filter_mode = "custom"

	search_q = (search or "").strip().lower()
	pr_list = []
	te_summary_list = []
	comm_summary_list = []
	award_summary_list = []

	for p in prs:
		assignees = frappe.parse_json(p.get("_assign") or "[]") or []
		buyer_name = ", ".join(user_names.get(u, u) for u in assignees) if assignees else "-"
		requested_by = user_names.get(p.owner, p.owner or "-")
		rfqs = rfq_by_pr.get(p.name, [])
		tes = te_by_pr.get(p.name, [])
		sqs = sq_by_pr.get(p.name, [])
		pos = po_by_pr.get(p.name, [])
		stage_label = _compute_pr_stage(p, len(rfqs), tes, sqs, pos)

		if search_q:
			haystack = " ".join(
				[
					p.name,
					buyer_name,
					requested_by,
					p.department or "",
					stage_label,
					*(t.supplier_name or t.supplier or "" for t in tes),
					*(s.supplier_name or s.supplier or "" for s in sqs),
				]
			).lower()
			if search_q not in haystack:
				continue

		include_pr_row = True
		if filter_mode == "pending" and stage_label == "Completed":
			include_pr_row = False
		elif (
			filter_mode == "custom" and selected_statuses is not None and stage_label not in selected_statuses
		):
			include_pr_row = False

		if include_pr_row and not tech_only and not scope["is_commercial_only"] and not scope["is_ceo_only"]:
			is_approved = p.docstatus == 1 and (p.workflow_state or "") == "Approved"
			per_ordered = flt(p.get("per_ordered"))
			pr_list.append(
				{
					"name": p.name,
					"buyer_name": buyer_name,
					"assignees": [
						{
							"user": u,
							"full_name": user_names.get(u, u),
							"user_image": (user_profiles.get(u) or {}).get("user_image", ""),
						}
						for u in assignees
					],
					"requested_by": requested_by,
					"schedule_date": str(p.schedule_date or ""),
					"transaction_date": str(p.transaction_date or ""),
					"department": p.department or "",
					"jabeen_request_type": p.jabeen_request_type or "",
					"company": p.company,
					"workflow_state": p.workflow_state or "Draft",
					"docstatus": p.docstatus,
					"per_ordered": per_ordered,
					"is_approved": is_approved,
					"can_create_po": is_approved and per_ordered < 100,
					"status_label": stage_label,
					"rfq_count": len(rfqs),
					"te_count": len(tes),
					"sq_count": len(sqs),
					"po_count": len(pos),
				}
			)

		if tes:
			states = [t.workflow_state or "Draft" for t in tes]
			if all(s == "Approved" for s in states):
				te_state = "Approved"
			elif any(s == "Awaiting Evaluation" for s in states):
				te_state = "Awaiting Evaluation"
			elif any(s == "Rejected" for s in states) and not any(s == "Approved" for s in states):
				te_state = "Rejected"
			else:
				te_state = states[0]
			supplier_list = list(dict.fromkeys((t.supplier_name or t.supplier or "-") for t in tes))
			suppliers = ", ".join(supplier_list)
			te_eval_users = list(dict.fromkeys(u for t in tes for u in te_eval_users_by_te.get(t.name, [])))
			te_summary_list.append(
				{
					"pr_id": p.name,
					"te_state": te_state,
					"suppliers": suppliers,
					"supplier_list": supplier_list,
					"evaluator_profiles": [
						{
							"user": u,
							"full_name": user_names.get(u, u),
							"user_image": (user_profiles.get(u) or {}).get("user_image", ""),
						}
						for u in te_eval_users
					],
					"total_te": len(tes),
					"schedule_date": str(p.schedule_date or ""),
				}
			)

		if sqs and not tech_only and not scope["is_ceo_only"]:
			sq_states = [s.workflow_state or "Draft" for s in sqs]
			if any(s == "Approved" for s in sq_states):
				comm_state = "Approved"
			elif any(s == "Awaiting CEO Approval" for s in sq_states):
				comm_state = "Awaiting CEO Approval"
			elif any(s == "Awaiting Commercial Committee" for s in sq_states):
				comm_state = "Awaiting Commercial Committee"
			elif any(s == "Awaiting Commercial Assignment" for s in sq_states):
				comm_state = "Awaiting Commercial Assignment"
			else:
				comm_state = sq_states[0]
			supplier_list = list(dict.fromkeys((s.supplier_name or s.supplier or "-") for s in sqs))
			suppliers = ", ".join(supplier_list)
			comm_eval_users = list(
				dict.fromkeys(u for s in sqs for u in comm_eval_users_by_sq.get(s.name, []))
			)
			lowest_net = min(flt(s.net_total) for s in sqs)
			comm_summary_list.append(
				{
					"pr_id": p.name,
					"comm_state": comm_state,
					"suppliers": suppliers,
					"supplier_list": supplier_list,
					"evaluator_profiles": [
						{
							"user": u,
							"full_name": user_names.get(u, u),
							"user_image": (user_profiles.get(u) or {}).get("user_image", ""),
						}
						for u in comm_eval_users
					],
					"total_sq": len(sqs),
					"lowest_net_total": lowest_net,
					"currency": sqs[0].currency or "SAR",
				}
			)

		if sqs and not tech_only and not scope["is_commercial_only"]:
			if scope["is_ceo_only"]:
				award_candidates = [
					s for s in sqs if s.workflow_state in ("Recommended for Award", "Awaiting CEO Approval")
				]
			else:
				award_candidates = [
					s
					for s in sqs
					if s.workflow_state
					in ("Awarded", "Recommended for Award", "Awaiting CEO Approval", "Approved")
					or s.docstatus == 1
				]
			if award_candidates:
				award_candidates.sort(
					key=lambda s: (
						0
						if s.workflow_state == "Awarded"
						else (
							1
							if s.workflow_state == "Recommended for Award"
							else (2 if s.workflow_state == "Awaiting CEO Approval" else 3)
						),
						cint(s.custom_supplier_priority)
						if str(s.custom_supplier_priority or "").isdigit()
						else 999,
						flt(s.net_total),
					)
				)
				rec = award_candidates[0]
				award_state = (
					"Completed"
					if any(po.get("docstatus") == 1 or po.get("workflow_state") == "Approved" for po in pos)
					else (
						"PO Issued"
						if pos
						else (
							"Awarded"
							if rec.workflow_state == "Awarded"
							else (
								"Recommended for Award"
								if rec.workflow_state in ("Recommended for Award", "Awaiting CEO Approval")
								else "Approved"
							)
						)
					)
				)
				award_summary_list.append(
					{
						"pr_id": p.name,
						"recommended_sq": rec.name,
						"recommended_supplier": rec.supplier_name or rec.supplier,
						"recommended_net_total": flt(rec.net_total),
						"currency": rec.currency or "SAR",
						"award_state": award_state,
						"total_options": len(award_candidates),
						"can_ceo_approve": rec.workflow_state
						in ("Recommended for Award", "Awaiting CEO Approval"),
					}
				)

	return {
		"is_tech_evaluator_only": tech_only,
		"role_scope": scope,
		"kpis": {
			"purchase_requests": len(pr_list),
			"technical_evaluations": sum(r["total_te"] for r in te_summary_list),
			"commercial_proposals": sum(r["total_sq"] for r in comm_summary_list),
			"awarding": len(award_summary_list),
		},
		"purchase_requests": pr_list,
		"technical_evaluations": te_summary_list,
		"commercial_proposals": comm_summary_list,
		"awarding": award_summary_list,
	}


@frappe.whitelist()
def get_pr_procurement_details(purchase_request: str) -> dict:
	"""Return complete PR drill-down details: Overview, Items, RFQs, TEs, SQs (with Excl/Incl VAT & Priority), and Awarding."""
	if not frappe.db.exists("Material Request", purchase_request):
		frappe.throw(_("Purchase Request {0} not found.").format(purchase_request))

	pr = frappe.get_doc("Material Request", purchase_request)
	if not pr.has_permission("read"):
		frappe.throw(
			_("Not permitted to view Purchase Request {0}.").format(purchase_request), frappe.PermissionError
		)

	user = frappe.session.user
	scope = _get_user_role_scope(user)
	tech_only = scope["is_tech_evaluator_only"]

	assignees = frappe.parse_json(pr.get("_assign") or "[]") or []
	if scope["is_buyer_only"] and user not in assignees:
		frappe.throw(_("You can only view Purchase Requests assigned to you."), frappe.PermissionError)
	user_map = _user_full_name_map(set(assignees) | ({pr.owner} if pr.owner else set()))

	items = [
		{
			"item_code": r.item_code,
			"item_name": r.item_name,
			"qty": flt(r.qty),
			"uom": r.uom,
			"schedule_date": str(r.schedule_date or ""),
		}
		for r in (pr.items or [])
	]

	rfqs = frappe.get_all(
		"Request for Quotation",
		filters={"custom_purchase_request": pr.name, "docstatus": ["<", 2]},
		fields=["name", "transaction_date", "status", "custom_valid_till", "docstatus"],
		order_by="creation desc",
	)

	te_rows = frappe.get_all(
		"Technical Evaluation",
		filters={"purchase_request": pr.name, "docstatus": ["<", 2]},
		fields=[
			"name",
			"supplier",
			"supplier_name",
			"supplier_quotation",
			"request_for_quotation",
			"technical_proposal",
			"technical_notes",
			"working_sheet",
			"justification",
			"evaluator_group",
			"evaluation_date",
			"workflow_state",
			"docstatus",
		],
		order_by="creation asc",
	)
	te_names = [t.name for t in te_rows]
	te_users_map: dict[str, list[str]] = {}
	if te_names:
		for row in frappe.get_all(
			"Evaluation Assigned User",
			filters={"parent": ["in", te_names], "parenttype": "Technical Evaluation"},
			fields=["parent", "user"],
		):
			te_users_map.setdefault(row.parent, []).append(row.user)

	all_te_users: set[str] = set()
	for t in te_rows:
		all_te_users.update(te_users_map.get(t.name, []))
	te_user_profiles = _user_profile_map(all_te_users)

	te_files_map: dict[str, list[dict]] = {}
	if te_names:
		for f in frappe.get_all(
			"File",
			filters={
				"attached_to_doctype": "Technical Evaluation",
				"attached_to_name": ["in", te_names],
			},
			fields=["attached_to_name", "file_url", "file_name"],
			order_by="creation asc",
		):
			te_files_map.setdefault(f.attached_to_name, []).append(
				{"file_url": f.file_url, "file_name": f.file_name or f.file_url}
			)

	technical_proposals = []
	te_state_by_name = {}
	for t in te_rows:
		t_users = te_users_map.get(t.name, [])
		te_state_by_name[t.name] = t.workflow_state or "Draft"
		if tech_only:
			allowed = get_assigned_users_for_evaluation(t.evaluator_group, [{"user": u} for u in t_users])
			if user not in allowed:
				continue
		seen_urls: set[str] = set()
		tech_attachments: list[dict] = []
		if t.technical_proposal:
			seen_urls.add(t.technical_proposal)
			tech_attachments.append({"file_url": t.technical_proposal, "file_name": "Technical Proposal"})
		for f in te_files_map.get(t.name, []):
			url = f["file_url"]
			if url and url != t.working_sheet and url not in seen_urls:
				seen_urls.add(url)
				tech_attachments.append(f)
		te_payload = {
			**t,
			"evaluation_date": str(t.evaluation_date or ""),
			"assigned_evaluators": t_users,
			"assigned_evaluator_profiles": [
				{
					"user": u,
					"full_name": (te_user_profiles.get(u) or {}).get("full_name", u),
					"user_image": (te_user_profiles.get(u) or {}).get("user_image", ""),
				}
				for u in t_users
			],
			"technical_attachments": tech_attachments,
			"workflow_state": t.workflow_state or "Draft",
		}
		if tech_only:
			te_payload["supplier_quotation"] = None
		technical_proposals.append(te_payload)

	commercial_proposals = []
	awarding = {"recommended": None, "alternatives": [], "blanket_orders": [], "purchase_orders": []}
	if not tech_only:
		sq_rows = frappe.get_all(
			"Supplier Quotation",
			filters={"custom_purchase_request": pr.name, "docstatus": ["<", 2]},
			fields=[
				"name",
				"supplier",
				"supplier_name",
				"quotation_number",
				"transaction_date",
				"valid_till",
				"net_total",
				"total_taxes_and_charges",
				"grand_total",
				"currency",
				"custom_technical_evaluation",
				"custom_commercial_proposal",
				"custom_supplier_priority",
				"custom_commercial_group",
				"custom_commercial_remarks",
				"workflow_state",
				"docstatus",
			],
			order_by="net_total asc",
		)
		sq_names = [s.name for s in sq_rows]
		comm_users_map: dict[str, list[str]] = {}
		if sq_names:
			for row in frappe.get_all(
				"Evaluation Assigned User",
				filters={"parent": ["in", sq_names], "parenttype": "Supplier Quotation"},
				fields=["parent", "user"],
			):
				comm_users_map.setdefault(row.parent, []).append(row.user)

		all_comm_users: set[str] = set()
		for s in sq_rows:
			all_comm_users.update(comm_users_map.get(s.name, []))
		comm_user_profiles = _user_profile_map(all_comm_users)

		sq_files_map: dict[str, list[dict]] = {}
		if sq_names:
			for f in frappe.get_all(
				"File",
				filters={
					"attached_to_doctype": "Supplier Quotation",
					"attached_to_name": ["in", sq_names],
				},
				fields=["attached_to_name", "file_url", "file_name"],
				order_by="creation asc",
			):
				sq_files_map.setdefault(f.attached_to_name, []).append(
					{"file_url": f.file_url, "file_name": f.file_name or f.file_url}
				)

		total_sqs = len(sq_rows)
		for idx, s in enumerate(sq_rows, start=1):
			if scope["is_commercial_only"]:
				allowed_comm = get_assigned_users_for_evaluation(
					s.custom_commercial_group,
					[{"user": u} for u in comm_users_map.get(s.name, [])],
				)
				if user not in allowed_comm:
					continue
			value_label = (
				"Lowest Value"
				if idx == 1
				else ("Highest Value" if idx == total_sqs and total_sqs > 1 else "Mid Value")
			)
			te_state = te_state_by_name.get(s.custom_technical_evaluation) or (
				frappe.db.get_value("Technical Evaluation", s.custom_technical_evaluation, "workflow_state")
				if s.custom_technical_evaluation
				else "Pending"
			)
			wf_state = s.workflow_state or "Draft"
			te_approved = te_state == "Approved"
			commercial_proposals.append(
				{
					**s,
					"transaction_date": str(s.transaction_date or ""),
					"valid_till": str(s.valid_till or ""),
					"te_state": te_state,
					"te_approved": te_approved,
					"can_assign_commercial": te_approved
					and s.docstatus == 0
					and wf_state
					in (
						"Awaiting Technical Evaluation",
						"Awaiting Commercial Assignment",
						"Awaiting Commercial Committee",
					),
					"can_commercial_decide": te_approved and wf_state == "Awaiting Commercial Committee",
					"can_send_awarding": te_approved and wf_state == "Awaiting CEO Approval",
					"can_award": te_approved and wf_state == "Approved",
					"value_rank": idx,
					"value_label": value_label,
					"auto_priority": str(idx),
					"commercial_evaluators": comm_users_map.get(s.name, []),
					"commercial_evaluator_profiles": [
						{
							"user": u,
							"full_name": (comm_user_profiles.get(u) or {}).get("full_name", u),
							"user_image": (comm_user_profiles.get(u) or {}).get("user_image", ""),
						}
						for u in comm_users_map.get(s.name, [])
					],
					"attachments": sq_files_map.get(s.name, []),
					"workflow_state": wf_state,
				}
			)

		if scope["is_ceo_only"]:
			award_pool = [
				c
				for c in commercial_proposals
				if c["workflow_state"] in ("Recommended for Award", "Awaiting CEO Approval")
			]
		else:
			award_pool = [
				c
				for c in commercial_proposals
				if c["workflow_state"]
				in ("Awarded", "Recommended for Award", "Awaiting CEO Approval", "Approved")
				or c["docstatus"] == 1
			]
		award_pool.sort(
			key=lambda c: (
				0
				if c["workflow_state"] == "Awarded"
				else (
					1
					if c["workflow_state"] == "Recommended for Award"
					else (2 if c["workflow_state"] == "Awaiting CEO Approval" else 3)
				),
				cint(c["custom_supplier_priority"])
				if str(c["custom_supplier_priority"] or "").isdigit()
				else 999,
				flt(c["net_total"]),
			)
		)
		if award_pool:
			awarding["recommended"] = award_pool[0]
			awarding["alternatives"] = award_pool[1:]

		awarding["blanket_orders"] = frappe.get_all(
			"Blanket Order",
			filters={"custom_purchase_request": pr.name, "docstatus": ["<", 2]},
			fields=["name", "supplier", "supplier_name", "from_date", "to_date", "docstatus"],
		)
		po_rows = frappe.get_all(
			"Purchase Order",
			filters={"custom_purchase_request": pr.name, "docstatus": ["<", 2]},
			fields=[
				"name",
				"supplier",
				"supplier_name",
				"custom_po_type",
				"custom_end_user",
				"grand_total",
				"currency",
				"workflow_state",
				"docstatus",
			],
			order_by="modified desc",
		)
		enriched_pos = []
		for po_row in po_rows:
			if scope["is_ceo_only"] and po_row.workflow_state != "Awaiting CEO Approval":
				continue
			po_doc = frappe.get_doc("Purchase Order", po_row.name)
			enriched_pos.append({**po_row, "available_actions": _get_po_transitions(po_doc)})
		awarding["purchase_orders"] = enriched_pos

	stage_label = _compute_pr_stage(
		{"docstatus": pr.docstatus, "workflow_state": pr.get("workflow_state")},
		len(rfqs),
		te_rows,
		commercial_proposals,
		awarding["purchase_orders"],
	)

	return {
		"pr": {
			"name": pr.name,
			"company": pr.company,
			"department": pr.department or "",
			"jabeen_request_type": pr.jabeen_request_type or "",
			"schedule_date": str(pr.schedule_date or ""),
			"transaction_date": str(pr.transaction_date or ""),
			"buyer_name": ", ".join(user_map.get(u, u) for u in assignees) if assignees else "-",
			"requested_by": user_map.get(pr.owner, pr.owner or "-"),
			"workflow_state": pr.get("workflow_state") or "Draft",
			"docstatus": pr.docstatus,
			"status_label": stage_label,
		},
		"items": items,
		"rfqs": rfqs,
		"technical_proposals": technical_proposals,
		"commercial_proposals": commercial_proposals,
		"awarding": awarding,
		"purchase_orders": awarding.get("purchase_orders", []),
		"is_tech_evaluator_only": tech_only,
		"role_scope": scope,
	}


@frappe.whitelist()
def create_standalone_technical_proposal(
	purchase_request: str,
	supplier: str | None = None,
	request_for_quotation: str | None = None,
	technical_proposal: str | None = None,
	technical_proposals=None,
	technical_notes: str | None = None,
	evaluator_group: str | None = None,
	assigned_evaluators=None,
) -> dict:
	"""Create a standalone Technical Evaluation under a Purchase Request (before or without SQ)."""
	pr = frappe.get_doc("Material Request", purchase_request)
	users = _parse_user_list(assigned_evaluators)
	extra_files = []
	if technical_proposals:
		extra_files = (
			json.loads(technical_proposals)
			if isinstance(technical_proposals, str)
			else list(technical_proposals)
		)
	primary_tp = technical_proposal or (extra_files[0] if extra_files else None)

	te = frappe.new_doc("Technical Evaluation")
	te.purchase_request = pr.name
	te.company = pr.company
	te.buyer = frappe.session.user
	te.evaluation_date = frappe.utils.nowdate()
	if supplier:
		te.supplier = supplier
		te.supplier_name = frappe.db.get_value("Supplier", supplier, "supplier_name")
	if request_for_quotation:
		te.request_for_quotation = request_for_quotation
	if primary_tp:
		te.technical_proposal = primary_tp
	if technical_notes:
		te.technical_notes = technical_notes
	if evaluator_group:
		te.evaluator_group = evaluator_group
	if users:
		te.set("assigned_evaluators", [{"user": u} for u in users])
	if evaluator_group or users:
		te.assigned_on = now_datetime()
		te.workflow_state = "Awaiting Evaluation"
	te.insert(ignore_permissions=True)

	for file_url in extra_files:
		if file_url and not frappe.db.exists(
			"File",
			{
				"file_url": file_url,
				"attached_to_doctype": "Technical Evaluation",
				"attached_to_name": te.name,
			},
		):
			frappe.get_doc(
				{
					"doctype": "File",
					"file_url": file_url,
					"attached_to_doctype": "Technical Evaluation",
					"attached_to_name": te.name,
					"is_private": 1 if str(file_url).startswith("/private/") else 0,
				}
			).insert(ignore_permissions=True)

	return {"name": te.name, "technical_evaluation": te.name}


@frappe.whitelist()
def bulk_assign_technical_evaluators(
	technical_evaluations,
	evaluator_group: str | None = None,
	assigned_evaluators=None,
) -> dict:
	"""Assign Technical Evaluator Group / Evaluators to one or multiple Technical Evaluations."""
	if isinstance(technical_evaluations, str):
		technical_evaluations = json.loads(technical_evaluations)
	users = _parse_user_list(assigned_evaluators)
	if not evaluator_group and not users:
		frappe.throw(_("Please select a Technical Evaluator Group or at least one Technical Evaluator."))

	updated = []
	for te_name in technical_evaluations or []:
		te = frappe.get_doc("Technical Evaluation", te_name)
		te.evaluator_group = evaluator_group or None
		te.set("assigned_evaluators", [{"user": u} for u in users])
		te.assigned_on = now_datetime()
		if (te.get("workflow_state") or "") in ("", "Draft"):
			te.workflow_state = "Awaiting Evaluation"
		te.save(ignore_permissions=True)
		if te.get("supplier_quotation") and frappe.get_meta("Supplier Quotation").has_field("workflow_state"):
			sq_state = frappe.db.get_value("Supplier Quotation", te.supplier_quotation, "workflow_state")
			if sq_state in ("", "Draft", "Awaiting Technical Evaluator"):
				frappe.db.set_value(
					"Supplier Quotation",
					te.supplier_quotation,
					"workflow_state",
					"Awaiting Technical Evaluation",
				)
		updated.append(te.name)
	return {"updated": updated}


@frappe.whitelist()
def submit_technical_evaluation_batch(
	purchase_request: str,
	decisions,
	working_sheet: str | None = None,
	justification: str | None = None,
) -> dict:
	"""Attach optional Working Sheet and per-row (or shared) Justification, then submit Technical Evaluations."""
	if isinstance(decisions, str):
		decisions = json.loads(decisions)

	submitted = []
	for item in decisions or []:
		te_name = item.get("name")
		decision = item.get("decision")
		if not te_name or decision not in ("Approved", "Rejected"):
			continue
		row_just = (item.get("justification") or justification or "").strip()
		if not row_just:
			frappe.throw(_("Please enter Justification for {0}.").format(te_name))
		te = frappe.get_doc("Technical Evaluation", te_name)
		if te.docstatus != 0:
			continue
		if working_sheet:
			te.working_sheet = working_sheet
		te.justification = row_just
		te.workflow_state = decision
		te.submit()
		submitted.append({"name": te.name, "decision": decision})
	return {"submitted": submitted}


@frappe.whitelist()
def link_existing_commercial_proposal(technical_evaluation: str, supplier_quotation: str) -> dict:
	"""Link an existing Supplier Quotation to a Technical Evaluation."""
	te = frappe.get_doc("Technical Evaluation", technical_evaluation)
	sq = frappe.get_doc("Supplier Quotation", supplier_quotation)
	if (
		te.purchase_request
		and sq.custom_purchase_request
		and te.purchase_request != sq.custom_purchase_request
	):
		frappe.throw(_("Supplier Quotation {0} belongs to a different Purchase Request.").format(sq.name))

	frappe.db.set_value("Technical Evaluation", te.name, "supplier_quotation", sq.name)
	updates = {"custom_technical_evaluation": te.name}
	if te.workflow_state == "Approved" and sq.workflow_state in (
		"",
		"Draft",
		"Awaiting Technical Evaluation",
	):
		updates["workflow_state"] = "Awaiting Commercial Assignment"
	frappe.db.set_value("Supplier Quotation", sq.name, updates)
	return {"technical_evaluation": te.name, "supplier_quotation": sq.name}


@frappe.whitelist()
def bulk_assign_commercial_committee(
	supplier_quotations,
	commercial_group: str | None = None,
	commercial_evaluators=None,
) -> dict:
	"""Assign Commercial Committee / Evaluators to one or multiple Supplier Quotations."""
	if isinstance(supplier_quotations, str):
		supplier_quotations = json.loads(supplier_quotations)
	users = _parse_user_list(commercial_evaluators)
	if not commercial_group and not users:
		frappe.throw(_("Please select a Commercial Committee / Group or at least one Commercial Evaluator."))

	updated = []
	for sq_name in supplier_quotations or []:
		sq = frappe.get_doc("Supplier Quotation", sq_name)
		te_state = (
			frappe.db.get_value("Technical Evaluation", sq.custom_technical_evaluation, "workflow_state")
			if sq.custom_technical_evaluation
			else None
		)
		if te_state != "Approved":
			frappe.throw(
				_(
					"Commercial Committee can only be assigned after Technical Evaluation is Approved for {0}."
				).format(sq.name)
			)
		sq.custom_commercial_group = commercial_group or None
		sq.set("custom_commercial_evaluators", [{"user": u} for u in users])
		if sq.get("workflow_state") in ("Awaiting Technical Evaluation", "Awaiting Commercial Assignment"):
			sq.workflow_state = "Awaiting Commercial Committee"
		sq.save(ignore_permissions=True)
		updated.append(sq.name)
	return {"updated": updated}


@frappe.whitelist()
def process_commercial_proposal_decision(
	supplier_quotation: str,
	decision: str,
	priority: str | None = None,
	remarks: str | None = None,
) -> dict:
	"""Save Priority & Remark on Supplier Quotation and apply Approve / Send for Approval / Reject."""
	sq = frappe.get_doc("Supplier Quotation", supplier_quotation)
	te_state = (
		frappe.db.get_value("Technical Evaluation", sq.custom_technical_evaluation, "workflow_state")
		if sq.custom_technical_evaluation
		else None
	)
	if te_state != "Approved":
		frappe.throw(
			_(
				"Commercial proposal {0} cannot be approved or rejected before Technical Evaluation is Approved."
			).format(sq.name)
		)
	if priority:
		sq.custom_supplier_priority = str(priority).strip()
	if remarks is not None and sq.meta.has_field("custom_commercial_remarks"):
		sq.custom_commercial_remarks = remarks.strip()

	if decision == "Approved":
		if not sq.custom_supplier_priority:
			frappe.throw(_("Please enter Priority before approving."))
		approve_action = next(
			(
				t.get("action")
				for t in (get_transitions(sq) or [])
				if t.get("action") == "Approve" or t.get("next_state") == "Approved"
			),
			None,
		)
		if approve_action:
			sq.save(ignore_permissions=True)
			sq = apply_workflow(sq, approve_action)
		else:
			sq.save(ignore_permissions=True)
			frappe.db.set_value("Supplier Quotation", sq.name, "workflow_state", "Approved")
			sq.reload()
			if sq.docstatus == 0:
				sq.submit()
	elif decision == "Rejected":
		sq.workflow_state = "Rejected"
		sq.save(ignore_permissions=True)
	else:
		sq.save(ignore_permissions=True)

	if (remarks or "").strip():
		sq.add_comment("Comment", _("Commercial Remark: {0}").format(remarks.strip()))

	return {"name": sq.name, "workflow_state": sq.workflow_state, "docstatus": sq.docstatus}


@frappe.whitelist()
def submit_commercial_evaluation_batch(
	purchase_request: str,
	decisions,
	approval_doc: str | None = None,
) -> dict:
	"""Batch-process Commercial Committee Approve/Reject decisions with Priority and Approval Document."""
	if isinstance(decisions, str):
		decisions = json.loads(decisions)

	has_approval = any((item or {}).get("decision") == "Approved" for item in (decisions or []))
	if has_approval and not approval_doc:
		frappe.throw(_("Please attach a Commercial Committee Approval Document before submitting."))

	submitted = []
	for item in decisions or []:
		sq_name = item.get("name")
		decision = item.get("decision")
		if not sq_name or decision not in ("Approved", "Rejected"):
			continue
		if decision == "Approved" and approval_doc:
			if not frappe.db.exists(
				"File",
				{
					"attached_to_doctype": "Supplier Quotation",
					"attached_to_name": sq_name,
					"file_url": approval_doc,
				},
			):
				frappe.get_doc(
					{
						"doctype": "File",
						"file_url": approval_doc,
						"attached_to_doctype": "Supplier Quotation",
						"attached_to_name": sq_name,
						"is_private": 1 if str(approval_doc).startswith("/private/") else 0,
					}
				).insert(ignore_permissions=True)
		res = process_commercial_proposal_decision(
			supplier_quotation=sq_name,
			decision=decision,
			priority=item.get("priority"),
		)
		submitted.append(res)
	return {"submitted": submitted}


@frappe.whitelist()
def add_procurement_attachments(doctype: str, docname: str, file_urls) -> dict:
	"""Attach multiple files to a Technical Evaluation or Supplier Quotation."""
	if doctype not in ("Technical Evaluation", "Supplier Quotation"):
		frappe.throw(_("Unsupported DocType for attachments: {0}").format(doctype))
	if not frappe.db.exists(doctype, docname):
		frappe.throw(_("{0} {1} does not exist.").format(doctype, docname))

	if isinstance(file_urls, str):
		file_urls = json.loads(file_urls)
	added = []
	for url in file_urls or []:
		if not url:
			continue
		if not frappe.db.exists(
			"File",
			{"attached_to_doctype": doctype, "attached_to_name": docname, "file_url": url},
		):
			frappe.get_doc(
				{
					"doctype": "File",
					"file_url": url,
					"attached_to_doctype": doctype,
					"attached_to_name": docname,
					"is_private": 1 if str(url).startswith("/private/") else 0,
				}
			).insert(ignore_permissions=True)
			added.append(url)
	return {"added": added}


@frappe.whitelist()
def send_for_awarding(purchase_request: str, recommended_sq: str) -> dict:
	"""Recommend an Approved Supplier Quotation for CEO Awarding (status -> Recommended for Award)."""
	sq = frappe.get_doc("Supplier Quotation", recommended_sq)
	te_state = (
		frappe.db.get_value("Technical Evaluation", sq.custom_technical_evaluation, "workflow_state")
		if sq.custom_technical_evaluation
		else None
	)
	if te_state != "Approved":
		frappe.throw(
			_(
				"Proposal {0} cannot be recommended for awarding before Technical Evaluation is Approved."
			).format(sq.name)
		)
	if sq.workflow_state == "Rejected":
		frappe.throw(_("Rejected proposal {0} cannot be recommended for awarding.").format(sq.name))
	if (
		sq.workflow_state not in ("Approved", "Recommended for Award", "Awaiting CEO Approval")
		and sq.docstatus != 1
	):
		frappe.throw(
			_(
				"Proposal {0} must be approved by the Commercial Committee before recommending for award."
			).format(sq.name)
		)

	rec_action = next(
		(
			t.get("action")
			for t in (get_transitions(sq) or [])
			if t.get("next_state") == "Recommended for Award"
		),
		None,
	)
	if rec_action:
		sq.custom_supplier_priority = "1"
		sq.save(ignore_permissions=True)
		updated = apply_workflow(sq, rec_action)
		return {"recommended_sq": updated.name, "workflow_state": updated.workflow_state}

	frappe.db.set_value(
		"Supplier Quotation",
		sq.name,
		{"custom_supplier_priority": "1", "workflow_state": "Recommended for Award"},
	)
	return {"recommended_sq": sq.name, "workflow_state": "Recommended for Award"}


@frappe.whitelist()
def approve_awarded_proposal(supplier_quotation: str) -> dict:
	"""CEO final approval on a Recommended for Award Supplier Quotation (status -> Awarded)."""
	user = frappe.session.user
	if user != "Administrator" and not (set(frappe.get_roles(user)) & {"CEO", "System Manager"}):
		frappe.throw(_("Only CEO can approve the awarded proposal."), frappe.PermissionError)

	sq = frappe.get_doc("Supplier Quotation", supplier_quotation)
	if sq.workflow_state == "Awarded":
		return {"name": sq.name, "workflow_state": sq.workflow_state, "docstatus": sq.docstatus}
	sq.custom_supplier_priority = "1"

	award_action = next(
		(
			t.get("action")
			for t in (get_transitions(sq) or [])
			if t.get("next_state") == "Awarded" or t.get("action") == "Award"
		),
		None,
	)
	if award_action:
		sq.save(ignore_permissions=True)
		updated = apply_workflow(sq, award_action)
		return {
			"name": updated.name,
			"workflow_state": updated.workflow_state,
			"docstatus": updated.docstatus,
		}

	frappe.db.set_value(
		"Supplier Quotation",
		sq.name,
		{"workflow_state": "Awarded", "custom_supplier_priority": sq.custom_supplier_priority},
	)
	sq.reload()
	if sq.docstatus == 0:
		sq.submit()
	return {"name": sq.name, "workflow_state": "Awarded", "docstatus": sq.docstatus}


@frappe.whitelist()
def apply_po_workflow_action(
	purchase_order: str,
	action: str,
	end_user: str | None = None,
) -> dict:
	"""Apply an existing Purchase Order Approval workflow transition from Procurement Hub."""
	po = frappe.get_doc("Purchase Order", purchase_order)
	if end_user:
		po.custom_end_user = end_user
		po.save(ignore_permissions=True)
	if action == "Send for End User Confirmation" and not po.custom_end_user:
		frappe.throw(_("Please select an End User before sending for confirmation."))

	updated = apply_workflow(po, action)
	return {
		"name": updated.name,
		"workflow_state": updated.workflow_state,
		"docstatus": updated.docstatus,
	}


@frappe.whitelist()
def reassign_pr_buyer(
	purchase_request: str,
	buyer: str | None = None,
	buyers=None,
) -> dict:
	"""Clear current Buyer assignment on a Purchase Request and assign one or multiple Buyers."""
	from frappe.desk.form.assign_to import add as assign_add
	from frappe.desk.form.assign_to import clear as assign_clear

	pr = frappe.get_doc("Material Request", purchase_request)
	user = frappe.session.user
	scope = _get_user_role_scope(user)
	assignees = frappe.parse_json(pr.get("_assign") or "[]") or []
	if not scope["is_full_access"] and user not in assignees:
		frappe.throw(
			_("Only Purchase Manager or the assigned Buyer can reassign {0}.").format(pr.name),
			frappe.PermissionError,
		)

	target_buyers = _parse_user_list(buyers) if buyers is not None else ([buyer] if buyer else [])

	assign_clear("Material Request", pr.name, ignore_permissions=True)
	if target_buyers:
		assign_add(
			{
				"assign_to": target_buyers,
				"doctype": "Material Request",
				"name": pr.name,
				"description": _("Assigned as Buyer for {0}").format(pr.name),
			}
		)

	return {"name": pr.name, "buyer": target_buyers[0] if target_buyers else "", "buyers": target_buyers}
