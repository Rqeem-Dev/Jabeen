["Purchase Order", "Purchase Receipt", "Purchase Invoice", "Payment Entry"].forEach((dt) => {
	frappe.ui.form.on(dt, {
		before_workflow_action(frm) {
			const action = (frm.selected_workflow_action || "").trim();
			if (action !== "Review") return;
			return new Promise((resolve, reject) => {
				let resolved = false;
				const d = new frappe.ui.Dialog({
					title: __("Reason for Review"),
					fields: [
						{
							fieldname: "reason",
							fieldtype: "Small Text",
							label: __("Reason"),
							reqd: 1,
						},
					],
					primary_action_label: __("Submit Review"),
					primary_action(values) {
						if (!(values.reason || "").trim()) return;
						resolved = true;
						d.hide();
						frappe
							.xcall("frappe.desk.form.utils.add_comment", {
								reference_doctype: frm.doctype,
								reference_name: frm.doc.name,
								content: __("Review Reason: {0}", [values.reason.trim()]),
								comment_email: frappe.session.user,
								comment_by: frappe.session.user_fullname,
							})
							.then(() => {
								frappe.dom.freeze();
								resolve();
							})
							.catch(() => reject());
					},
				});
				d.onhide = () => {
					if (!resolved) reject();
				};
				frappe.dom.unfreeze();
				d.show();
			});
		},
	});
});
