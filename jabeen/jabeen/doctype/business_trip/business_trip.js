// Copyright (c) 2026, Beveren Software and contributors
// For license information, please see license.txt

frappe.ui.form.on("Business Trip", {
	setup(frm) {
		frm.set_query("to_city", () => {
			return {
				filters: {
					country: frm.doc.to_country || "",
					is_active: 1,
				},
			};
		});
		frm.set_query("from_city", () => {
			return {
				filters: {
					is_active: 1,
				},
			};
		});
	},

	employee(frm) {
		frm.trigger("fetch_policy_defaults");
	},

	to_country(frm) {
		if (frm.doc.to_city) {
			frm.set_value("to_city", "");
		}
		frm.trigger("fetch_policy_defaults");
	},

	to_city(frm) {
		frm.trigger("fetch_policy_defaults");
	},

	ticket_class(frm) {
		if (!frm.doc.employee || !frm.doc.to_country) return;
		frappe.call({
			method: "jabeen.jabeen.doctype.business_trip.business_trip.get_business_trip_policy_defaults",
			args: {
				employee: frm.doc.employee,
				to_country: frm.doc.to_country,
				to_city: frm.doc.to_city,
				ticket_class: frm.doc.ticket_class,
			},
			callback(r) {
				if (r.message) {
					frm.set_value("ticket_amount", r.message.ticket_amount);
				}
			},
		});
	},

	fetch_policy_defaults(frm) {
		if (!frm.doc.employee || !frm.doc.to_country) return;
		frappe.call({
			method: "jabeen.jabeen.doctype.business_trip.business_trip.get_business_trip_policy_defaults",
			args: {
				employee: frm.doc.employee,
				to_country: frm.doc.to_country,
				to_city: frm.doc.to_city,
			},
			callback(r) {
				if (!r.message) return;
				const d = r.message;
				frm.set_value("travel_type", d.travel_type);
				frm.set_value("ticket_class", d.ticket_class);
				frm.set_value("daily_allowance", d.daily_allowance);
				frm.set_value("days_before", d.days_before);
				frm.set_value("after_days", d.after_days);
				frm.set_value("ticket_amount", d.ticket_amount);
			},
		});
	},

	start_date(frm) {
		frm.trigger("recalculate_totals");
	},

	end_date(frm) {
		frm.trigger("recalculate_totals");
	},

	days_before(frm) {
		frm.trigger("recalculate_totals");
	},

	after_days(frm) {
		frm.trigger("recalculate_totals");
	},

	daily_allowance(frm) {
		frm.trigger("recalculate_totals");
	},

	ticket_amount(frm) {
		frm.trigger("recalculate_totals");
	},

	other_allowance(frm) {
		frm.trigger("recalculate_totals");
	},

	other_deduction(frm) {
		frm.trigger("recalculate_totals");
	},

	recalculate_totals(frm) {
		let travel_days = 0;
		if (frm.doc.start_date && frm.doc.end_date) {
			const diff = frappe.datetime.get_diff(frm.doc.end_date, frm.doc.start_date);
			travel_days = diff >= 0 ? diff + 1 : 0;
		}
		const total_days =
			travel_days + cint(frm.doc.days_before || 0) + cint(frm.doc.after_days || 0);
		const total_allowance = flt(total_days * flt(frm.doc.daily_allowance || 0), 2);
		const total_amount = flt(
			total_allowance +
				flt(frm.doc.ticket_amount || 0) +
				flt(frm.doc.other_allowance || 0) -
				flt(frm.doc.other_deduction || 0),
			2
		);

		frm.set_value("travel_days", travel_days);
		frm.set_value("total_days", total_days);
		frm.set_value("total_allowance", total_allowance);
		frm.set_value("total_amount", total_amount);
	},
});
