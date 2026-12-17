# Copyright (c) 2026, Rqeem and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from jabeen.services.procurement_manager import (
	link_technical_evaluation_to_supplier_quotation,
	on_cancel_technical_evaluation,
	sync_technical_evaluation_to_supplier_quotation,
	validate_technical_evaluation,
)


class TechnicalEvaluation(Document):
	def validate(self):
		if not self.buyer:
			self.buyer = self.owner or frappe.session.user
		validate_technical_evaluation(self)

	def on_update(self):
		link_technical_evaluation_to_supplier_quotation(self)
		sync_technical_evaluation_to_supplier_quotation(self)

	def on_submit(self):
		link_technical_evaluation_to_supplier_quotation(self)
		sync_technical_evaluation_to_supplier_quotation(self)

	def on_cancel(self):
		on_cancel_technical_evaluation(self)
