import frappe
from frappe.www.portal import get_context as base_get_context

from jabeen.api.supplier_portal import _get_portal_supplier

no_cache = 1


def get_context(context, **dict_params):
	context.no_cache = 1
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/portal"
		raise frappe.Redirect

	base_get_context(context, **dict_params)
	context.is_supplier_portal = False
	if not context.get("doctype"):
		roles = set(frappe.get_roles(frappe.session.user))
		if roles & {"Supplier", "System Manager", "Purchase Manager"}:
			context.is_supplier_portal = True
		else:
			try:
				_get_portal_supplier(frappe.session.user)
				context.is_supplier_portal = True
			except Exception:
				context.is_supplier_portal = False
	if context.is_supplier_portal:
		context.show_sidebar = False
	return context
