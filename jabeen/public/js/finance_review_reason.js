["Purchase Order", "Purchase Receipt", "Purchase Invoice"].forEach((dt) => {
	frappe.ui.form.on(dt, {
		before_workflow_action(frm) {
			const action = (frm.selected_workflow_action || "").trim();
			if (
				action === "Review" &&
				frappe.user.has_role("Finance Specialist") &&
				!frm._finance_review_confirmed
			) {
				frappe.validated = false;
				const d = new frappe.ui.Dialog({
					title: __("Reason for Sending Back to Draft"),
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
						d.hide();
						frappe
							.xcall("frappe.desk.form.utils.add_comment", {
								reference_doctype: frm.doctype,
								reference_name: frm.doc.name,
								content: __("Finance Specialist Review Reason: {0}", [
									values.reason,
								]),
								comment_email: frappe.session.user,
								comment_by: frappe.session.user_fullname,
							})
							.then(() => {
								frm._finance_review_confirmed = true;
								frappe.dom.unfreeze();
								frm.page.btn_primary && frm.page.btn_primary.click();
							});
					},
				});
				d.show();
			}
		},
	});
});
