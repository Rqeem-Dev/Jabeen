# Copyright (c) 2026, Beveren Software and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class SLASettings(Document):
	def validate(self):
		self._validate_service_type_mappings()
		self._validate_service_items()

	def _validate_service_type_mappings(self):
		seen = set()
		for row in self.service_type_mappings:
			if row.requesting_company == row.providing_company:
				frappe.throw(
					_("Row #{0}: Company and Request To cannot be the same.").format(row.idx)
				)

			if row.is_active:
				key = (row.service_type, row.requesting_company)
				if key in seen:
					frappe.throw(
						_("Row #{0}: Duplicate active mapping for Service Type {1} and Company {2}.").format(
							row.idx, row.service_type, row.requesting_company
						)
					)
				seen.add(key)

	def _validate_service_items(self):
		seen = set()
		for row in self.service_items:
			if flt(row.rate) < 0:
				frappe.throw(_("Service Items Row #{0}: Fixed Rate cannot be negative.").format(row.idx))
			if flt(row.margin_percentage) < 0:
				frappe.throw(_("Service Items Row #{0}: Margin (%) cannot be negative.").format(row.idx))

			key = (row.service_type, row.item_code)
			if row.is_active:
				if key in seen:
					frappe.throw(
						_("Service Items Row #{0}: Duplicate active item {1} for Service Type {2}.").format(
							row.idx, row.item_code, row.service_type
						)
					)
				seen.add(key)

			if row.department:
				allowed_companies = {
					m.providing_company
					for m in self.service_type_mappings
					if m.is_active and m.service_type == row.service_type
				}
				dept_company = frappe.db.get_value("Department", row.department, "company")
				if allowed_companies and dept_company and dept_company not in allowed_companies:
					frappe.throw(
						_(
							"Service Items Row #{0}: Department {1} belongs to {2}, which is not a Request To company for Service Type {3}."
						).format(row.idx, row.department, dept_company, row.service_type)
					)


def get_service_type_mapping(requesting_company: str, service_type: str):
	"""Return the active Service Type mapping row for a Company and Service Type."""
	settings = frappe.get_cached_doc("SLA Settings")
	for row in settings.service_type_mappings:
		if (
			row.is_active
			and row.requesting_company == requesting_company
			and row.service_type == service_type
		):
			return row
	return None


def get_service_item_config(service_type: str, item_code: str):
	"""Return the active Service Item configuration row for a Service Type and Item Code."""
	settings = frappe.get_cached_doc("SLA Settings")
	for row in settings.service_items:
		if row.is_active and row.service_type == service_type and row.item_code == item_code:
			return row
	return None
