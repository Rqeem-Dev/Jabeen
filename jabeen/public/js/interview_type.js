frappe.ui.form.on("Interview Type", {
	validate(frm) {
		const rows = frm.doc.expected_skill_set || [];
		const total = rows.reduce((acc, r) => acc + flt(r.custom_weightage), 0);
		if (total > 0 && Math.abs(total - 100) > 0.01) {
			frappe.validated = false;
			frappe.msgprint({
				title: __("Invalid Skill Weightage"),
				message: __("Total Skill Weightage (%) must equal 100%. Current total: {0}%.", [
					flt(total, 2),
				]),
				indicator: "red",
			});
		}
	},
});
