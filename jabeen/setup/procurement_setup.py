"""Idempotent Procurement Workflows (Supplier, SQ CEO, PO) and 3 PO Print Formats."""

import frappe


def _ensure_role(role_name: str):
	if not frappe.db.exists("Role", role_name):
		frappe.get_doc({"doctype": "Role", "role_name": role_name, "desk_access": 1}).insert(
			ignore_permissions=True
		)


def _ensure_workflow_state(name: str, style: str = ""):
	if not frappe.db.exists("Workflow State", name):
		frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": name, "style": style}).insert(
			ignore_permissions=True
		)


def _ensure_workflow_action(name: str):
	if not frappe.db.exists("Workflow Action Master", name):
		frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": name}).insert(
			ignore_permissions=True
		)


def sync_procurement_workflows_and_prints():
	"""Create/update Supplier, Supplier Quotation (CEO), Purchase Order workflows and PO Print Formats."""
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

	for state, style in (
		("Pending", "Warning"),
		("In Progress", "Primary"),
		("Awaiting Confirmation", "Warning"),
		("Approved", "Success"),
		("Rejected", "Danger"),
		("Draft", ""),
		("Awaiting User Confirmation", "Warning"),
		("Awaiting Buyer", "Primary"),
		("Awaiting Direct Manager", "Warning"),
		("Awaiting Section Head", "Warning"),
		("Awaiting CEO Approval", "Warning"),
	):
		_ensure_workflow_state(state, style)

	for action in (
		"Approve",
		"Reject",
		"Resubmit",
		"Send to End User",
		"Confirm Receipt / Scope",
		"Send to Direct Manager",
		"Send to Section Head",
		"Send to CEO",
		"Submit for CEO Approval",
	):
		_ensure_workflow_action(action)

	ensure_supplier_onboarding_workflow()
	ensure_supplier_quotation_ceo_workflow()
	ensure_purchase_order_workflow()
	ensure_purchase_order_print_formats()


def ensure_supplier_onboarding_workflow():
	wf_name = "Supplier Onboarding Approval"
	transitions_spec = (
		("Pending", "Resubmit", "In Progress", "Purchase Manager"),
		("Pending", "Approve", "Approved", "Purchase Master Manager"),
		("In Progress", "Resubmit", "Awaiting Confirmation", "Purchase Manager"),
		("In Progress", "Approve", "Approved", "Purchase Master Manager"),
		("Awaiting Confirmation", "Approve", "Approved", "Purchase Manager"),
		("Awaiting Confirmation", "Approve", "Approved", "Purchase Master Manager"),
		("Awaiting Confirmation", "Reject", "Rejected", "Purchase Manager"),
		("Awaiting Confirmation", "Reject", "Rejected", "Purchase Master Manager"),
		("Rejected", "Resubmit", "Awaiting Confirmation", "Purchase Manager"),
	)
	if frappe.db.exists("Workflow", wf_name):
		existing_field = frappe.db.get_value("Workflow", wf_name, "workflow_state_field")
		if existing_field != "workflow_state":
			frappe.delete_doc("Workflow", wf_name, ignore_permissions=True, force=True)

	if not frappe.db.exists("Workflow", wf_name):
		wf = frappe.new_doc("Workflow")
		wf.workflow_name = wf_name
		wf.document_type = "Supplier"
		wf.workflow_state_field = "workflow_state"
		wf.is_active = 1
		wf.send_email_alert = 0
		for state, allow_edit, val in (
			("Pending", "Purchase Manager", "1"),
			("In Progress", "Purchase Manager", "1"),
			("Awaiting Confirmation", "Purchase Manager", "1"),
			("Approved", "Purchase Master Manager", "0"),
			("Rejected", "Purchase Manager", "1"),
		):
			wf.append(
				"states",
				{
					"state": state,
					"doc_status": "0",
					"allow_edit": allow_edit,
					"update_field": "disabled",
					"update_value": val,
				},
			)
		for st, act, nxt, role in transitions_spec:
			wf.append(
				"transitions",
				{"state": st, "action": act, "next_state": nxt, "allowed": role, "allow_self_approval": 1},
			)
		wf.insert(ignore_permissions=True)
	else:
		wf = frappe.get_doc("Workflow", wf_name)
		existing = {(t.state, t.action, t.next_state, t.allowed) for t in wf.transitions}
		added = False
		for st, act, nxt, role in transitions_spec:
			if (st, act, nxt, role) not in existing:
				wf.append(
					"transitions",
					{
						"state": st,
						"action": act,
						"next_state": nxt,
						"allowed": role,
						"allow_self_approval": 1,
					},
				)
				added = True
		if added:
			wf.save(ignore_permissions=True)


