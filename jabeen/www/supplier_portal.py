import frappe
from frappe import _


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.throw(_("Please log in to access the Supplier Portal."), frappe.PermissionError)
	context.no_cache = 1
	context.show_sidebar = False
	context.title = _("Supplier Portal")
