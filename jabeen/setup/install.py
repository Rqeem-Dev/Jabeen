"""Installation and migration hooks for Jabeen app-owned customizations."""

import frappe
from frappe import _

from jabeen.setup.custom_fields import APP_MODULE, APP_OWNED_CUSTOM_FIELDS
from jabeen.setup.property_setters import APP_OWNED_PROPERTY_SETTERS

DEFAULT_SERVICE_TYPES = [
	{
		"service_type_name": "Finance",
		"description": "Centralized Finance services (Accounting, Reconciliation, Reporting, VAT).",
	},
	{
		"service_type_name": "HR",
		"description": "Centralized Human Resources & Payroll services.",
	},
	{
		"service_type_name": "Procurement",
		"description": "Centralized Procurement & Vendor Management services.",
	},
	{
		"service_type_name": "Technical",
		"description": "Technical & IT services provided by Rqeem.",
	},
]


def after_install():
	"""Sync app-owned metadata and seed initial Service Types on fresh install."""
	sync_custom_fields()
	sync_property_setters()
	seed_default_service_types()
	seed_cities()
	seed_business_trip_policies()
	ensure_business_trip_workflow()
	ensure_overtime_request_permlevels()
	ensure_procurement_roles_and_permissions()
	ensure_service_desktop_icon_in_layouts()


def after_migrate():
	"""Idempotently synchronize app-owned Custom Fields and Property Setters."""
	migrate_legacy_service_types_and_settings()
	cleanup_obsolete_metadata()
	sync_custom_fields()
	sync_property_setters()
	seed_default_service_types()
	seed_cities()
	seed_business_trip_policies()
	ensure_business_trip_workflow()
	ensure_overtime_request_permlevels()
	ensure_procurement_roles_and_permissions()
	ensure_service_desktop_icon_in_layouts()


def migrate_legacy_service_types_and_settings():
	"""Preserve data from Internal Service Type / Internal Service Settings before removing old DocTypes."""
	if frappe.db.exists("DocType", "Internal Service Type") and frappe.db.exists("DocType", "Service Type"):
		for row in frappe.get_all(
			"Internal Service Type",
			fields=["service_type_name", "is_active", "description"],
		):
			if not frappe.db.exists("Service Type", row.service_type_name):
				frappe.get_doc(
					{
						"doctype": "Service Type",
						"service_type_name": row.service_type_name,
						"is_active": row.is_active,
						"description": row.description,
					}
				).insert(ignore_permissions=True)

	if frappe.db.exists("DocType", "Internal Service Settings") and frappe.db.exists("DocType", "SLA Settings"):
		old_settings = frappe.get_doc("Internal Service Settings")
		new_settings = frappe.get_doc("SLA Settings")
		if not new_settings.service_type_mappings and not new_settings.service_items:
			new_settings.require_purchase_invoice_for_vendor_cost = (
				old_settings.require_purchase_invoice_for_vendor_cost
			)
			for m in old_settings.service_type_mappings:
				new_settings.append(
					"service_type_mappings",
					{
						"service_type": m.service_type,
						"requesting_company": m.requesting_company,
						"providing_company": m.providing_company,
						"is_active": m.is_active,
					},
				)
			for item in old_settings.service_items:
				new_settings.append(
					"service_items",
					{
						"service_type": item.service_type,
						"item_code": item.item_code,
						"item_name": item.item_name,
						"execution_type": item.execution_type,
						"rate": item.rate,
						"margin_percentage": item.margin_percentage,
						"department": item.department,
						"assignee": item.assignee,
						"is_active": item.is_active,
					},
				)
			new_settings.save(ignore_permissions=True)


