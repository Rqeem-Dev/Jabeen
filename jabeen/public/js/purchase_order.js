// Copyright (c) 2026, Beveren Software and contributors
// For license information, please see license.txt

const PO_PRINT_FORMAT_MAP = {
	Service: "PO Service",
	Material: "PO Material",
	Contract: "Contract",
	"Blanket Order": "PO Material",
};

frappe.ui.form.on("Purchase Order", {
	refresh(frm) {
		if (
			frm.is_new() &&
			(frm.doc.items || []).some((row) => row.blanket_order) &&
			frm.doc.custom_po_type !== "Blanket Order"
		) {
			frm.set_value("custom_po_type", "Blanket Order");
		}
		apply_po_print_format(frm);
		if (frm.doc.docstatus === 1 && (frm.doc.workflow_state || "").startsWith("Re:")) {
			frm.dashboard.set_headline_alert(
				__("This Purchase Order is On Hold pending Re-Approval ({0}).", [
					frm.doc.workflow_state,
				]),
				"orange"
			);
			setTimeout(() => {
				frm.page.inner_toolbar.find('.inner-group-button[data-label="Create"]').hide();
				frm.page.remove_inner_button(__("Resume"), __("Status"));
			}, 100);
		}
	},

	custom_po_type(frm) {
		apply_po_print_format(frm);
	},

	before_workflow_action(frm) {
		const action = frm.selected_workflow_action;
		if (action === "Send for End User Confirmation") {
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
							default: frm.doc.custom_end_user || "",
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
