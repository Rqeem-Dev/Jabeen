// Copyright (c) 2026, Beveren Software and contributors
// For license information, please see license.txt

frappe.ui.form.on("Payroll Settings", {
	setup(frm) {
		frm.set_query("to_city", "business_trip_ticket_policies", (doc, cdt, cdn) => {
			const row = locals[cdt][cdn];
			const filters = { is_active: 1 };
			if (row && row.country) {
				filters.country = row.country;
			}
			return { filters };
		});

		frm.set_query("custom_sport_club_salary_component", () => ({
			filters: { type: "Deduction", disabled: 0 },
		}));
	},
});
