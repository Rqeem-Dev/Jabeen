frappe.ui.form.on("Sport Club Subscription", {
	setup(frm) {
		frm.set_query("city", () => ({
			filters: { country: "Saudi Arabia", is_active: 1 },
		}));

		frm.set_query("club_name", () => ({
			filters: { is_active: 1 },
		}));

		frm.set_query("club_branch", () => ({
			filters: {
				is_active: 1,
				...(frm.doc.club_name ? { club_name: frm.doc.club_name } : {}),
			},
		}));

		frm.set_query("salary_component", () => ({
			filters: { type: "Deduction", disabled: 0 },
		}));
	},

	refresh(frm) {
		load_schedule_preview(frm);
	},

	club_name(frm) {
		if (frm.doc.club_branch) {
			frm.set_value("club_branch", "");
		}
	},
});

function load_schedule_preview(frm) {
	const field = frm.get_field("schedule_preview");
	if (!field || !field.$wrapper) return;

	if (frm.is_new()) {
		field.$wrapper.html(
			`<div class="frappe-card" style="border-radius: var(--border-radius-md, 8px);">
				<div class="frappe-card-body text-muted small" style="padding: 0.9rem 1.1rem;">
					${__("Save this subscription to generate and preview the 12-month deduction schedule.")}
				</div>
			</div>`
		);
		return;
	}

	frappe.call({
		method: "jabeen.jabeen.doctype.sport_club_subscription.sport_club_subscription.get_sport_club_schedule_preview",
		args: { subscription: frm.doc.name },
		callback(r) {
			if (r.message && r.message.html) {
				field.$wrapper.html(r.message.html);
			}
		},
	});
}
