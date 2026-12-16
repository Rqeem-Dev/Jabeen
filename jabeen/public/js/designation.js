frappe.ui.form.on("Designation", {
	refresh(frm) {
		update_grade_group_query(frm);
		update_category_query(frm, false);
	},

	custom_level(frm) {
		update_grade_group_query(frm);
		update_category_query(frm, true);
	},

	custom_employee_type(frm) {
		update_grade_group_query(frm);
	},
});

function update_category_query(frm, clear_if_invalid) {
	frm.set_query("custom_category", () => ({
		filters: frm.doc.custom_level ? { level: frm.doc.custom_level } : {},
	}));

	if (clear_if_invalid && frm.doc.custom_category && frm.doc.custom_level) {
		frappe.db.get_value("Category", frm.doc.custom_category, "level", (r) => {
			if (r && r.level && r.level !== frm.doc.custom_level) {
				frm.set_value("custom_category", "");
			}
		});
	}
}

function update_grade_group_query(frm) {
	frappe.call({
		method: "jabeen.services.position_grading_policy.get_allowed_grade_groups_for_designation",
		args: {
			level: frm.doc.custom_level || "",
			employee_type: frm.doc.custom_employee_type || "",
		},
		callback(r) {
			const groups = r.message || [];
			frm.set_query("custom_grade_group", () => ({
				filters: {
					custom_is_group: 1,
					...(groups.length ? { name: ["in", groups] } : {}),
				},
			}));
			if (
				frm.doc.custom_grade_group &&
				groups.length &&
				!groups.includes(frm.doc.custom_grade_group)
			) {
				frm.set_value("custom_grade_group", "");
			}
		},
	});
}
