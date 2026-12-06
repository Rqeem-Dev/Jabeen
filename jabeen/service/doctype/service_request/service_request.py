# Copyright (c) 2026, Beveren Software and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, nowdate

from jabeen.service.doctype.sla_settings.sla_settings import (
	get_service_item_config,
	get_service_type_mapping,
)
from jabeen.services.internal_service_manager import create_tasks_for_service_request
from jabeen.services.sla_calculator import calculate_sla_due_date, get_sla_start_date


class ServiceRequest(Document):
	def validate(self):
		self._validate_mapping_and_items()
		self.calculate_totals()
		self.calculate_sla_dates()

	def _validate_mapping_and_items(self):
		if not self.requesting_company or not self.service_type:
			return

		mapping = get_service_type_mapping(self.requesting_company, self.service_type)
		if not mapping:
			frappe.throw(
				_("Service Type {0} is not mapped for Company {1} in SLA Settings.").format(
					frappe.bold(self.service_type), frappe.bold(self.requesting_company)
				)
			)

		self.providing_company = mapping.providing_company
		if self.requesting_company == self.providing_company:
			frappe.throw(_("Company and Request To cannot be the same."))

		for row in self.items:
			item_config = get_service_item_config(self.service_type, row.item_code)
			if not item_config:
				frappe.throw(
					_("Row #{0}: Item {1} is not configured under Service Type {2} in SLA Settings.").format(
						row.idx, frappe.bold(row.item_code), frappe.bold(self.service_type)
					)
				)

			if not row.schedule_date:
				row.schedule_date = self.schedule_date

			row.department = item_config.department
			if not row.assigned_to and item_config.assignee:
				row.assigned_to = item_config.assignee

			row.sla_duration = int(item_config.sla_duration or 0)
			row.sla_calculation_type = item_config.sla_calculation_type or "Working Days"

			if flt(item_config.rate) > 0:
				row.rate = flt(item_config.rate)
				row.margin_percentage = 0.0
			else:
				row.rate = 0.0
				row.margin_percentage = flt(item_config.margin_percentage)

	def calculate_totals(self):
		internal_fixed_total = 0.0
		external_vendor_cost = 0.0
		service_margin_amount = 0.0

		for row in self.items:
			if flt(row.rate) > 0:
				row.vendor_cost = 0.0
				row.margin_amount = 0.0
				row.internal_amount = flt(flt(row.qty) * flt(row.rate), 2)
				row.total_amount = row.internal_amount
				internal_fixed_total += row.internal_amount
			else:
				row.internal_amount = 0.0
				row.vendor_cost = flt(row.vendor_cost)
				row.margin_amount = flt(row.vendor_cost * flt(row.margin_percentage) / 100.0, 2)
				row.total_amount = flt(row.vendor_cost + row.margin_amount, 2)
				external_vendor_cost += row.vendor_cost
				service_margin_amount += row.margin_amount

		self.internal_fixed_total = flt(internal_fixed_total, 2)
		self.external_vendor_cost = flt(external_vendor_cost, 2)
		self.service_margin_amount = flt(service_margin_amount, 2)
		self.total_service_amount = flt(
			self.internal_fixed_total + self.external_vendor_cost + self.service_margin_amount,
			2,
		)

	def calculate_sla_dates(self):
		start_date = get_sla_start_date(self)
		if not start_date:
			return

		holiday_list = frappe.db.get_single_value("SLA Settings", "holiday_list")
		due_dates = []
		for row in self.items:
			due = calculate_sla_due_date(
				start_date,
				row.sla_duration or 0,
				row.sla_calculation_type or "Working Days",
				holiday_list=holiday_list,
			)
			row.sla_due_date = due
			if due:
				due_dates.append(getdate(due))

		if due_dates:
			self.sla_due_date = max(due_dates)
		else:
			self.sla_due_date = None

	def on_submit(self):
		is_overdue = bool(self.sla_due_date and getdate(self.sla_due_date) < getdate(nowdate()))
		self.db_set("status", "Overdue" if is_overdue else "Pending")
		if self.sla_due_date:
			sla_state = "Overdue" if is_overdue else "Within SLA"
			self.db_set("sla_status", sla_state)
			for row in self.items:
				if row.sla_due_date:
					row.db_set("sla_status", sla_state)
		create_tasks_for_service_request(self)

	def on_cancel(self):
		self.db_set("status", "Cancelled")
		linked_tasks = frappe.get_all(
			"Task",
			filters={"jabeen_service_request": self.name, "status": ["!=", "Cancelled"]},
			pluck="name",
		)
		for task_name in linked_tasks:
			frappe.db.set_value("Task", task_name, "status", "Cancelled")

	def on_trash(self):
		linked_tasks = frappe.get_all(
			"Task",
			filters={"jabeen_service_request": self.name},
			pluck="name",
		)
		if linked_tasks:
			frappe.db.sql(
				"""
				UPDATE `tabService Request Item`
				SET task = NULL
				WHERE parent = %s
				""",
				(self.name,),
			)
			for task_name in linked_tasks:
				frappe.db.set_value("Task", task_name, "jabeen_service_request", None)
				frappe.delete_doc("Task", task_name, ignore_permissions=True, force=True)
