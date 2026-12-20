frappe.ui.form.on("Job Offer", {
	refresh(frm) {
		update_job_offer_grade_query(frm, false);
		add_onboarding_buttons(frm);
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

function add_onboarding_buttons(frm) {
	if (frm.doc.__islocal || frm.doc.docstatus !== 1 || frm.doc.status !== "Accepted") {
		return;
	}

	// Move standard HRMS "Create Employee" button into the "Create" group as "Employee"
	frm.remove_custom_button(__("Create Employee"));
	if (!frm.doc.__onload || !frm.doc.__onload.employee) {
		frm.add_custom_button(
			__("Employee"),
			() => erpnext.job_offer.make_employee(frm),
			__("Create")
		);
		frm.page.set_inner_btn_group_as_primary(__("Create"));
	}

	frappe.call({
		method: "jabeen.services.onboarding_manager.get_job_offer_onboarding_links",
		args: { job_offer: frm.doc.name },
		callback(r) {
			if (frm.doc.docstatus !== 1 || frm.doc.status !== "Accepted") return;
			const links = r.message || {};

			if (links.appointment_letter) {
				frm.add_custom_button(
					__("Appointment Letter"),
					() => frappe.set_route("Form", "Appointment Letter", links.appointment_letter),
					__("View")
				);
			} else {
				frm.add_custom_button(
					__("Appointment Letter"),
					() => {
						frappe.model.open_mapped_doc({
							method: "jabeen.services.onboarding_manager.make_appointment_letter",
							frm,
						});
					},
					__("Create")
				);
			}

			if (links.employee_onboarding) {
				frm.add_custom_button(
					__("Employee Onboarding"),
					() => frappe.set_route("Form", "Employee Onboarding", links.employee_onboarding),
					__("View")
				);
			} else {
				frm.add_custom_button(
					__("Employee Onboarding"),
					() => open_onboarding_template_dialog(frm),
					__("Create")
				);
			}

			frm.page.set_inner_btn_group_as_primary(__("Create"));
		},
	});
}

function open_onboarding_template_dialog(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Create Employee Onboarding"),
		fields: [
			{
				fieldname: "employee_onboarding_template",
				fieldtype: "Link",
				label: __("Employee Onboarding Template"),
				options: "Employee Onboarding Template",
				reqd: 1,
				get_query: () => ({
					filters: { company: frm.doc.company },
				}),
			},
		],
		primary_action_label: __("Create"),
		primary_action(values) {
			dialog.hide();
			frappe.model.open_mapped_doc({
				method: "jabeen.services.onboarding_manager.make_employee_onboarding",
				frm,
				args: {
					employee_onboarding_template: values.employee_onboarding_template,
				},
			});
		},
	});
	dialog.show();
}
