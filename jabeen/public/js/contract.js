frappe.ui.form.on("Contract", {
	refresh(frm) {
		if (frm.doc.docstatus === 1 && frm.doc.party_type === "Supplier") {
			frm.add_custom_button(
				__("Purchase Invoice"),
				() => {
					frappe.model.open_mapped_doc({
						method: "jabeen.services.procurement_manager.make_purchase_invoice_from_contract",
						source_name: frm.doc.name,
					});
				},
				__("Create")
			);
		}
	},
});
