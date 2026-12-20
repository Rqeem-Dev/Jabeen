frappe.ui.form.on("Employee Advance", {
	refresh(frm) {
		move_currency_section_to_more_info(frm);
		update_advance_amount_description(frm);
	},

	employee(frm) {
		update_advance_amount_description(frm);
	},

	posting_date(frm) {
		update_advance_amount_description(frm);
	},
});

function update_advance_amount_description(frm) {
	const default_desc = __("Allowed: Gross Salary x 2");

	if (!frm.doc.employee) {
		frm.set_df_property("advance_amount", "description", default_desc);
		frm.refresh_field("advance_amount");
		return;
	}

	frappe.call({
		method: "jabeen.services.employee_advance_manager.get_employee_gross_salary",
		args: {
			employee: frm.doc.employee,
			posting_date: frm.doc.posting_date || frappe.datetime.get_today(),
		},
		callback(r) {
			const info = r.message || {};
			const gross = flt(info.gross_salary);
			const max_allowed = flt(info.max_advance_amount);
			const formatted_max = max_allowed.toLocaleString("en-US", {
				minimumFractionDigits: 2,
				maximumFractionDigits: 2,
			});

			let desc;
			if (gross > 0) {
				desc = __("Allowed: Gross Salary x {0} | Maximum: {1}", [
					info.multiplier || 2,
					formatted_max,
				]);
			} else {
				desc = __("Allowed: Gross Salary x 2 (no Salary Structure Assignment found)");
			}

			frm.set_df_property("advance_amount", "description", desc);
			frm.refresh_field("advance_amount");
		},
	});
}

function move_currency_section_to_more_info(frm) {
	// Keep Currency inside More Info, hide duplicate tabs, and keep Connections at the right end.
	const currency_sec = frm.fields_dict.currency_section;
	const more_info_tab = frm.fields_dict.custom_more_info_tab;
	if (currency_sec && more_info_tab && currency_sec.wrapper && more_info_tab.wrapper) {
		const $currency = $(currency_sec.wrapper);
		const $more_info_pane = $(more_info_tab.wrapper);
		if (!$more_info_pane.find($currency).length) {
			$more_info_pane.append($currency);
		}
	}

	const $tabs = frm.layout && frm.layout.tabs_bar;
	if ($tabs && $tabs.length) {
		["more_info_section", "custom_connections_tab"].forEach((fieldname) => {
			$tabs.find(`[data-fieldname="${fieldname}"]`).closest("li").hide();
		});
		const $conn = $tabs.find('[data-fieldname="connections_tab"]').closest("li");
		if ($conn.length) {
			$tabs.append($conn);
		}
	}
}
