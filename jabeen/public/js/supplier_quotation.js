frappe.ui.form.on("Supplier Quotation", {
	refresh(frm) {
		const is_commercial_only =
			frappe.user.has_role("Commercial Evaluator") &&
			!frappe.user.has_role("System Manager") &&
			!frappe.user.has_role("Purchase Manager") &&
			!frappe.user.has_role("Buyer");
		if (is_commercial_only) {
			frm.set_df_property("custom_technical_evaluation", "hidden", 1);
		}
		if (frm.doc.docstatus === 1) {
			frm.add_custom_button(
				__("Blanket Order"),
				() => {
					frappe.model.open_mapped_doc({
						method: "jabeen.services.procurement_manager.make_blanket_order",
						frm,
					});
				},
				__("Create")
			);
		}
		if (frm.doc.workflow_state === "Awarded") {
			frm.add_custom_button(
				__("Contract"),
				() => {
					frappe.model.open_mapped_doc({
						method: "jabeen.services.procurement_manager.make_contract_from_sq",
						frm,
					});
				},
				__("Create")
			);
		}
		if (!frm.is_new() && frm.doc.workflow_state === "Draft") {
			frappe.db
				.get_value(
					"Technical Evaluation",
					{ supplier_quotation: frm.doc.name, docstatus: ["<", 2] },
					"name"
				)
				.then((r) => {
					if (r && r.message && r.message.name) {
						frm.page.remove_inner_button(
							__("Create Technical Proposal"),
							__("Actions")
						);
						frm.set_df_property("custom_technical_evaluation", "hidden", 0);
						frm.set_value("custom_technical_evaluation", r.message.name);
						frm.dashboard.set_headline(
							__(
								"Technical Evaluation {0} already exists — Awaiting Technical Evaluation.",
								[r.message.name]
							)
						);
					}
				});
		}
	},

	before_workflow_action(frm) {
		const action = frm.selected_workflow_action;
		if (!action) {
			return;
		}

		if (action === "Create Technical Proposal") {
			return open_technical_evaluation_dialog(frm);
		}

		if (action === "Assign Technical Evaluator") {
			return open_assign_technical_evaluator_dialog(frm);
		}

		if (action === "Send to Commercial Committee") {
			const has_group = Boolean(frm.doc.custom_commercial_group);
			const has_users = (frm.doc.custom_commercial_evaluators || []).length > 0;
			if (!has_group && !has_users) {
				return open_commercial_assignment_dialog(frm);
			}
		}

		if (
			(action === "Approve" || action === "Send for Approval") &&
			!frm.doc.custom_supplier_priority
		) {
			return open_priority_approval_dialog(frm);
		}
	},
});

function get_enabled_users(txt) {
	return frappe.db
		.get_list("User", {
			fields: ["name as value", "full_name as description"],
			filters: {
				enabled: 1,
				user_type: "System User",
				name: ["like", `%${txt || ""}%`],
			},
			limit: 20,
		})
		.then((rows) => rows || []);
}