def cleanup_obsolete_metadata():
	"""Remove obsolete app-owned Custom Fields, Property Setters, and retired DocTypes."""
	expected_cf = {
		(dt, field["fieldname"])
		for dt, fields in APP_OWNED_CUSTOM_FIELDS.items()
		for field in fields
	}
	for cf in frappe.get_all("Custom Field", filters={"module": APP_MODULE}, fields=["name", "dt", "fieldname"]):
		if (cf.dt, cf.fieldname) not in expected_cf:
			frappe.delete_doc("Custom Field", cf.name, ignore_permissions=True, force=True)

	expected_ps = {
		(ps["doc_type"], ps.get("field_name"), ps["property"])
		for ps in APP_OWNED_PROPERTY_SETTERS
	}
	for ps in frappe.get_all(
		"Property Setter",
		filters={"module": APP_MODULE},
		fields=["name", "doc_type", "field_name", "property"],
	):
		if (ps.doc_type, ps.field_name, ps.property) not in expected_ps:
			frappe.delete_doc("Property Setter", ps.name, ignore_permissions=True, force=True)

	for obsolete_dt in ("Internal Service", "Internal Service Item", "Internal Service Type", "Internal Service Settings"):
		if frappe.db.exists("DocType", obsolete_dt):
			frappe.delete_doc("DocType", obsolete_dt, ignore_permissions=True, force=True)

	if frappe.db.exists("Report", "Internal Service Summary"):
		frappe.delete_doc("Report", "Internal Service Summary", ignore_permissions=True, force=True)

	if frappe.db.exists("Module Def", "Internal Service"):
		frappe.delete_doc("Module Def", "Internal Service", ignore_permissions=True, force=True)

	if frappe.db.exists("Workspace", "Dashboard"):
		frappe.delete_doc("Workspace", "Dashboard", ignore_permissions=True, force=True)


def sync_custom_fields():
	"""Create or update registered Custom Fields without overwriting non-app fields."""
	for doctype, fields in APP_OWNED_CUSTOM_FIELDS.items():
		for field_def in fields:
			_upsert_custom_field(doctype, field_def)


def _upsert_custom_field(doctype: str, field_def: dict):
	fieldname = field_def["fieldname"]
	existing_name = frappe.db.get_value(
		"Custom Field",
		{"dt": doctype, "fieldname": fieldname},
		"name",
	)

	if existing_name:
		doc = frappe.get_doc("Custom Field", existing_name)
		if doc.module != APP_MODULE:
			frappe.throw(
				_(
					"Custom Field {0}.{1} already exists and belongs to module {2}. "
					"Resolve the conflict manually before installing {3}."
				).format(doctype, fieldname, doc.module or _("None"), APP_MODULE)
			)

		changed = False
		for key, value in field_def.items():
			if doc.get(key) != value:
				doc.set(key, value)
				changed = True
		if changed:
			doc.save(ignore_permissions=True)
	else:
		doc = frappe.get_doc({"doctype": "Custom Field", "dt": doctype, **field_def})
		doc.insert(ignore_permissions=True)


def sync_property_setters():
	"""Create or update registered Property Setters without overwriting non-app customizations."""
	for ps_def in APP_OWNED_PROPERTY_SETTERS:
		_upsert_property_setter(ps_def)


def _upsert_property_setter(ps_def: dict):
	filters = {
		"doc_type": ps_def["doc_type"],
		"field_name": ps_def.get("field_name"),
		"property": ps_def["property"],
	}
	existing_name = frappe.db.get_value("Property Setter", filters, "name")

	if existing_name:
		doc = frappe.get_doc("Property Setter", existing_name)
		if doc.module != APP_MODULE:
			frappe.throw(
				_(
					"Property Setter {0} already exists and belongs to module {1}. "
					"Resolve the conflict manually before installing {2}."
				).format(existing_name, doc.module or _("None"), APP_MODULE)
			)

		changed = False
		for key in ("value", "property_type", "doctype_or_field", "module"):
			if doc.get(key) != ps_def.get(key):
				doc.set(key, ps_def.get(key))
				changed = True
		if changed:
			doc.save(ignore_permissions=True)
	else:
		doc = frappe.get_doc({"doctype": "Property Setter", "is_system_generated": 0, **ps_def})
		doc.insert(ignore_permissions=True)


def seed_default_service_types():
	"""Create default Service Types if none exist yet."""
	if frappe.db.count("Service Type") > 0:
		return

	for item in DEFAULT_SERVICE_TYPES:
		if not frappe.db.exists("Service Type", item["service_type_name"]):
			frappe.get_doc(
				{
					"doctype": "Service Type",
					"service_type_name": item["service_type_name"],
					"description": item["description"],
					"is_active": 1,
				}
			).insert(ignore_permissions=True)


