// Task client script for Internal Service Management

frappe.ui.form.on("Task", {
	refresh(frm) {
		const is_internal_service = Boolean(frm.doc.jabeen_service_request);
		frm.toggle_display("jabeen_internal_service_section", is_internal_service);

		if (!is_internal_service || frm.is_new()) {
			return;
		}

		if (
			frm.doc.jabeen_is_vendor_dependent &&
			!["Completed", "Cancelled"].includes(frm.doc.status)
		) {
			frm.add_custom_button(
				__("Purchase Request"),
				() => {
					frappe.model.open_mapped_doc({
						method: "jabeen.api.internal_service.create_purchase_material_request",
						frm: frm,
						args: {
							task_name: frm.doc.name,
						},
					});
				},
				__("Create")
			);
		}

		frm.add_custom_button(
			__("Service Request"),
			() => {
				frappe.set_route("Form", "Service Request", frm.doc.jabeen_service_request);
			},
			__("View")
		);
	},
});