function open_technical_evaluation_dialog(frm) {
	return new Promise((resolve, reject) => {
		let resolved = false;
		const d = new frappe.ui.Dialog({
			title: __("Technical Evaluation Assignment"),
			fields: [
				{
					fieldname: "technical_proposal",
					fieldtype: "Attach",
					label: __("Technical Proposal"),
					reqd: 1,
				},
				{
					fieldname: "evaluator_group",
					fieldtype: "Link",
					label: __("Technical Evaluator Group"),
					options: "User Group",
				},
				{
					fieldname: "assigned_evaluators",
					fieldtype: "MultiSelectPills",
					label: __("Technical Evaluators"),
					get_data: get_enabled_users,
				},
				{
					fieldname: "technical_notes",
					fieldtype: "Small Text",
					label: __("Technical Notes"),
				},
			],
			primary_action_label: __("Create Technical Evaluation"),
			primary_action(values) {
				const users = values.assigned_evaluators || [];
				if (!values.evaluator_group && !users.length) {
					frappe.msgprint(
						__(
							"Please assign a Technical Evaluator Group or at least one Technical Evaluator."
						)
					);
					return;
				}
				frappe.call({
					method: "jabeen.services.procurement_manager.submit_for_technical_evaluation",
					args: {
						supplier_quotation: frm.doc.name,
						technical_proposal: values.technical_proposal,
						evaluator_group: values.evaluator_group || null,
						assigned_evaluators: users,
						technical_notes: values.technical_notes || "",
					},
					freeze: true,
					callback(r) {
						if (r.exc) {
							return;
						}
						resolved = true;
						d.hide();
						frm.doc.custom_technical_evaluation = r.message.technical_evaluation;
						if (r.message.modified) {
							frm.doc.modified = r.message.modified;
						}
						resolve();
					},
				});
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
}

function open_assign_technical_evaluator_dialog(frm) {
	return new Promise((resolve, reject) => {
		let resolved = false;
		const d = new frappe.ui.Dialog({
			title: __("Assign Technical Evaluators"),
			fields: [
				{
					fieldname: "evaluator_group",
					fieldtype: "Link",
					label: __("Technical Evaluator Group"),
					options: "User Group",
				},
				{
					fieldname: "assigned_evaluators",
					fieldtype: "MultiSelectPills",
					label: __("Technical Evaluators"),
					get_data: get_enabled_users,
				},
			],
			primary_action_label: __("Assign Evaluators"),
			primary_action(values) {
				const users = values.assigned_evaluators || [];
				if (!values.evaluator_group && !users.length) {
					frappe.msgprint(
						__(
							"Please assign a Technical Evaluator Group or at least one Technical Evaluator."
						)
					);
					return;
				}
				frappe.call({
					method: "jabeen.services.procurement_manager.assign_technical_evaluators",
					args: {
						supplier_quotation: frm.doc.name,
						evaluator_group: values.evaluator_group || null,
						assigned_evaluators: users,
					},
					freeze: true,
					callback(r) {
						if (r.exc) {
							return;
						}
						resolved = true;
						d.hide();
						if (r.message?.technical_evaluation) {
							frm.doc.custom_technical_evaluation = r.message.technical_evaluation;
						}
						if (r.message?.modified) {
							frm.doc.modified = r.message.modified;
						}
						resolve();
					},
				});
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
}

function open_commercial_assignment_dialog(frm) {
	return new Promise((resolve, reject) => {
		let resolved = false;
		const d = new frappe.ui.Dialog({
			title: __("Assign Commercial Committee / Evaluators"),
			fields: [
				{
					fieldname: "commercial_group",
					fieldtype: "Link",
					label: __("Commercial Committee / Group"),
					options: "User Group",
				},
				{
					fieldname: "commercial_evaluators",
					fieldtype: "MultiSelectPills",
					label: __("Commercial Evaluators"),
					get_data: get_enabled_users,
				},
			],
			primary_action_label: __("Assign & Continue"),
			primary_action(values) {
				const users = values.commercial_evaluators || [];
				if (!values.commercial_group && !users.length) {
					frappe.msgprint(
						__(
							"Please select a Commercial Committee / Group or at least one Commercial Evaluator."
						)
					);
					return;
				}
				frappe.call({
					method: "jabeen.services.procurement_manager.set_commercial_assignment",
					args: {
						supplier_quotation: frm.doc.name,
						commercial_group: values.commercial_group || null,
						commercial_evaluators: users,
					},
					freeze: true,
					callback(r) {
						if (r.exc) {
							return;
						}
						resolved = true;
						d.hide();
						frm.doc.custom_commercial_group = values.commercial_group || null;
						frm.doc.custom_commercial_evaluators = users.map((u) => ({ user: u }));
						if (r.message.modified) {
							frm.doc.modified = r.message.modified;
						}
						resolve();
					},
				});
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
}

function open_priority_approval_dialog(frm) {
	return new Promise((resolve, reject) => {
		let resolved = false;
		const d = new frappe.ui.Dialog({
			title: __("Assign Supplier Priority"),
			fields: [
				{
					fieldname: "priority",
					fieldtype: "Int",
					label: __("Priority"),
					reqd: 1,
					default: frm.doc.custom_supplier_priority
						? cint(frm.doc.custom_supplier_priority)
						: 1,
				},
			],
			primary_action_label: __("Submit"),
			primary_action(values) {
				const priority_val = cint(values.priority);
				if (!priority_val || priority_val <= 0) {
					frappe.msgprint(__("Please enter a valid Priority number (1 or greater)."));
					return;
				}
				resolved = true;
				d.hide();
				frm.set_value("custom_supplier_priority", String(priority_val))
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
}