def ensure_service_desktop_icon_in_layouts():
	"""Ensure the Service Desktop Icon is included in existing users' saved Desktop Layouts."""
	import json

	from frappe.desk.doctype.desktop_icon.desktop_icon import clear_every_users_desktop_icons

	if not frappe.db.exists("Desktop Icon", "Service") or not frappe.db.exists("DocType", "Desktop Layout"):
		return

	icon_doc = frappe.get_doc("Desktop Icon", "Service")
	icon_entry = {
		"label": icon_doc.label,
		"bg_color": icon_doc.bg_color,
		"link": icon_doc.link,
		"link_type": icon_doc.link_type,
		"app": icon_doc.app,
		"icon_type": icon_doc.icon_type,
		"parent_icon": icon_doc.parent_icon,
		"icon": icon_doc.icon,
		"link_to": icon_doc.link_to,
		"idx": icon_doc.idx,
		"standard": icon_doc.standard,
		"logo_url": icon_doc.logo_url,
		"hidden": icon_doc.hidden,
		"name": icon_doc.name,
		"restrict_removal": icon_doc.restrict_removal,
		"icon_image": icon_doc.icon_image,
		"child_icons": [],
	}

	for layout_name in frappe.get_all("Desktop Layout", pluck="name"):
		layout_doc = frappe.get_doc("Desktop Layout", layout_name)
		if not layout_doc.layout:
			continue
		try:
			items = json.loads(layout_doc.layout)
		except Exception:
			continue
		if not isinstance(items, list):
			continue
		if not any(i.get("name") == "Service" or i.get("label") == "Service" for i in items):
			items.append(icon_entry)
			layout_doc.layout = json.dumps(items)
			layout_doc.save(ignore_permissions=True)

	clear_every_users_desktop_icons()


def seed_cities():
	"""Idempotently seed City Master records from bundled setup/data/cities.json."""
	import json
	import os

	if not frappe.db.exists("DocType", "City"):
		return

	data_path = os.path.join(os.path.dirname(__file__), "data", "cities.json")
	if not os.path.exists(data_path):
		return

	with open(data_path, encoding="utf-8") as f:
		country_cities = json.load(f)

	valid_countries = set(frappe.get_all("Country", pluck="name"))
	existing = {
		(r.city_name, r.country)
		for r in frappe.get_all("City", fields=["city_name", "country"])
	}

	for country, cities in country_cities.items():
		if country not in valid_countries:
			continue
		for city_name in cities:
			city_clean = (city_name or "").strip()
			if not city_clean or (city_clean, country) in existing:
				continue
			doc = frappe.get_doc(
				{
					"doctype": "City",
					"city_name": city_clean,
					"country": country,
					"is_active": 1,
				}
			)
			doc.insert(ignore_permissions=True)
			existing.add((city_clean, country))


