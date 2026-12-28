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
	ensure_overtime_request_permlevels()
	ensure_procurement_roles_and_permissions()
	ensure_ess_role()
	ensure_service_desktop_icon_in_layouts()
	seed_hr_settings_allowed_countries()
	configure_job_application_web_form()
	seed_employee_types_and_levels()
	ensure_supplier_quotation_field_order()
	ensure_supplier_field_order()
	ensure_rfq_field_order()
	ensure_purchase_order_field_order()
	ensure_employee_advance_field_order()
	seed_sport_club_masters()
	from jabeen.setup.procurement_setup import sync_procurement_workflows_and_prints

	sync_procurement_workflows_and_prints()


def after_migrate():
	"""Idempotently synchronize app-owned Custom Fields and Property Setters."""
	migrate_legacy_service_types_and_settings()
	cleanup_obsolete_metadata()
	sync_custom_fields()
	sync_property_setters()
	seed_default_service_types()
	seed_cities()
	ensure_overtime_request_permlevels()
	ensure_procurement_roles_and_permissions()
	ensure_ess_role()
	ensure_service_desktop_icon_in_layouts()
	seed_hr_settings_allowed_countries()
	configure_job_application_web_form()
	seed_employee_types_and_levels()
	ensure_supplier_quotation_field_order()
	ensure_supplier_field_order()
	ensure_rfq_field_order()
	ensure_purchase_order_field_order()
	ensure_employee_advance_field_order()
	seed_sport_club_masters()
	from jabeen.setup.procurement_setup import sync_procurement_workflows_and_prints

	sync_procurement_workflows_and_prints()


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

	if frappe.db.exists("DocType", "Internal Service Settings") and frappe.db.exists(
		"DocType", "SLA Settings"
	):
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
		(dt, field["fieldname"]) for dt, fields in APP_OWNED_CUSTOM_FIELDS.items() for field in fields
	}
	for cf in frappe.get_all(
		"Custom Field", filters={"module": APP_MODULE}, fields=["name", "dt", "fieldname"]
	):
		if (cf.dt, cf.fieldname) not in expected_cf:
			frappe.delete_doc("Custom Field", cf.name, ignore_permissions=True, force=True)

	expected_ps = {
		(ps["doc_type"], ps.get("field_name"), ps["property"]) for ps in APP_OWNED_PROPERTY_SETTERS
	}
	expected_ps.add(("Supplier Quotation", None, "field_order"))
	expected_ps.add(("Supplier", None, "field_order"))
	expected_ps.add(("Request for Quotation", None, "field_order"))
	expected_ps.add(("Purchase Order", None, "field_order"))
	expected_ps.add(("Employee Advance", None, "field_order"))
	for ps in frappe.get_all(
		"Property Setter",
		filters={"module": APP_MODULE},
		fields=["name", "doc_type", "field_name", "property"],
	):
		if (ps.doc_type, ps.field_name, ps.property) not in expected_ps:
			frappe.delete_doc("Property Setter", ps.name, ignore_permissions=True, force=True)

	for obsolete_dt in (
		"Internal Service",
		"Internal Service Item",
		"Internal Service Type",
		"Internal Service Settings",
	):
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


def ensure_ess_role():
	"""Ensure the Employee Self Service role exists."""
	if not frappe.db.exists("Role", "Employee Self Service"):
		frappe.get_doc({"doctype": "Role", "role_name": "Employee Self Service", "desk_access": 1}).insert(
			ignore_permissions=True
		)


