from frappe.model.document import Document
from frappe.utils import flt


class SportClubBranch(Document):
	def validate(self):
		if not self.duration_months:
			self.duration_months = 12
		self.monthly_deduction = (
			flt(flt(self.subscription_value) / self.duration_months, 2)
			if self.duration_months
			else 0.0
		)
