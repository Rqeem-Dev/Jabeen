// Copyright (c) 2026, Beveren Software and contributors
// For license information, please see license.txt

frappe.listview_settings["Payroll Entry"] = {
	add_fields: ["status", "docstatus", "salary_slips_submitted"],
	get_indicator(doc) {
		if (doc.status === "Paid") {
			return [__("Paid"), "green", "status,=,Paid"];
		}
		if (doc.status === "Awaiting Payment") {
			return [__("Awaiting Payment"), "blue", "status,=,Awaiting Payment"];
		}
		if (doc.status === "Awaiting Confirmation") {
			return [__("Awaiting Confirmation"), "orange", "status,=,Awaiting Confirmation"];
		}
		if (doc.status === "Submitted") {
			return [__("Submitted"), "blue", "status,=,Submitted"];
		}
		if (doc.status === "Queued") {
			return [__("Queued"), "orange", "status,=,Queued"];
		}
		if (doc.status === "Failed") {
			return [__("Failed"), "red", "status,=,Failed"];
		}
		if (doc.docstatus === 2 || doc.status === "Cancelled") {
			return [__("Cancelled"), "red", "status,=,Cancelled"];
		}
		return [__("Draft"), "red", "status,=,Draft"];
	},
};
