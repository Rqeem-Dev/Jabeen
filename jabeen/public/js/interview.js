frappe.ui.form.on("Interview", {
	refresh(frm) {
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
	},
});