def ensure_supplier_quotation_ceo_workflow():
	wf_name = frappe.db.get_value("Workflow", {"document_type": "Supplier Quotation", "is_active": 1}, "name")
	if not wf_name:
		return
	wf = frappe.get_doc("Workflow", wf_name)
	existing_states = {s.state for s in wf.states}
	changed = False
	if "Awaiting CEO Approval" not in existing_states:
		wf.append(
			"states",
			{"state": "Awaiting CEO Approval", "doc_status": "0", "allow_edit": "CEO"},
		)
		changed = True

	# Re-route Commercial Committee -> Awaiting CEO Approval -> Approved
	for t in wf.transitions:
		if t.state == "Awaiting Commercial Committee" and t.next_state == "Approved":
			t.action = "Submit for CEO Approval"
			t.next_state = "Awaiting CEO Approval"
			changed = True

	has_ceo_trans = any(
		t.state == "Awaiting CEO Approval" and t.next_state == "Approved" and t.allowed == "CEO"
		for t in wf.transitions
	)
	if not has_ceo_trans:
		wf.append(
			"transitions",
			{
				"state": "Awaiting CEO Approval",
				"action": "Approve",
				"next_state": "Approved",
				"allowed": "CEO",
				"allow_self_approval": 1,
			},
		)
		wf.append(
			"transitions",
			{
				"state": "Awaiting CEO Approval",
				"action": "Reject",
				"next_state": "Rejected",
				"allowed": "CEO",
				"allow_self_approval": 1,
			},
		)
		changed = True

	if changed:
		wf.save(ignore_permissions=True)


def ensure_purchase_order_workflow():
	wf_name = "Purchase Order Approval"
	if frappe.db.exists("Workflow", wf_name):
		return
	wf = frappe.new_doc("Workflow")
	wf.workflow_name = wf_name
	wf.document_type = "Purchase Order"
	wf.workflow_state_field = "workflow_state"
	wf.is_active = 1
	wf.send_email_alert = 1

	for state, doc_status, allow_edit in (
		("Draft", "0", "Buyer"),
		("Awaiting User Confirmation", "0", "All"),
		("Awaiting Buyer", "0", "Buyer"),
		("Awaiting Direct Manager", "0", "Direct Manager"),
		("Awaiting Section Head", "0", "Section Head"),
		("Awaiting CEO Approval", "0", "CEO"),
		("Approved", "1", "CEO"),
		("Rejected", "0", "Buyer"),
	):
		wf.append("states", {"state": state, "doc_status": doc_status, "allow_edit": allow_edit})

	for st, act, nxt, role in (
		("Draft", "Send to End User", "Awaiting User Confirmation", "Buyer"),
		("Draft", "Send to End User", "Awaiting User Confirmation", "Purchase Manager"),
		("Awaiting User Confirmation", "Confirm Receipt / Scope", "Awaiting Buyer", "All"),
		("Awaiting Buyer", "Send to Direct Manager", "Awaiting Direct Manager", "Buyer"),
		("Awaiting Buyer", "Send to Direct Manager", "Awaiting Direct Manager", "Purchase Manager"),
		("Awaiting Direct Manager", "Send to Section Head", "Awaiting Section Head", "Direct Manager"),
		("Awaiting Direct Manager", "Reject", "Rejected", "Direct Manager"),
		("Awaiting Section Head", "Send to CEO", "Awaiting CEO Approval", "Section Head"),
		("Awaiting Section Head", "Reject", "Rejected", "Section Head"),
		("Awaiting CEO Approval", "Approve", "Approved", "CEO"),
		("Awaiting CEO Approval", "Reject", "Rejected", "CEO"),
	):
		wf.append(
			"transitions",
			{"state": st, "action": act, "next_state": nxt, "allowed": role, "allow_self_approval": 1},
		)
	wf.insert(ignore_permissions=True)


