"""Employee Self Service (ESS) APIs for the mobile-first single-page dashboard."""

import json

import frappe
from frappe import _
from frappe.model.workflow import apply_workflow, get_transitions, get_workflow_name
from frappe.utils import cint, now_datetime, today

DEFAULT_CARD_ORDER = [
	"employee",
	"employee_checkin",
	"leave_application",
	"attendance_request",
	"overtime_request",
	"business_trip",
	"employee_advance",
	"sport_club_subscription",
	"education_expense",
]

ESS_REQUEST_DOCTYPES = (
	("Leave Application", "status", "from_date"),
	("Attendance Request", "docstatus", "from_date"),
	("Overtime Request", "workflow_state", "posting_date"),
	("Business Trip", "workflow_state", "posting_date"),
	("Employee Advance", "status", "posting_date"),
	("Sport Club Subscription", "workflow_state", "subscription_start_date"),
	("Education Expense", "workflow_state", "period_start_date"),
)


def _get_current_employee() -> dict | None:
	user = frappe.session.user
	if not user or user == "Guest":
		return None

	return frappe.db.get_value(
		"Employee",
		{"user_id": user, "status": "Active"},
		["name", "employee_name", "first_name", "company", "department", "designation", "image"],
		as_dict=True,
	)


def _resolve_doc_status(doc_dict: dict, status_field: str) -> str:
	val = doc_dict.get("workflow_state") or doc_dict.get("status_label")
	if status_field == "docstatus" and not doc_dict.get("workflow_state"):
		return "Submitted" if cint(val) == 1 else "Draft"
	return str(val or "Draft")


def _get_team_approvals(emp_id: str | None) -> list[dict]:
	"""Return pending requests assigned via ToDo or from direct reports that user can act on."""
	user = frappe.session.user
	if not user or user == "Guest":
		return []

	allowed_dts = {dt for dt, _, _ in ESS_REQUEST_DOCTYPES if frappe.db.exists("DocType", dt)}
	if not allowed_dts:
		return []

	wf_map = {dt: get_workflow_name(dt) for dt in allowed_dts}
	dt_meta_map = {dt: (sf, df) for dt, sf, df in ESS_REQUEST_DOCTYPES}
	candidates: dict[tuple[str, str], dict] = {}
	todo_names_by_dt: dict[str, list[str]] = {}

	# 1. Open ToDo assignments for the logged-in user (standard Workflow/HR assignments)
	todos = frappe.get_all(
		"ToDo",
		filters={
			"allocated_to": user,
			"status": "Open",
			"reference_type": ["in", list(allowed_dts)],
		},
		fields=["reference_type", "reference_name"],
		limit=20,
	)
	for t in todos:
		if t.reference_type and t.reference_name:
			todo_names_by_dt.setdefault(t.reference_type, []).append(t.reference_name)

	# Batch-fetch ToDo-referenced docs instead of N+1 get_doc calls
	for dt, names in todo_names_by_dt.items():
		sf, df = dt_meta_map[dt]
		for row in _fetch_ess_candidates(
			dt,
			{"name": ["in", list(dict.fromkeys(names))], "docstatus": ["<", 2]},
			sf,
			df,
			wf_map[dt],
			limit=20,
		):
			candidates[(dt, row["name"])] = row

	# 2. Direct reports' pending requests
	reportees = (
		frappe.get_all("Employee", filters={"reports_to": emp_id, "status": "Active"}, pluck="name")
		if emp_id
		else []
	)
	if reportees:
		for dt, sf, df in ESS_REQUEST_DOCTYPES:
			if dt not in allowed_dts:
				continue
			filters: dict = {"employee": ["in", reportees], "docstatus": ["<", 2]}
			if dt == "Leave Application" and not wf_map[dt]:
				filters["status"] = "Open"
			elif not wf_map[dt]:
				filters["docstatus"] = 0

			for row in _fetch_ess_candidates(dt, filters, sf, df, wf_map[dt], limit=10):
				candidates.setdefault((dt, row["name"]), row)

	approvals: list[dict] = []
	for (dt, name), row in candidates.items():
		has_wf = bool(wf_map.get(dt))
		if not has_wf:
			if not frappe.has_permission(dt, "read", name):
				continue
			row["actions"] = []
			approvals.append(row)
			continue

		try:
			doc = frappe.get_doc(dt, name)
		except Exception:
			continue
		if doc.docstatus == 2 or not doc.has_permission("read"):
			continue

		transitions = get_transitions(doc)
		if not transitions:
			continue

		row["actions"] = [t.get("action") for t in transitions]
		approvals.append(row)

	approvals.sort(key=lambda r: r.get("modified", ""), reverse=True)
	return approvals[:12]


