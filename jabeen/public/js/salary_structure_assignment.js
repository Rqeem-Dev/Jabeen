frappe.ui.form.on("Salary Structure Assignment", {
	refresh(frm) {
		update_ssa_grade_query(frm, false);
	},

	employee(frm) {
		update_ssa_grade_query(frm, true);
	},

	designation(frm) {
		update_ssa_grade_query(frm, true);
	},
});

function update_ssa_grade_query(frm, clear_if_invalid) {
	if (!frm.doc.designation) {
		frm.set_query("grade", () => ({ filters: { custom_is_group: 0 } }));
		return;
	}

	frappe.call({
		method: "jabeen.services.position_grading_policy.get_allowed_grades_for_designation",
		args: {
			designation: frm.doc.designation,
		},
		callback(r) {
			const allowed = (r.message && r.message.allowed_grades) || [];
			frm.set_query("grade", () => ({
				filters: allowed.length ? { name: ["in", allowed] } : { custom_is_group: 0 },
			}));
			if (
				clear_if_invalid &&
				frm.doc.grade &&
				allowed.length &&
				!allowed.includes(frm.doc.grade)
			) {
				frm.set_value("grade", "");
			}
		},
	});
}