def seed_business_trip_policies():
	"""Seed default Business Trip Allowance and Rest Days policies in Payroll Settings if empty."""
	if not frappe.db.exists("DocType", "Business Trip Allowance Policy") or not frappe.db.exists(
		"DocType", "Business Trip Rest Days Policy"
	):
		return

	ps = frappe.get_doc("Payroll Settings")
	changed = False

	if frappe.db.exists("DocType", "Business Trip Component Mapping") and not ps.get(
		"business_trip_component_mappings"
	):
		default_claim_type = "Travel" if frappe.db.exists("Expense Claim Type", "Travel") else None
		component_presets = [
			("Per Diem", "Business Trip Per Diem", default_claim_type),
			("Ticket", "Business Trip Ticket", default_claim_type),
			("Other Allowance", "Business Trip Other Allowance", default_claim_type),
			("Other Deduction", "Business Trip Other Deduction", default_claim_type),
		]
		for category, comp_name, claim_type in component_presets:
			if frappe.db.exists("Salary Component", comp_name):
				ps.append(
					"business_trip_component_mappings",
					{
						"component_category": category,
						"salary_component": comp_name,
						"expense_claim_type": claim_type,
					},
				)
				changed = True

	if not ps.get("business_trip_allowance_policies"):
		allowance_presets = [
			("Chief Executive Officer", 0, "Business", 1500, 3500),
			("Managing Director", 0, "Business", 1500, 3500),
			("General Manager", 0, "Business", 1400, 3300),
			("Advisor", 0, "Business", 1400, 3300),
			("Manager", 0, "Business", 1300, 3000),
			("HR Manager", 0, "Business", 1300, 3000),
			("Finance Manager", 0, "Business", 1300, 3000),
			("Section Head", 0, "Business", 1200, 2700),
			("Supervisor", 0, "Economy", 1100, 2300),
			("Specialist", 0, "Economy", 1100, 2300),
			(None, 1, "Economy", 950, 1550),
		]
		for desig, is_default, ticket_class, dom, intl in allowance_presets:
			if desig and not frappe.db.exists("Designation", desig):
				continue
			ps.append(
				"business_trip_allowance_policies",
				{
					"designation": desig,
					"is_default": is_default,
					"ticket_class": ticket_class,
					"domestic_allowance": dom,
					"international_allowance": intl,
				},
			)
		changed = True

	if not ps.get("business_trip_rest_days_policies"):
		rest_days_presets = [
			("Saudi Arabia", 1, 1),
			# GCC & Arab Countries
			("United Arab Emirates", 2, 1),
			("Kuwait", 2, 1),
			("Bahrain", 2, 1),
			("Qatar", 2, 1),
			("Oman", 2, 1),
			("Jordan", 2, 1),
			("Egypt", 2, 1),
			# Asia, Europe & UK
			("United Kingdom", 2, 2),
			("Germany", 2, 2),
			("France", 2, 2),
			("Italy", 2, 2),
			("Spain", 2, 2),
			("Switzerland", 2, 2),
			("Turkey", 2, 2),
			("India", 2, 2),
			("Malaysia", 2, 2),
			("Singapore", 2, 2),
			("South Korea", 2, 2),
			# Americas, China, Australia, Japan, Hong Kong
			("United States", 2, 3),
			("Canada", 2, 3),
			("Brazil", 2, 3),
			("China", 2, 3),
			("Australia", 2, 3),
			("Japan", 2, 3),
			("Hong Kong", 2, 3),
		]
		for country, rest_days, travel_days in rest_days_presets:
			if not frappe.db.exists("Country", country):
				continue
			ps.append(
				"business_trip_rest_days_policies",
				{
					"country": country,
					"rest_days": rest_days,
					"travel_days": travel_days,
				},
			)
		changed = True

	if changed:
		ps.save(ignore_permissions=True)


