// Copyright (c) 2026, Beveren Software and contributors
// For license information, please see license.txt

const PO_PRINT_FORMAT_MAP = {
	"PO Service": "PO Service",
	"PO Material": "PO Material",
	Contract: "Contract",
};

frappe.ui.form.on("Purchase Order", {
	refresh(frm) {
		apply_po_print_format(frm);
	},

	custom_po_type(frm) {
		apply_po_print_format(frm);
	},

	before_workflow_action(frm) {
		const action = frm.selected_workflow_action;
		if (action === "Send to End User" && !frm.doc.custom_end_user) {
			return new Promise((resolve, reject) => {
				let resolved = false;
				const d = new frappe.ui.Dialog({
					title: __("Assign End User"),
					fields: [
						{
							fieldname: "end_user",
							fieldtype: "Link",
							options: "User",
							label: __("End User"),
							reqd: 1,
							get_query: () => ({
								filters: { enabled: 1, user_type: "System User" },
							}),
						},
					],
					primary_action_label: __("Assign & Send"),
					primary_action(values) {
						if (!values.end_user) return;
						resolved = true;
						d.hide();
						frm.set_value("custom_end_user", values.end_user)
							.then(() => frm.save())
							.then(() => resolve())
							.catch(() => reject());
					},
				});
				d.onhide = () => {
					if (!resolved) reject();
				};
				frappe.dom.unfreeze();
				d.show();
			});
		}
	},
});

function apply_po_print_format(frm) {
	const fmt = PO_PRINT_FORMAT_MAP[frm.doc.custom_po_type];
	if (fmt && frm.meta) {
		frm.meta.default_print_format = fmt;
	}
}
