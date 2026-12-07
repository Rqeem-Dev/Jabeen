// Copyright (c) 2026, Beveren Software and contributors
// For license information, please see license.txt

function get_assigned_users(frm) {
	try {
		return JSON.parse(frm.doc._assign || "[]") || [];
	} catch (e) {
		return [];
	}
}

function apply_item_code_query(frm) {
	frm.set_query("item_code", "items", () => {
		if (frm.doc.material_request_type === "Purchase" && frm.doc.jabeen_request_type === "Service") {
			return {
				query: "erpnext.controllers.queries.item_query",
				filters: {
					is_purchase_item: 1,
					is_stock_item: 0,
					is_fixed_asset: 0,
				},
			};
		}
		if (frm.doc.material_request_type === "Purchase" && frm.doc.jabeen_request_type === "Material") {
			return {
				query: "jabeen.services.procurement_manager.get_material_request_items",
				filters: {
					is_purchase_item: 1,
					request_type: "Material",
				},
			};
		}
		if (frm.doc.material_request_type === "Purchase") {
			return {
				query: "erpnext.controllers.queries.item_query",
				filters: { is_purchase_item: 1 },
			};
		}
		if (frm.doc.material_request_type === "Customer Provided") {
			return {
				query: "erpnext.controllers.queries.item_query",
				filters: { is_stock_item: 1, customer: frm.doc.customer },
			};
		}
		return {
			query: "erpnext.controllers.queries.item_query",
			filters: { is_stock_item: 1 },
		};
	});
}

frappe.ui.form.on("Material Request", {
	setup(frm) {
		apply_item_code_query(frm);
	},

	onload_post_render(frm) {
		apply_item_code_query(frm);
	},

	material_request_type(frm) {
		apply_item_code_query(frm);
	},

	jabeen_request_type(frm) {
		apply_item_code_query(frm);
	},

	onload(frm) {
		if (frm.is_new() && !frm.doc.department) {
			frappe.db.get_value("Employee", { user_id: frappe.session.user }, "department", (r) => {
				if (r && r.department && !frm.doc.department) {
					frm.set_value("department", r.department);
				}
			});
		}
	},

	before_workflow_action(frm) {
		const action = frm.selected_workflow_action || "";
		const state = (frm.doc.workflow_state || "").toLowerCase();
		const assignees = get_assigned_users(frm);

		if (
			frm.doc.material_request_type === "Purchase" &&
			action === "Approve" &&
			state.includes("section head")
		) {
			return new Promise((resolve, reject) => {
				let completed = false;
				const d = new frappe.ui.Dialog({
					title: __("Assign Buyer"),
					fields: [
						{
							fieldname: "buyer",
							fieldtype: "Link",
							label: __("Buyer"),
							options: "User",
							reqd: 1,
							get_query: () => ({
								query: "jabeen.services.procurement_manager.get_buyer_users",
							}),
						},
					],
					primary_action_label: __("Assign & Approve"),
					primary_action(values) {
						frappe.call({
							method: "jabeen.services.procurement_manager.assign_buyer_to_material_request",
							args: {
								name: frm.doc.name,
								buyer: values.buyer,
							},
							freeze: true,
							freeze_message: __("Assigning Buyer..."),
							callback(r) {
								if (!r.exc) {
									completed = true;
									d.hide();
									frm.reload_doc().then(() => resolve());
								}
							},
							error() {
								reject();
							},
						});
					},
					onhide() {
						if (!completed) {
							reject();
						}
					},
				});
				frappe.dom.unfreeze();
				d.show();
			});
		}
	},

	refresh(frm) {
		apply_item_code_query(frm);
		const assignees = get_assigned_users(frm);
		if (
			frm.doc.docstatus === 1 &&
			frm.doc.material_request_type === "Purchase" &&
			assignees.length > 0 &&
			!assignees.includes(frappe.session.user) &&
			!frappe.user.has_role(["System Manager", "Purchase Manager", "Section Head"])
		) {
			setTimeout(() => {
				frm.remove_custom_button(__("Request for Quotation"), __("Create"));
				frm.remove_custom_button(__("Supplier Quotation"), __("Create"));
				frm.remove_custom_button(__("Purchase Order"), __("Create"));
			}, 100);
		}
	},
});
