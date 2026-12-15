frappe.ui.form.on("Job Offer", {
	status(frm) {
		if (frm.doc.status === "Accepted" && !frm.doc.date_of_joining) {
			frappe.msgprint({
				title: __("Expected Joining Date Required"),
				message: __(
					"Expected Joining Date needs to be filled before marking this Job Offer as Accepted.",
				),
				indicator: "orange",
			});
		}
	},
});
