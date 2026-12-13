// Copyright (c) 2026, Beveren Software and contributors
// For license information, please see license.txt

frappe.ui.form.on("Payroll Entry", {
	refresh(frm) {
		if (frm.is_new() || frm.doc.docstatus === 2) {
			return;
		}

		frappe.db
			.count("Salary Slip", {
				filters: { payroll_entry: frm.doc.name, docstatus: 0 },
			})
			.then((draft_count) => {
				if (!draft_count) {
					return;
				}
				frm.add_custom_button(
					__("Re-Calculate Salary"),
					() => {
						frappe.call({
							method: "jabeen.services.payroll_utils.recalculate_draft_salary_slips",
							args: { payroll_entry: frm.doc.name },
							freeze: true,
							freeze_message: __("Recalculating Draft Salary Slips..."),
							callback(r) {
								if (!r.exc && r.message) {
									frappe.show_alert({
										message: __("Recalculated {0} Draft Salary Slip(s).", [
											r.message.updated || 0,
										]),
										indicator: "green",
									});
									frm.reload_doc();
								}
							},
						});
					},
					__("Actions")
				);
				const $custom = frm.page.wrapper.find(".page-actions .custom-actions");
				$custom.children().each(function () {
					const $el = $(this);
					if ($el.hasClass("btn-primary") || $el.find(".btn-primary").length) {
						$custom.append($el);
					}
				});
			});
	},
});
