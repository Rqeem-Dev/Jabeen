// SLA Settings client script

frappe.ui.form.on("SLA Settings", {
	setup(frm) {
		frm.set_query("item_code", "service_items", () => {
			return {
				filters: {
					disabled: 0,
					has_variants: 0,
				},
			};
		});
	},

	refresh(frm) {
		frm.add_custom_button(__("New Service Type"), () => {
			const dialog = new frappe.ui.Dialog({
				title: __("New Service Type"),
				fields: [
					{
						fieldname: "service_type_name",
						label: __("Service Type Name"),
						fieldtype: "Data",
						reqd: 1,
					},
					{
						fieldname: "description",
						label: __("Description"),
						fieldtype: "Small Text",
					},
					{
						fieldname: "is_active",
						label: __("Active"),
						fieldtype: "Check",
						default: 1,
					},
				],
				primary_action_label: __("Create"),
				primary_action(values) {
					frappe.call({
						method: "frappe.client.insert",
						args: {
							doc: {
								doctype: "Service Type",
								service_type_name: values.service_type_name,
								description: values.description,
								is_active: values.is_active ? 1 : 0,
							},
						},
						freeze: true,
						callback(r) {
							if (r.message) {
								dialog.hide();
								frappe.show_alert({
									message: __("Service Type {0} created", [r.message.name]),
									indicator: "green",
								});
							}
						},
					});
				},
			});
			dialog.show();
		});
	},
});
