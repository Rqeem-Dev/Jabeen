// Copyright (c) 2026, Beveren Software and contributors
// For license information, please see license.txt

const existing_mr_list = frappe.listview_settings["Material Request"] || {};
const existing_mr_formatters = existing_mr_list.formatters || {};

frappe.listview_settings["Material Request"] = {
	...existing_mr_list,
	add_fields: [...new Set([...(existing_mr_list.add_fields || []), "jabeen_request_type"])],
	formatters: {
		...existing_mr_formatters,
		jabeen_request_type(value) {
			if (!value) return "";
			const color = value === "Service" ? "blue" : "orange";
			const safe = frappe.utils.escape_html(value);
			return `<span class="indicator-pill ${color} filterable no-indicator-dot ellipsis" data-filter="jabeen_request_type,=,${safe}">${frappe.utils.escape_html(__(value))}</span>`;
		},
	},
};