def ensure_service_desktop_icon_in_layouts():
	"""Ensure Service and ESS Desktop Icons are included in existing users' saved Desktop Layouts."""
	import json

	from frappe.desk.doctype.desktop_icon.desktop_icon import clear_every_users_desktop_icons

	if not frappe.db.exists("DocType", "Desktop Layout"):
		return

	icon_entries = []
	for icon_name in ("Service", "ESS"):
		if not frappe.db.exists("Desktop Icon", icon_name):
			continue
		icon_doc = frappe.get_doc("Desktop Icon", icon_name)
		icon_entries.append(
			{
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
		)

	if not icon_entries:
		return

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
		changed = False
		for entry in icon_entries:
			match_idx = next(
				(
					idx
					for idx, i in enumerate(items)
					if i.get("name") == entry["name"] or i.get("label") == entry["label"]
				),
				None,
			)
			if match_idx is None:
				items.append(entry)
				changed = True
			elif any(
				items[match_idx].get(k) != entry.get(k)
				for k in ("link_type", "link_to", "icon", "label", "logo_url", "icon_image")
			):
				items[match_idx] = {**items[match_idx], **entry}
				changed = True
		if changed:
			layout_doc.layout = json.dumps(items)
			layout_doc.save(ignore_permissions=True)

	clear_every_users_desktop_icons()


def seed_cities():
	"""Idempotently seed City Master records from bundled setup/data/cities.json."""
	import json
	import os

	if not frappe.db.exists("DocType", "City") or frappe.db.count("City") > 0:
		return

	data_path = os.path.join(os.path.dirname(__file__), "data", "cities.json")
	if not os.path.exists(data_path):
		return

	with open(data_path, encoding="utf-8") as f:
		country_cities = json.load(f)

	valid_countries = set(frappe.get_all("Country", pluck="name"))
	existing = {(r.city_name, r.country) for r in frappe.get_all("City", fields=["city_name", "country"])}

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
		if not frappe.db.exists(
			"Custom DocPerm", {"parent": "Overtime Request", "role": role_name, "permlevel": 2}
		):
			add_permission("Overtime Request", role_name, 2)
		update_permission_property("Overtime Request", role_name, 2, "read", 1)
		update_permission_property("Overtime Request", role_name, 2, "write", can_write)


def ensure_procurement_roles_and_permissions():
	"""Idempotently create Finance Specialist / Section Head / Buyer roles and Material Request role permissions."""
	from frappe.permissions import add_permission, update_permission_property

	for role_name in ("Finance Specialist", "Section Head", "Buyer", "Accounts Officer"):
		if not frappe.db.exists("Role", role_name):
			frappe.get_doc({"doctype": "Role", "role_name": role_name, "desk_access": 1}).insert(
				ignore_permissions=True
			)

	for dt in ("Material Request", "Purchase Order"):
		for role_name, submit_perm in (
			("Direct Manager", 0),
			("Finance Specialist", 0),
			("Accounts Manager", 0),
			("Section Head", 1),
			("Buyer", 0),
		):
			if not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": role_name, "permlevel": 0}):
				add_permission(dt, role_name, 0)
			update_permission_property(dt, role_name, 0, "read", 1)
			update_permission_property(dt, role_name, 0, "write", 1)
			if dt == "Purchase Order" and role_name == "Buyer":
				update_permission_property(dt, role_name, 0, "create", 1)
			if submit_perm:
				update_permission_property(dt, role_name, 0, "submit", 1)

	for role_name in ("Accounts Officer", "Buyer"):
		if not frappe.db.exists("Custom DocPerm", {"parent": "Item", "role": role_name, "permlevel": 0}):
			add_permission("Item", role_name, 0)
		update_permission_property("Item", role_name, 0, "read", 1)
		update_permission_property("Item", role_name, 0, "write", 1)
		update_permission_property("Item", role_name, 0, "create", 1)


def seed_hr_settings_allowed_countries():
	"""Seed default GCC countries in HR Settings if none are configured yet."""
	from jabeen.services.recruitment_manager import DEFAULT_GCC_COUNTRIES

	if not frappe.db.exists("DocType", "HR Settings"):
		return

	hr_settings = frappe.get_doc("HR Settings")
	if not hr_settings.meta.has_field("custom_allowed_applicant_countries"):
		return

	if not hr_settings.get("custom_allowed_applicant_countries"):
		hr_settings.custom_enable_non_gcc_auto_reject = 1
		for country in DEFAULT_GCC_COUNTRIES:
			if frappe.db.exists("Country", country):
				hr_settings.append("custom_allowed_applicant_countries", {"country": country})
		hr_settings.save(ignore_permissions=True)


def configure_job_application_web_form():
	"""Make resume_attachment mandatory and hide salary fields on the Job Application Web Form in DB."""
	if not frappe.db.exists("Web Form", "job-application"):
		return

	fields = frappe.get_all(
		"Web Form Field",
		filters={"parent": "job-application", "parenttype": "Web Form"},
		fields=["name", "fieldname", "fieldtype", "label", "reqd", "hidden"],
		order_by="idx asc",
	)
	salary_section_active = False
	changed = False

	for field in fields:
		if field.fieldname == "resume_attachment" and not field.reqd:
			frappe.db.set_value("Web Form Field", field.name, "reqd", 1, update_modified=False)
			changed = True

		if field.fieldtype == "Section Break":
			salary_section_active = field.label == "Expected Salary Range per month"
			if salary_section_active and not field.hidden:
				frappe.db.set_value("Web Form Field", field.name, "hidden", 1, update_modified=False)
				changed = True
		elif salary_section_active or field.fieldname in ("currency", "lower_range", "upper_range"):
			if not field.hidden:
				frappe.db.set_value("Web Form Field", field.name, "hidden", 1, update_modified=False)
				changed = True

	if changed:
		frappe.clear_cache(doctype="Web Form")


def seed_employee_types_and_levels():
	"""Seed the 3 Employee Types and 5 Levels from the Position/Grading specification."""
	if frappe.db.exists("DocType", "Employee Type"):
		for name in (
			"Saudi Employees",
			"Eastern Province and Arab Employees",
			"Foreign Employees",
		):
			if not frappe.db.exists("Employee Type", name):
				frappe.get_doc({"doctype": "Employee Type", "employee_type_name": name}).insert(
					ignore_permissions=True
				)

	if frappe.db.exists("DocType", "Level"):
		levels = [
			(1, "Chief Executive Officer", "الرئيس التنفيذي"),
			(2, "General Managers / Consultants", "مدراء العموم / المستشارين"),
			(3, "Department Directors", "مدراء الإدارات"),
			(4, "Section Heads", "رؤساء الأقسام"),
			(
				5,
				"Supervisors, Managers, Specialists & Coordinators",
				"مشرف - مدير مشروع - مدير حساب - أخصائي أول - أخصائي - منسق",
			),
			(6, "Vice President", "نائب الرئيس"),
			(
				7,
				"Diploma holders, technicians, custodians and messengers",
				"حملة الدبلوم والفنيين والحراس والمراسلين",
			),
		]
		for num, name_en, name_ar in levels:
			if not frappe.db.exists("Level", name_en):
				frappe.get_doc(
					{
						"doctype": "Level",
						"level_number": num,
						"level_name": name_en,
						"level_name_ar": name_ar,
					}
				).insert(ignore_permissions=True)


def ensure_purchase_order_field_order():
	"""Keep End User and Purchase Request inside More Info tab on Purchase Order."""
	import json

	if not frappe.db.exists("DocType", "Purchase Order"):
		return

	meta = frappe.get_meta("Purchase Order")
	move_fields = [
		f
		for f in (
			"custom_end_user",
			"custom_purchase_request",
			"custom_supplier_quotation",
			"custom_request_for_quotation",
		)
		if meta.has_field(f)
	]
	if not move_fields:
		return

	base_order = [f.fieldname for f in meta.fields if f.fieldname not in move_fields]
	if "amended_from" in base_order:
		pos = base_order.index("amended_from") + 1
		new_order = base_order[:pos] + move_fields + base_order[pos:]
	elif "more_info_tab" in base_order:
		pos = base_order.index("more_info_tab") + 1
		new_order = base_order[:pos] + move_fields + base_order[pos:]
	else:
		new_order = base_order + move_fields

	ps_name = frappe.db.get_value(
		"Property Setter", {"doc_type": "Purchase Order", "property": "field_order"}
	)
	serialized = json.dumps(new_order)
	if ps_name:
		if frappe.db.get_value("Property Setter", ps_name, "value") != serialized:
			frappe.db.set_value("Property Setter", ps_name, "value", serialized)
	else:
		frappe.get_doc(
			{
				"doctype": "Property Setter",
				"doctype_or_field": "DocType",
				"doc_type": "Purchase Order",
				"property": "field_order",
				"property_type": "Data",
				"value": serialized,
				"module": APP_MODULE,
			}
		).insert(ignore_permissions=True)
	frappe.clear_cache(doctype="Purchase Order")


def ensure_rfq_field_order():
	"""Keep Valid Till after Required By and Payment Terms Template to the right of Incoterm on RFQ."""
	import json

	if not frappe.db.exists("DocType", "Request for Quotation"):
		return

	meta = frappe.get_meta("Request for Quotation")
	if not meta.has_field("custom_valid_till"):
		return

	top_fields = [f for f in ("custom_valid_till", "custom_deadline_reminder_sent") if meta.has_field(f)]
	terms_right_fields = [
		f
		for f in ("custom_terms_col_break", "custom_payment_terms_template", "custom_terms_editor_section")
		if meta.has_field(f)
	]
	managed = top_fields + terms_right_fields
	base_order = [f.fieldname for f in meta.fields if f.fieldname not in managed]

	if "schedule_date" in base_order:
		pos = base_order.index("schedule_date") + 1
		base_order = base_order[:pos] + top_fields + base_order[pos:]
	else:
		base_order = base_order + top_fields

	if terms_right_fields:
		if "terms" in base_order:
			pos = base_order.index("terms")
			base_order = base_order[:pos] + terms_right_fields + base_order[pos:]
		elif "tc_name" in base_order:
			pos = base_order.index("tc_name") + 1
			base_order = base_order[:pos] + terms_right_fields + base_order[pos:]
		else:
			base_order = base_order + terms_right_fields

	new_order = base_order

	ps_name = frappe.db.get_value(
		"Property Setter", {"doc_type": "Request for Quotation", "property": "field_order"}
	)
	serialized = json.dumps(new_order)
	if ps_name:
		if frappe.db.get_value("Property Setter", ps_name, "value") != serialized:
			frappe.db.set_value("Property Setter", ps_name, "value", serialized)
	else:
		frappe.get_doc(
			{
				"doctype": "Property Setter",
				"doctype_or_field": "DocType",
				"doc_type": "Request for Quotation",
				"property": "field_order",
				"property_type": "Data",
				"value": serialized,
				"module": APP_MODULE,
			}
		).insert(ignore_permissions=True)
	frappe.clear_cache(doctype="Request for Quotation")


def ensure_supplier_field_order():
	"""Keep Supplier Onboarding section inside Portal Users tab before More Info."""
	import json

	if not frappe.db.exists("DocType", "Supplier"):
		return

	onb_fields = [
		"custom_onboarding_section",
		"custom_onboarding_template",
		"custom_onboarding_uploads",
	]
	meta = frappe.get_meta("Supplier")
	base_order = [f.fieldname for f in meta.fields if f.fieldname not in onb_fields]
	existing_onb = [f for f in onb_fields if meta.has_field(f)]
	if not existing_onb:
		return

	if "more_info_tab" in base_order:
		pos = base_order.index("more_info_tab")
		new_order = base_order[:pos] + existing_onb + base_order[pos:]
	elif "portal_users" in base_order:
		pos = base_order.index("portal_users") + 1
		new_order = base_order[:pos] + existing_onb + base_order[pos:]
	else:
		new_order = base_order + existing_onb

	ps_name = frappe.db.get_value("Property Setter", {"doc_type": "Supplier", "property": "field_order"})
	serialized = json.dumps(new_order)
	if ps_name:
		if frappe.db.get_value("Property Setter", ps_name, "value") != serialized:
			frappe.db.set_value("Property Setter", ps_name, "value", serialized)
	else:
		frappe.get_doc(
			{
				"doctype": "Property Setter",
				"doctype_or_field": "DocType",
				"doc_type": "Supplier",
				"property": "field_order",
				"property_type": "Data",
				"value": serialized,
				"module": APP_MODULE,
			}
		).insert(ignore_permissions=True)
	frappe.clear_cache(doctype="Supplier")


def ensure_supplier_quotation_field_order():
	"""Keep Supplier Quotation evaluation/commercial fields inside More Info before Connections."""
	import json

	if not frappe.db.exists("DocType", "Supplier Quotation"):
		return

	eval_fields = [
		"custom_evaluation_section",
		"custom_technical_evaluation",
		"custom_supplier_priority",
		"custom_evaluation_col_break",
		"custom_commercial_group",
		"custom_commercial_evaluators",
	]
	meta = frappe.get_meta("Supplier Quotation")
	base_order = [f.fieldname for f in meta.fields if f.fieldname not in eval_fields]
	existing_eval = [f for f in eval_fields if meta.has_field(f)]
	if not existing_eval:
		return

	if "connections_tab" in base_order:
		pos = base_order.index("connections_tab")
		new_order = base_order[:pos] + existing_eval + base_order[pos:]
	else:
		new_order = base_order + existing_eval

	ps_name = frappe.db.get_value(
		"Property Setter", {"doc_type": "Supplier Quotation", "property": "field_order"}
	)
	serialized = json.dumps(new_order)
	if ps_name:
		if frappe.db.get_value("Property Setter", ps_name, "value") != serialized:
			frappe.db.set_value("Property Setter", ps_name, "value", serialized)
	else:
		frappe.get_doc(
			{
				"doctype": "Property Setter",
				"doctype_or_field": "DocType",
				"doc_type": "Supplier Quotation",
				"property": "field_order",
				"property_type": "Data",
				"value": serialized,
				"module": APP_MODULE,
			}
		).insert(ignore_permissions=True)
	frappe.clear_cache(doctype="Supplier Quotation")


def ensure_employee_advance_field_order():
	"""Move currency_section into More Info and keep Connections at the far right end."""
	import json

	if not frappe.db.exists("DocType", "Employee Advance"):
		return

	meta = frappe.get_meta("Employee Advance", cached=False)
	if not meta.has_field("currency_section") or not meta.has_field("custom_more_info_tab"):
		return

	order = [f.fieldname for f in meta.fields if f.fieldname]
	field_types = {f.fieldname: f.fieldtype for f in meta.fields if f.fieldname}

	start_idx = order.index("currency_section")
	currency_block = [order[start_idx]]
	for fname in order[start_idx + 1 :]:
		if field_types.get(fname) in ("Section Break", "Tab Break"):
			break
		currency_block.append(fname)

	trailing_tabs = [f for f in ("connections_tab", "custom_connections_tab") if f in order]
	new_order = [f for f in order if f not in currency_block and f not in trailing_tabs]

	if "more_info_section" in new_order:
		insert_idx = new_order.index("more_info_section")
	else:
		insert_idx = new_order.index("custom_more_info_tab") + 1

	new_order = new_order[:insert_idx] + currency_block + new_order[insert_idx:] + trailing_tabs

	serialized = json.dumps(new_order)
	ps_name = frappe.db.get_value(
		"Property Setter", {"doc_type": "Employee Advance", "property": "field_order"}
	)
	if ps_name:
		if frappe.db.get_value("Property Setter", ps_name, "value") != serialized:
			frappe.db.set_value("Property Setter", ps_name, "value", serialized)
	else:
		frappe.get_doc(
			{
				"doctype": "Property Setter",
				"doctype_or_field": "DocType",
				"doc_type": "Employee Advance",
				"property": "field_order",
				"property_type": "Data",
				"value": serialized,
				"module": APP_MODULE,
			}
		).insert(ignore_permissions=True)
	frappe.clear_cache(doctype="Employee Advance")


def seed_sport_club_masters():
	"""Seed initial Sport Club and Sport Club Branch plans from the reference Excel if empty."""
	if not frappe.db.exists("DocType", "Sport Club") or not frappe.db.exists("DocType", "Sport Club Branch"):
		return
	if frappe.db.count("Sport Club") > 0:
		return

	branches = [
		("وقت اللياقة", "فتنس", 2596.0),
		("وقت اللياقة بلس", "العقيق الرياض", 8798.0),
		("وقت اللياقة بلس", "العليا الخبر", 8798.0),
		("وقت اللياقة بلس", "الغدير الرياض", 11380.0),
		("وقت اللياقة بلس", "المسرة جدة", 8798.0),
	]
	for club_name, branch_name, value in branches:
		if not frappe.db.exists("Sport Club", club_name):
			frappe.get_doc({"doctype": "Sport Club", "club_name": club_name, "is_active": 1}).insert(
				ignore_permissions=True
			)
		branch_id = f"{club_name} - {branch_name}"
		if not frappe.db.exists("Sport Club Branch", branch_id):
			frappe.get_doc(
				{
					"doctype": "Sport Club Branch",
					"club_name": club_name,
					"branch_name": branch_name,
					"membership_type": "Employee",
					"duration_months": 12,
					"subscription_value": value,
					"is_active": 1,
				}
			).insert(ignore_permissions=True)
