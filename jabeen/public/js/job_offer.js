frappe.ui.form.on("Job Offer", {
	refresh(frm) {
		update_job_offer_grade_query(frm, false);
	},

	designation(frm) {
		update_job_offer_grade_query(frm, true);
	},

	custom_employee_type(frm) {
		update_job_offer_grade_query(frm, true);
	},

	status(frm) {
		if (frm.doc.status === "Accepted" && !frm.doc.date_of_joining) {
			frappe.msgprint({
				title: __("Expected Joining Date Missing"),
				message: __("Expected Joining Date is not filled for this Accepted Job Offer."),
				indicator: "orange",
			});
		}
	},
});

function update_job_offer_grade_query(frm, clear_if_invalid) {
	if (!frm.doc.designation) {
		frm.set_query("grade", () => ({ filters: { custom_is_group: 0 } }));
		return;
	}

	frappe.call({
		method: "jabeen.services.position_grading_policy.get_allowed_grades_for_designation",
		args: {
			designation: frm.doc.designation,
			employee_type: frm.doc.custom_employee_type || "",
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
