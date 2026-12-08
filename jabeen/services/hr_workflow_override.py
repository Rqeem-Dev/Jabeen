"""HR workflow-state override helpers for Overtime Request and Business Trip (owned by jabeen)."""

import json

import frappe
from frappe import _

HR_OVERRIDE_ROLES = {"HR Officer", "HR Manager"}
ALLOWED_SOURCE_STATES = {"Awaiting HR Officer", "Awaiting HR Manager"}
SUPPORTED_DOCTYPES = {"Overtime Request", "Business Trip"}


def _ensure_hr_override_access():
	user = frappe.session.user
	if not user or not (set(frappe.get_roles(user)) & HR_OVERRIDE_ROLES):
		frappe.throw(
			_("Only HR Officer or HR Manager can change the State directly."),
			frappe.PermissionError,
		)


def _get_active_workflow(doctype: str):
	if doctype not in SUPPORTED_DOCTYPES:
		frappe.throw(_("HR State override is not supported for {0}.").format(doctype))
	wf_name = frappe.db.get_value("Workflow", {"document_type": doctype, "is_active": 1}, "name")
	if not wf_name:
		frappe.throw(_("No active Workflow found for {0}.").format(doctype))
	return frappe.get_cached_doc("Workflow", wf_name)


def _cancel_linked_docs_on_revert(doctype: str, doc) -> dict:
	"""Cancel/delete linked payroll or expense documents when reverting a submitted doc to draft."""
	reset_fields = {}

	linked_add_sals = frappe.get_all(
		"Additional Salary",
		filters={"ref_doctype": doctype, "ref_docname": doc.name, "docstatus": 1},
		pluck="name",
	)
	if doc.get("additional_salary") and doc.additional_salary not in linked_add_sals:
		linked_add_sals.append(doc.additional_salary)
	for add_sal_name in linked_add_sals:
		if frappe.db.exists("Additional Salary", add_sal_name):
			add_sal = frappe.get_doc("Additional Salary", add_sal_name)
			if add_sal.docstatus == 1:
				add_sal.flags.ignore_permissions = True
				add_sal.cancel()
	if doc.meta.has_field("additional_salary"):
		reset_fields["additional_salary"] = None

	if doctype == "Business Trip" and doc.get("expense_claim"):
		if frappe.db.exists("Expense Claim", doc.expense_claim):
			claim = frappe.get_doc("Expense Claim", doc.expense_claim)
			if claim.docstatus == 1:
				claim.flags.ignore_permissions = True
				claim.cancel()
			elif claim.docstatus == 0:
				frappe.delete_doc("Expense Claim", claim.name, ignore_permissions=True)
		reset_fields["expense_claim"] = None

	return reset_fields


@frappe.whitelist()
def get_workflow_states(doctype: str = "Overtime Request") -> list[str]:
	"""Return ordered workflow states from the active Workflow on the given DocType."""
	_ensure_hr_override_access()
	wf = _get_active_workflow(doctype)
	return [s.state for s in (wf.states or [])]


@frappe.whitelist()
def get_overtime_workflow_states() -> list[str]:
	"""Return ordered workflow states from the active Workflow on Overtime Request."""
	return get_workflow_states("Overtime Request")


@frappe.whitelist()
def set_workflow_state(doctype: str, name: str, target_state: str, reason: str | None = None):
	"""Move a supported document to any workflow state, handling docstatus and linked records cleanly."""
	_ensure_hr_override_access()
	wf = _get_active_workflow(doctype)

	state_field = wf.workflow_state_field or "workflow_state"
	state_map = {s.state: int(s.doc_status or 0) for s in (wf.states or [])}
	if target_state not in state_map:
		frappe.throw(_("Invalid State: {0}").format(target_state))

	doc = frappe.get_doc(doctype, name)
	if doc.docstatus == 2:
		frappe.throw(_("Cannot change State of a cancelled {0}.").format(doctype))

	prev_state = doc.get(state_field)
	if prev_state not in ALLOWED_SOURCE_STATES:
		frappe.throw(
			_("State can only be changed when the document is in Awaiting HR Officer or Awaiting HR Manager."),
			frappe.PermissionError,
		)

	target_docstatus = state_map[target_state]

	# Bypass workflow transition validation on this overridden instance so HR can jump to any state
	doc.validate_workflow = lambda: None

	if target_docstatus == 1 and doc.docstatus == 0:
		doc.set(state_field, target_state)
		doc.flags.ignore_permissions = True
		doc.submit()
	elif target_docstatus == 0 and doc.docstatus == 1:
		reset_fields = _cancel_linked_docs_on_revert(doctype, doc)
		values = {"docstatus": 0, state_field: target_state, **reset_fields}
		frappe.db.set_value(doctype, doc.name, values, update_modified=True)
		if doc.meta.track_changes:
			frappe.get_doc(
				{
					"doctype": "Version",
					"ref_doctype": doctype,
					"docname": doc.name,
					"data": json.dumps({"changed": [[state_field, prev_state, target_state]]}),
				}
			).insert(ignore_permissions=True)
		doc.reload()
	else:
		doc.set(state_field, target_state)
		doc.flags.ignore_permissions = True
		doc.save()

	comment_msg = _("HR Workflow Override: {0} → {1}").format(prev_state or _("None"), target_state)
	if reason and reason.strip():
		comment_msg += f" ({reason.strip()})"
	doc.add_comment("Info", comment_msg)

	return {"workflow_state": target_state, "docstatus": doc.docstatus}


@frappe.whitelist()
def set_overtime_workflow_state(name: str, target_state: str, reason: str | None = None):
	"""Move an Overtime Request to any workflow state."""
	return set_workflow_state("Overtime Request", name, target_state, reason)