def _fetch_ess_candidates(
	dt: str, filters: dict, status_field: str, date_field: str, has_wf: str | None, limit: int
) -> list[dict]:
	meta = frappe.get_meta(dt)
	fields = ["name", "employee", "employee_name", "modified", "docstatus"]
	if meta.has_field("workflow_state"):
		fields.append("workflow_state")
	if meta.has_field(status_field) and status_field not in ("workflow_state", "docstatus"):
		fields.append(f"{status_field} as status_label")
	if meta.has_field(date_field):
		fields.append(f"{date_field} as ref_date")

	rows = frappe.get_all(dt, filters=filters, fields=fields, order_by="modified desc", limit=limit)
	out = []
	for row in rows:
		out.append(
			{
				"doctype": dt,
				"name": row.name,
				"employee": row.get("employee"),
				"employee_name": row.get("employee_name") or row.get("employee") or "",
				"status": _resolve_doc_status(row, status_field),
				"ref_date": str(row.get("ref_date") or ""),
				"modified": str(row.modified),
			}
		)
	return out


@frappe.whitelist()
def get_ess_dashboard_data() -> dict:
	"""Return employee info, check-ins, my requests, team approvals, counts, and saved card order."""
	employee = _get_current_employee()
	allow_geolocation = bool(cint(frappe.db.get_single_value("HR Settings", "allow_geolocation_tracking")))

	saved_order_raw = frappe.defaults.get_user_default("ess_card_order")
	card_order = list(DEFAULT_CARD_ORDER)
	if saved_order_raw:
		try:
			parsed = json.loads(saved_order_raw)
			if isinstance(parsed, list):
				valid = [c for c in parsed if c in DEFAULT_CARD_ORDER]
				for c in DEFAULT_CARD_ORDER:
					if c not in valid:
						valid.append(c)
				card_order = valid
		except Exception:
			pass

	team_approvals = _get_team_approvals(employee.name if employee else None)

	if not employee:
		return {
			"employee": None,
			"allow_geolocation_tracking": allow_geolocation,
			"last_checkin": None,
			"next_log_type": "IN",
			"today_checkins": [],
			"recent_checkins": [],
			"counts": {},
			"my_requests": [],
			"team_approvals": team_approvals,
			"card_order": card_order,
		}

	emp_id = employee.name
	today_date = today()

	recent_checkins = frappe.get_all(
		"Employee Checkin",
		filters={"employee": emp_id},
		fields=["name", "log_type", "time", "shift"],
		order_by="time desc",
		limit=6,
	)
	last_log = recent_checkins[0] if recent_checkins else None
	next_log_type = "OUT" if last_log and last_log.log_type == "IN" else "IN"

	today_checkins = [c for c in recent_checkins if str(c.time).startswith(today_date)]

	counts = {
		"employee_checkin": len(today_checkins),
		"leave_application": frappe.db.count(
			"Leave Application", {"employee": emp_id, "status": "Open", "docstatus": ["<", 2]}
		),
		"attendance_request": frappe.db.count("Attendance Request", {"employee": emp_id, "docstatus": 0}),
		"overtime_request": frappe.db.count("Overtime Request", {"employee": emp_id, "docstatus": 0})
		if frappe.db.exists("DocType", "Overtime Request")
		else 0,
		"business_trip": frappe.db.count("Business Trip", {"employee": emp_id, "docstatus": 0})
		if frappe.db.exists("DocType", "Business Trip")
		else 0,
		"employee_advance": frappe.db.count("Employee Advance", {"employee": emp_id, "docstatus": 0}),
		"sport_club_subscription": frappe.db.count(
			"Sport Club Subscription", {"employee": emp_id, "docstatus": 0}
		)
		if frappe.db.exists("DocType", "Sport Club Subscription")
		else 0,
		"education_expense": frappe.db.count("Education Expense", {"employee": emp_id, "docstatus": 0})
		if frappe.db.exists("DocType", "Education Expense")
		else 0,
	}

	my_requests: list[dict] = []
	for dt, status_field, date_field in ESS_REQUEST_DOCTYPES:
		if not frappe.db.exists("DocType", dt):
			continue
		meta = frappe.get_meta(dt)
		fields = ["name", "modified"]
		if meta.has_field("workflow_state"):
			fields.append("workflow_state")
		if meta.has_field(status_field) and status_field != "workflow_state":
			fields.append(f"{status_field} as status_label")
		if meta.has_field(date_field):
			fields.append(f"{date_field} as ref_date")
		for row in frappe.get_all(
			dt,
			filters={"employee": emp_id, "docstatus": ["<", 2]},
			fields=fields,
			order_by="modified desc",
			limit=4,
		):
			my_requests.append(
				{
					"doctype": dt,
					"name": row.name,
					"status": _resolve_doc_status(row, status_field),
					"ref_date": str(row.get("ref_date") or ""),
					"modified": str(row.modified),
				}
			)

	my_requests.sort(key=lambda r: r.get("modified", ""), reverse=True)

	return {
		"employee": employee,
		"allow_geolocation_tracking": allow_geolocation,
		"last_checkin": last_log,
		"next_log_type": next_log_type,
		"today_checkins": today_checkins,
		"recent_checkins": recent_checkins,
		"counts": counts,
		"my_requests": my_requests[:8],
		"team_approvals": team_approvals,
		"card_order": card_order,
	}


