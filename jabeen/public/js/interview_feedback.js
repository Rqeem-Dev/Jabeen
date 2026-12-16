frappe.ui.form.on("Interview Feedback", {
	refresh(frm) {
		render_feedback_percentage(frm);
	},

	interview_type(frm) {
		if (!frm.doc.interview_type) return;
		frappe.db.get_doc("Interview Type", frm.doc.interview_type).then((it) => {
			const map = {};
			(it.expected_skill_set || []).forEach((r) => {
				map[r.skill] = flt(r.custom_weightage);
			});
			(frm.doc.skill_assessment || []).forEach((row) => {
				if (row.skill && map[row.skill] !== undefined) {
					frappe.model.set_value(
						row.doctype,
						row.name,
						"custom_weightage",
						map[row.skill],
					);
				}
			});
		});
	},
});

frappe.ui.form.on("Skill Assessment", {
	custom_score(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row._syncing_rating) return;
		let score = flt(row.custom_score);
		if (score < 0) score = 0;
		if (score > 10) score = 10;
		row._syncing_rating = true;
		frappe.model.set_value(cdt, cdn, "rating", flt(score / 10, 4)).then(() => {
			row._syncing_rating = false;
			recompute_feedback_average(frm);
		});
	},

	rating(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row._syncing_rating) return;
		row._syncing_rating = true;
		frappe.model.set_value(cdt, cdn, "custom_score", flt(flt(row.rating) * 10, 2)).then(() => {
			row._syncing_rating = false;
			recompute_feedback_average(frm);
		});
	},
});

function recompute_feedback_average(frm) {
	const rows = frm.doc.skill_assessment || [];
	if (!rows.length) {
		frm.set_value("average_rating", 0);
		render_feedback_percentage(frm);
		return;
	}
	let weighted_sum = 0;
	let weight_total = 0;
	let simple_sum = 0;
	rows.forEach((r) => {
		const rating = flt(r.rating);
		const w = flt(r.custom_weightage);
		weighted_sum += rating * w;
		weight_total += w;
		simple_sum += rating;
	});
	const avg = weight_total > 0 ? weighted_sum / weight_total : simple_sum / rows.length;
	frm.set_value("average_rating", flt(avg, 4));
	render_feedback_percentage(frm);
}

function render_feedback_percentage(frm) {
	const avg_field = frm.get_field("average_rating");
	if (avg_field && avg_field.$wrapper) {
		const pct = Math.round(flt(frm.doc.average_rating) * 100);
		let badge = avg_field.$wrapper.find(".jabeen-rating-pct");
		if (!badge.length) {
			badge = $(
				'<span class="jabeen-rating-pct text-muted small" style="margin-left: 8px; font-weight: 600;"></span>',
			);
			const target = avg_field.$wrapper.find(".rating, .control-value").first();
			if (target.length) {
				target.append(badge);
			} else {
				avg_field.$wrapper.append(badge);
			}
		}
		badge.text(`(${pct}%)`);
	}
}
