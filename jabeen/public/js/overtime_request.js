// Copyright (c) 2026, Beveren Software and contributors
// For license information, please see license.txt

frappe.ui.form.on("Overtime Request", {
	refresh(frm) {
		if (frm.fields_dict.direct_manager && frm.fields_dict.section_manager) {
			const $dm = $(frm.fields_dict.direct_manager.wrapper);
			const $sm = $(frm.fields_dict.section_manager.wrapper);
			if ($dm.length && $sm.length && $dm.parent()[0] !== $sm.parent()[0]) {
				$sm.before($dm);
			}
		}

		const is_hr = frappe.user.has_role(["HR Officer", "HR Manager"]);
		const allowed_states = ["Awaiting HR Officer", "Awaiting HR Manager"];
		if (
			!is_hr ||
			frm.is_new() ||
			frm.doc.docstatus === 2 ||
			!allowed_states.includes(frm.doc.workflow_state)
		) {
			return;
		}

		setTimeout(() => {
			frm.page.add_action_item(__("Change State"), () => {
				frappe.call({
					method: "jabeen.services.hr_workflow_override.get_overtime_workflow_states",
					callback(r) {
						const states = r.message || [];
						if (!states.length) return;

						const d = new frappe.ui.Dialog({
							title: __("Change State"),
							fields: [
								{
									fieldname: "target_state",
									fieldtype: "Select",
									label: __("Target State"),
									options: states.join("\n"),
									default: frm.doc.workflow_state,
									reqd: 1,
								},
								{
									fieldname: "reason",
									fieldtype: "Small Text",
									label: __("Reason / Note"),
								},
							],
							primary_action_label: __("Update State"),
							primary_action(values) {
								frappe.call({
									method: "jabeen.services.hr_workflow_override.set_overtime_workflow_state",
									args: {
										name: frm.doc.name,
										target_state: values.target_state,
										reason: values.reason,
									},
									freeze: true,
									freeze_message: __("Updating State..."),
									callback(res) {
										if (!res.exc) {
											d.hide();
											frm.reload_doc();
										}
									},
								});
							},
						});
						d.show();
					},
				});
			});
		}, 100);
	},
});