@frappe.whitelist()
def get_ess_request_details(doctype: str, name: str) -> dict:
	"""Return summary details and available Workflow/approval actions for a team request."""
	allowed = {dt for dt, _, _ in ESS_REQUEST_DOCTYPES}
	if doctype not in allowed:
		frappe.throw(_("Unsupported DocType: {0}").format(doctype))

	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")

	summary_fields: list[dict] = [
		{"label": _("ID"), "value": doc.name},
		{
			"label": _("Employee"),
			"value": getattr(doc, "employee_name", None) or getattr(doc, "employee", ""),
		},
	]
	for fieldname, label in (
		("leave_type", _("Leave Type")),
		("from_date", _("From Date")),
		("to_date", _("To Date")),
		("total_leave_days", _("Days")),
		("posting_date", _("Posting Date")),
		("total_overtime_hours", _("Overtime Hours")),
		("total_estimated_cost", _("Estimated Cost")),
		("advance_amount", _("Advance Amount")),
		("club_branch", _("Club Branch")),
		("subscription_value", _("Subscription Value")),
		("monthly_deduction", _("Monthly Deduction")),
		("reason", _("Reason")),
		("description", _("Description")),
		("purpose", _("Purpose")),
	):
		val = getattr(doc, fieldname, None)
		if val not in (None, "", 0):
			summary_fields.append({"label": label, "value": str(val)})

	wf_name = get_workflow_name(doctype)
	if wf_name:
		transitions = get_transitions(doc)
		actions = [{"action": t.get("action"), "next_state": t.get("next_state")} for t in transitions]
		current_state = getattr(doc, "workflow_state", None) or getattr(doc, "status", "Draft")
	else:
		actions = []
		current_state = getattr(doc, "status", None) or ("Submitted" if doc.docstatus == 1 else "Draft")
		if doctype == "Leave Application" and doc.docstatus == 0 and doc.has_permission("submit"):
			actions = [
				{"action": "Approve", "next_state": "Approved"},
				{"action": "Reject", "next_state": "Rejected"},
			]

	return {
		"doctype": doctype,
		"name": doc.name,
		"status": current_state,
		"summary": summary_fields,
		"actions": actions,
	}


