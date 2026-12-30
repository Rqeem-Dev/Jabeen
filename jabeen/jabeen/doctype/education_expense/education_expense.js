frappe.ui.form.on("Education Expense", {
	refresh(frm) {
		frm.trigger("recalculate_total");
	},
	recalculate_total(frm) {
		let total = 0;
		(frm.doc.children || []).forEach((r) => {
			total += flt(r.amount);
		});
		frm.set_value("total_amount", flt(total, 2));
	},
});

frappe.ui.form.on("Education Expense Child", {
	date_of_birth(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.date_of_birth) return;
		const dob = frappe.datetime.str_to_obj(row.date_of_birth);
		const ref = frappe.datetime.str_to_obj(frappe.datetime.get_today());
		let age = ref.getFullYear() - dob.getFullYear();
		const m = ref.getMonth() - dob.getMonth();
		if (m < 0 || (m === 0 && ref.getDate() < dob.getDate())) {
			age--;
		}
		frappe.model.set_value(cdt, cdn, "age", age);
	},
	amount(frm) {
		frm.trigger("recalculate_total");
	},
	children_remove(frm) {
		frm.trigger("recalculate_total");
	},
});