def _po_print_html(title_label: str, accent_color: str, extra_section: str) -> str:
	return f"""
<div style="font-family: 'Segoe UI', Arial, sans-serif; color: #1e293b; font-size: 12px; line-height: 1.5;">
  <div style="display:flex; justify-content:space-between; align-items:flex-start; border-bottom: 3px solid {accent_color}; padding-bottom: 12px; margin-bottom: 18px;">
    <div>
      <h1 style="margin:0; font-size:20px; color:{accent_color}; letter-spacing:0.5px;">{title_label}</h1>
      <div style="color:#64748b; font-size:11px; margin-top:2px;">{{{{ doc.company }}}}</div>
    </div>
    <div style="text-align:right;">
      <div style="font-weight:700; font-size:14px;">{{{{ doc.name }}}}</div>
      <div><strong>Date:</strong> {{{{ doc.get_formatted("transaction_date") }}}}</div>
      {{% if doc.custom_purchase_request %}}<div><strong>PR Ref:</strong> {{{{ doc.custom_purchase_request }}}}</div>{{% endif %}}
    </div>
  </div>

  <table style="width:100%; border-collapse:collapse; margin-bottom:16px;">
    <tr>
      <td style="width:50%; vertical-align:top; padding:8px; background:#f8fafc; border:1px solid #e2e8f0;">
        <div style="font-weight:700; color:{accent_color}; margin-bottom:4px;">Vendor Details</div>
        <div><strong>{{{{ doc.supplier_name or doc.supplier }}}}</strong></div>
        <div>{{{{ doc.address_display or "" }}}}</div>
      </td>
      <td style="width:50%; vertical-align:top; padding:8px; background:#f8fafc; border:1px solid #e2e8f0;">
        <div style="font-weight:700; color:{accent_color}; margin-bottom:4px;">Order Details</div>
        <div><strong>PO Type:</strong> {{{{ doc.custom_po_type or "{title_label}" }}}}</div>
        <div><strong>Required By:</strong> {{{{ doc.get_formatted("schedule_date") or "-" }}}}</div>
        <div><strong>Payment Terms:</strong> {{{{ doc.payment_terms_template or "-" }}}}</div>
      </td>
    </tr>
  </table>

  <table style="width:100%; border-collapse:collapse; margin-bottom:16px;">
    <thead>
      <tr style="background:{accent_color}; color:#ffffff;">
        <th style="padding:7px; text-align:left;">#</th>
        <th style="padding:7px; text-align:left;">Item &amp; Description</th>
        <th style="padding:7px; text-align:right;">Qty</th>
        <th style="padding:7px; text-align:left;">UOM</th>
        <th style="padding:7px; text-align:right;">Rate</th>
        <th style="padding:7px; text-align:right;">Amount</th>
      </tr>
    </thead>
    <tbody>
      {{% for row in doc.items %}}
      <tr style="border-bottom:1px solid #e2e8f0;">
        <td style="padding:6px;">{{{{ row.idx }}}}</td>
        <td style="padding:6px;"><strong>{{{{ row.item_code }}}}</strong><br><span style="color:#475569;">{{{{ row.item_name }}}}</span></td>
        <td style="padding:6px; text-align:right;">{{{{ row.get_formatted("qty") }}}}</td>
        <td style="padding:6px;">{{{{ row.uom }}}}</td>
        <td style="padding:6px; text-align:right;">{{{{ row.get_formatted("rate") }}}}</td>
        <td style="padding:6px; text-align:right;">{{{{ row.get_formatted("amount") }}}}</td>
      </tr>
      {{% endfor %}}
    </tbody>
  </table>

  <div style="display:flex; justify-content:flex-end; margin-bottom:16px;">
    <table style="width:42%; border-collapse:collapse;">
      <tr><td style="padding:4px 8px;">Net Total</td><td style="padding:4px 8px; text-align:right;">{{{{ doc.get_formatted("net_total") }}}}</td></tr>
      <tr><td style="padding:4px 8px;">Taxes</td><td style="padding:4px 8px; text-align:right;">{{{{ doc.get_formatted("total_taxes_and_charges") }}}}</td></tr>
      <tr style="border-top:2px solid {accent_color}; font-weight:700; font-size:13px;">
        <td style="padding:6px 8px;">Grand Total</td>
        <td style="padding:6px 8px; text-align:right;">{{{{ doc.get_formatted("grand_total") }}}}</td>
      </tr>
    </table>
  </div>

  {extra_section}

  {{% if doc.terms %}}
  <div style="margin-top:12px; padding:10px; border:1px solid #e2e8f0; background:#f8fafc;">
    <div style="font-weight:700; margin-bottom:4px;">Terms &amp; Conditions</div>
    <div>{{{{ doc.terms }}}}</div>
  </div>
  {{% endif %}}

  <div style="display:flex; justify-content:space-between; margin-top:32px; padding-top:12px; border-top:1px dashed #cbd5e1;">
    <div><strong>Prepared By:</strong><br>{{{{ doc.owner }}}}</div>
    <div><strong>Authorized Approval:</strong><br>CEO / Procurement</div>
  </div>
</div>
"""


def ensure_purchase_order_print_formats():
	formats = [
		(
			"PO Service",
			"SERVICE PURCHASE ORDER",
			"#0f766e",
			"<div style='margin-bottom:8px;'><strong>Scope of Service &amp; SLA:</strong> Confirmed by End User prior to final approval.</div>",
		),
		(
			"PO Material",
			"MATERIAL PURCHASE ORDER",
			"#1d4ed8",
			"<div style='margin-bottom:8px;'><strong>Delivery &amp; Inspection:</strong> Goods subject to warehouse receipt inspection.</div>",
		),
		(
			"Contract",
			"PROCUREMENT CONTRACT / AGREEMENT",
			"#7c2d12",
			"<div style='margin-bottom:8px;'><strong>Contractual Governance:</strong> Governed by attached master contract terms and schedules.</div>",
		),
	]
	for pf_name, title_label, color, extra in formats:
		html = _po_print_html(title_label, color, extra)
		if frappe.db.exists("Print Format", pf_name):
			frappe.db.set_value("Print Format", pf_name, "html", html, update_modified=False)
		else:
			frappe.get_doc(
				{
					"doctype": "Print Format",
					"name": pf_name,
					"doc_type": "Purchase Order",
					"module": "Jabeen",
					"standard": "No",
					"custom_format": 1,
					"print_format_type": "Jinja",
					"html": html,
				}
			).insert(ignore_permissions=True)
