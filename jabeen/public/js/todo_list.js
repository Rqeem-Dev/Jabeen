// Copyright (c) 2026, Beveren Software and contributors
// For license information, please see license.txt

const existing_todo_list = frappe.listview_settings["ToDo"] || {};

frappe.listview_settings["ToDo"] = {
	...existing_todo_list,
	hide_name_column: true,
	add_fields: [
		...new Set([
			...(existing_todo_list.add_fields || []),
			"reference_type",
			"reference_name",
			"status",
			"allocated_to",
		]),
	],

	onload(listview) {
		listview.page.set_title(__("To Do"));

		if (listview.filter_area) {
			const existing_filters = listview.filter_area.get() || [];
			const has_status = existing_filters.some((f) => f[1] === "status");
			const has_allocated = existing_filters.some((f) => f[1] === "allocated_to");
			const to_add = [];
			if (!has_status) {
				to_add.push(["ToDo", "status", "=", "Open"]);
			}
			if (!has_allocated && frappe.session.user && frappe.session.user !== "Guest") {
				to_add.push(["ToDo", "allocated_to", "=", frappe.session.user]);
			}
			if (to_add.length) {
				listview.filter_area.add(to_add);
			}
		}
	},

	button: {
		show(doc) {
			return doc.status === "Open";
		},
		get_label() {
			return __("Close");
		},
		get_description(doc) {
			return __("Close {0}", [doc.name]);
		},
		action(doc) {
			frappe.call({
				method: "frappe.client.set_value",
				args: {
					doctype: "ToDo",
					name: doc.name,
					fieldname: "status",
					value: "Closed",
				},
				freeze: true,
				callback(r) {
					if (r.exc) return;
					frappe.show_alert({
						message: __("ToDo {0} closed.", [doc.name]),
						indicator: "green",
					});
					if (cur_list) {
						cur_list.refresh();
					}
				},
			});
		},
	},
};