def ensure_business_trip_workflow():
	"""Idempotently create/sync Business Trip Approval workflow matching Overtime Request Approval."""
	if not frappe.db.exists("DocType", "Business Trip"):
		return

	states = [
		("Draft", "0", "All", ""),
		("Awaiting Direct Manager", "0", "Direct Manager", "Warning"),
		("Awaiting Sector Manager", "0", "Sector Manager", "Warning"),
		("Awaiting HR Officer", "0", "HR Officer", "Warning"),
		("Awaiting HR Manager", "0", "HR Manager", "Warning"),
		("Awaiting CEO", "0", "CEO", "Warning"),
		("Approved", "1", "CEO", "Success"),
		("Rejected", "0", "Employee", "Danger"),
	]
	for state_name, _, _, style in states:
		if not frappe.db.exists("Workflow State", state_name):
			frappe.get_doc(
				{
					"doctype": "Workflow State",
					"workflow_state_name": state_name,
					"style": style,
				}
			).insert(ignore_permissions=True)

	for action_name in ("Submit", "Approve", "Reject"):
		if not frappe.db.exists("Workflow Action Master", action_name):
			frappe.get_doc(
				{
					"doctype": "Workflow Action Master",
					"workflow_action_name": action_name,
				}
			).insert(ignore_permissions=True)

	transitions_def = [
		{
			"state": "Draft",
			"action": "Submit",
			"next_state": "Awaiting Direct Manager",
			"allowed": "All",
		},
		{
			"state": "Awaiting Direct Manager",
			"action": "Approve",
			"next_state": "Awaiting Sector Manager",
			"allowed": "Direct Manager",
			"condition": 'has_department_approver(doc, "Sector Manager")',
		},
		{
			"state": "Awaiting Direct Manager",
			"action": "Approve",
			"next_state": "Awaiting HR Officer",
			"allowed": "Direct Manager",
			"condition": 'not has_department_approver(doc, "Sector Manager")',
		},
		{
			"state": "Awaiting Sector Manager",
			"action": "Approve",
			"next_state": "Awaiting HR Officer",
			"allowed": "Sector Manager",
		},
		{
			"state": "Awaiting HR Officer",
			"action": "Approve",
			"next_state": "Awaiting HR Manager",
			"allowed": "HR Officer",
		},
		{
			"state": "Awaiting HR Manager",
			"action": "Approve",
			"next_state": "Awaiting CEO",
			"allowed": "HR Manager",
		},
		{
			"state": "Awaiting CEO",
			"action": "Approve",
			"next_state": "Approved",
			"allowed": "CEO",
		},
		{
			"state": "Awaiting Direct Manager",
			"action": "Reject",
			"next_state": "Rejected",
			"allowed": "Direct Manager",
		},
		{
			"state": "Awaiting Sector Manager",
			"action": "Reject",
			"next_state": "Rejected",
			"allowed": "Sector Manager",
		},
		{
			"state": "Awaiting HR Officer",
			"action": "Reject",
			"next_state": "Rejected",
			"allowed": "HR Officer",
		},
		{
			"state": "Awaiting HR Manager",
			"action": "Reject",
			"next_state": "Rejected",
			"allowed": "HR Manager",
		},
		{
			"state": "Awaiting CEO",
			"action": "Reject",
			"next_state": "Rejected",
			"allowed": "CEO",
		},
	]

	if frappe.db.exists("Workflow", "Business Trip Approval"):
		wf = frappe.get_doc("Workflow", "Business Trip Approval")
		changed = False
		for s in wf.states:
			if s.state == "Draft" and s.allow_edit != "All":
				s.allow_edit = "All"
				changed = True
		for t in wf.transitions:
			if t.state == "Draft" and t.action == "Submit" and t.allowed != "All":
				t.allowed = "All"
				changed = True
		if changed:
			wf.save(ignore_permissions=True)
		return

	wf = frappe.get_doc(
		{
			"doctype": "Workflow",
			"workflow_name": "Business Trip Approval",
			"document_type": "Business Trip",
			"is_active": 1,
			"send_email_alert": 1,
			"workflow_state_field": "workflow_state",
			"states": [
				{
					"state": state,
					"doc_status": doc_status,
					"allow_edit": allow_edit,
				}
				for state, doc_status, allow_edit, _ in states
			],
			"transitions": transitions_def,
		}
	)
	wf.insert(ignore_permissions=True)


def ensure_overtime_request_permlevels():
	"""Configure permlevel 2 on Overtime Request so Posting Date is read-only for non-HR and editable for HR."""
	from frappe.permissions import add_permission, update_permission_property

	if not frappe.db.exists("DocType", "Overtime Request"):
		return

	for role_name, can_write in (
		("Employee", 0),
		("Direct Manager", 0),
		("Sector Manager", 0),
		("CEO", 0),
		("HR Officer", 1),
		("HR Manager", 1),
		("System Manager", 1),
	):
		if not frappe.db.exists("Role", role_name):
			continue
		if not frappe.db.exists("Custom DocPerm", {"parent": "Overtime Request", "role": role_name, "permlevel": 2}):
			add_permission("Overtime Request", role_name, 2)
		update_permission_property("Overtime Request", role_name, 2, "read", 1)
		update_permission_property("Overtime Request", role_name, 2, "write", can_write)


def ensure_procurement_roles_and_permissions():
	"""Idempotently create Finance Specialist / Section Head / Buyer roles and Material Request role permissions."""
	from frappe.permissions import add_permission, update_permission_property

	for role_name in ("Finance Specialist", "Section Head", "Buyer"):
		if not frappe.db.exists("Role", role_name):
			frappe.get_doc({"doctype": "Role", "role_name": role_name, "desk_access": 1}).insert(
				ignore_permissions=True
			)

	for role_name, submit_perm in (
		("Direct Manager", 0),
		("Finance Specialist", 0),
		("Accounts Manager", 0),
		("Section Head", 1),
		("Buyer", 0),
	):
		if not frappe.db.exists("Custom DocPerm", {"parent": "Material Request", "role": role_name, "permlevel": 0}):
			add_permission("Material Request", role_name, 0)
		update_permission_property("Material Request", role_name, 0, "read", 1)
		update_permission_property("Material Request", role_name, 0, "write", 1)
		if submit_perm:
			update_permission_property("Material Request", role_name, 0, "submit", 1)
