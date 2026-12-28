frappe.ui.form.on("Technical Evaluation", {
	before_workflow_action(frm) {
		const action = frm.selected_workflow_action;
		if (!action || !["Approve", "Reject"].includes(action)) {
			return;
		}

		const has_sheet = Boolean(frm.doc.working_sheet);
		const has_justification = Boolean((frm.doc.justification || "").trim());
		if (has_sheet && has_justification) {
			return;
		}

		return new Promise((resolve, reject) => {
			let resolved = false;
			const d = new frappe.ui.Dialog({
				title: __("Technical Evaluation {0}", [__(action)]),
				fields: [
					{
						fieldname: "working_sheet",
						fieldtype: "Attach",
						label: __("Working Sheet"),
						reqd: 1,
						default: frm.doc.working_sheet || "",
					},
					{
						fieldname: "justification",
						fieldtype: "Small Text",
						label: __("Justification"),
						reqd: 1,
						default: frm.doc.justification || "",
					},
				],
				primary_action_label: __("Submit {0}", [__(action)]),
				primary_action(values) {
					if (!values.working_sheet || !(values.justification || "").trim()) {
						frappe.msgprint(__("Working Sheet and Justification are mandatory."));
						return;
					}
					resolved = true;
					d.hide();
					Promise.all([
						frm.set_value("working_sheet", values.working_sheet),
						frm.set_value("justification", values.justification.trim()),
					])
						.then(() => frm.save())
						.then(() => resolve())
						.catch(() => reject());
				},
			});
			d.onhide = () => {
				if (!resolved) {
					reject();
				}
			};
			frappe.dom.unfreeze();
			d.show();
		});
	},
});