@frappe.whitelist(methods=["POST"])
def apply_ess_workflow_action(doctype: str, name: str, action: str) -> dict:
	"""Apply a Workflow action (or standard Leave Application approval) from ESS."""
	allowed = {dt for dt, _, _ in ESS_REQUEST_DOCTYPES}
	if doctype not in allowed:
		frappe.throw(_("Unsupported DocType: {0}").format(doctype))

	doc = frappe.get_doc(doctype, name)
	if get_workflow_name(doctype):
		updated = apply_workflow(doc, action)
		return {
			"name": updated.name,
			"status": getattr(updated, "workflow_state", None) or getattr(updated, "status", ""),
		}

	if doctype == "Leave Application" and action in ("Approve", "Reject"):
		doc.check_permission("submit")
		doc.status = "Approved" if action == "Approve" else "Rejected"
		doc.save()
		doc.submit()
		return {"name": doc.name, "status": doc.status}

	frappe.throw(_("No active Workflow found for {0}.").format(doctype))


@frappe.whitelist(methods=["POST"])
def create_ess_checkin(
	log_type: str = "IN",
	latitude: float | str | None = None,
	longitude: float | str | None = None,
) -> dict:
	"""Create an Employee Checkin for the logged-in user's Employee."""
	employee = _get_current_employee()
	if not employee:
		frappe.throw(_("No active Employee record is linked to your user account."))

	if log_type not in ("IN", "OUT"):
		frappe.throw(_("Invalid Log Type. Must be IN or OUT."))

	doc = frappe.new_doc("Employee Checkin")
	doc.employee = employee.name
	doc.log_type = log_type
	doc.time = now_datetime()
	if latitude not in (None, ""):
		doc.latitude = float(latitude)
	if longitude not in (None, ""):
		doc.longitude = float(longitude)

	doc.insert()
	return {"name": doc.name, "log_type": doc.log_type, "time": str(doc.time)}


@frappe.whitelist(methods=["POST"])
def save_ess_card_order(order: str | list[str]) -> list[str]:
	"""Persist the current user's drag-and-drop ESS card order."""
	if isinstance(order, str):
		order = json.loads(order)
	valid = [c for c in (order or []) if c in DEFAULT_CARD_ORDER]
	for c in DEFAULT_CARD_ORDER:
		if c not in valid:
			valid.append(c)

	frappe.defaults.set_user_default("ess_card_order", json.dumps(valid))
	return valid


def send_ess_push_notification(doc, method: str | None = None) -> None:
	"""Enqueue ESS Notification Log push delivery after commit so requests never block on HTTP I/O."""
	allowed_dts = {dt for dt, _, _ in ESS_REQUEST_DOCTYPES} | {"Employee Checkin"}
	if getattr(doc, "document_type", None) not in allowed_dts or not getattr(doc, "for_user", None):
		return

	frappe.enqueue(
		"jabeen.api.ess._deliver_ess_push_notification",
		queue="short",
		enqueue_after_commit=not frappe.flags.in_test,
		now=bool(frappe.flags.in_test),
		notification_name=doc.name,
		for_user=doc.for_user,
		document_type=doc.document_type,
		document_name=getattr(doc, "document_name", None),
		subject=getattr(doc, "subject", None),
		email_content=getattr(doc, "email_content", None),
	)


def _deliver_ess_push_notification(
	notification_name: str,
	for_user: str,
	document_type: str,
	document_name: str | None = None,
	subject: str | None = None,
	email_content: str | None = None,
) -> None:
	"""Deliver an ESS PWA push notification from a background worker."""
	try:
		from frappe.push_notification import PushNotification

		push = PushNotification("hrms")
		if not push.is_enabled():
			return

		title = frappe.utils.strip_html(subject or document_type)
		body = frappe.utils.strip_html(email_content or title)
		base_url = frappe.utils.get_url()
		link = f"{base_url}/desk/ess-dashboard"
		if document_name:
			slug = frappe.scrub(document_type).replace("_", "-")
			link = f"{base_url}/desk/{slug}/{document_name}"

		push.send_notification_to_user(
			for_user,
			title,
			body,
			link=link,
			icon=f"{base_url}/assets/hrms/manifest/favicon-196.png",
		)
	except ImportError:
		pass
	except Exception:
		frappe.log_error(frappe.get_traceback(), f"ESS Push Notification failed for {notification_name}")
