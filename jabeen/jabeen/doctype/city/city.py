# Copyright (c) 2026, Beveren Software and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class City(Document):
	def validate(self):
		self.city_name = (self.city_name or "").strip()
		if not self.city_name:
			frappe.throw(_("City Name is required."))
		duplicate = frappe.db.exists(
			"City",
			{
				"city_name": self.city_name,
				"country": self.country,
				"name": ["!=", self.name or ""],
			},
		)
		if duplicate:
			frappe.throw(_("City {0} already exists for {1}.").format(self.city_name, self.country))
