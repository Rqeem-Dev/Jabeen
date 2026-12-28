frappe.ui.form.on("Supplier", {
	refresh(frm) {
		if (frm.is_new()) {
			if (!frm.doc.custom_onboarding_template) {
				frappe.db
					.get_value("Supplier Onboarding Template", { is_default: 1 }, "name")
					.then((r) => {
						if (
							r &&
							r.message &&
							r.message.name &&
							!frm.doc.custom_onboarding_template
						) {
							frm.set_value("custom_onboarding_template", r.message.name);
						}
					});
			}
			return;
		}
		const can_invite =
			frappe.user.has_role("System Manager") ||
			frappe.user.has_role("Purchase Manager") ||
			frappe.user.has_role("Buyer");
		if (!can_invite) {
			return;
		}

		frm.add_custom_button(__("Invite to Supplier Portal"), () => {
			const d = new frappe.ui.Dialog({
				title: __("Invite Supplier to Portal"),
				fields: [
					{
						fieldname: "email",
						fieldtype: "Data",
						options: "Email",
						label: __("Supplier Email"),
						reqd: 1,
						default: frm.doc.email_id || "",
					},
					{
						fieldname: "first_name",
						fieldtype: "Data",
						label: __("Contact Name"),
						default: frm.doc.supplier_name || "",
					},
					{
						fieldname: "send_welcome_email",
						fieldtype: "Check",
						label: __("Send Welcome Email (Set Password Link)"),
						default: 1,
					},
				],
				primary_action_label: __("Send Invitation"),
				primary_action(values) {
					frappe.call({
						method: "jabeen.api.supplier_portal.invite_supplier_to_portal",
						args: {
							supplier: frm.doc.name,
							email: values.email,
							first_name: values.first_name,
							send_welcome_email: values.send_welcome_email ? 1 : 0,
						},
						freeze: true,
						callback(r) {
							if (r.exc) {
								return;
							}
							d.hide();
							frappe.show_alert({
								message: __("Portal user {0} linked with Supplier role.", [
									r.message.user,
								]),
								indicator: "green",
							});
							frm.reload_doc();
						},
					});
				},
			});
			d.show();
		});
	},
});
