"""Clean uninstall lifecycle cleanup for Jabeen app-owned customizations."""

import frappe

from jabeen.setup.custom_fields import (
	APP_MODULE,
	APP_OWNED_CUSTOM_FIELDS,
	DATA_BEARING_CUSTOM_FIELDS,
)
from jabeen.setup.property_setters import APP_OWNED_PROPERTY_SETTERS


def before_uninstall():
	"""Remove only app-owned Custom Fields and Property Setters safely via Frappe APIs."""
	_log_data_retention_warnings()
	_delete_app_owned_property_setters()
	_delete_app_owned_custom_fields()


def _log_data_retention_warnings():
	"""Warn when registered data-bearing Custom Fields hold non-empty site records."""
	logger = frappe.logger("jabeen")
	fields_with_data = []

	for doctype, fieldname in DATA_BEARING_CUSTOM_FIELDS:
		if not frappe.db.exists("Custom Field", {"dt": doctype, "fieldname": fieldname, "module": APP_MODULE}):
			continue
		if not frappe.db.has_column(doctype, fieldname):
			continue
		count = frappe.db.count(doctype, filters={fieldname: ["is", "set"]})
		if count:
			fields_with_data.append(f"{doctype}.{fieldname} ({count} records)")

	if fields_with_data:
		summary = ", ".join(fields_with_data)
		logger.warning(
			f"Jabeen uninstall is removing app-owned custom fields that contain data: {summary}. "
			"Export records before uninstall if archival retention is required."
		)


def _delete_app_owned_custom_fields():
	for doctype, fields in APP_OWNED_CUSTOM_FIELDS.items():
		for field_def in fields:
			fieldname = field_def["fieldname"]
			name = frappe.db.get_value(
				"Custom Field",
				{"dt": doctype, "fieldname": fieldname, "module": APP_MODULE},
				"name",
			)
			if name and frappe.db.exists("Custom Field", name):
				frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)


def _delete_app_owned_property_setters():
	for ps_def in APP_OWNED_PROPERTY_SETTERS:
		name = frappe.db.get_value(
			"Property Setter",
			{
				"doc_type": ps_def["doc_type"],
				"field_name": ps_def.get("field_name"),
				"property": ps_def["property"],
				"module": APP_MODULE,
			},
			"name",
		)
		if name and frappe.db.exists("Property Setter", name):
			frappe.delete_doc("Property Setter", name, ignore_permissions=True, force=True)
