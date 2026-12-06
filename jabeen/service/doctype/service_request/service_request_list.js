frappe.listview_settings["Service Request"] = {
	add_fields: ["status", "sla_due_date", "completed_on", "docstatus"],
	get_indicator(doc) {
		if (doc.status === "Completed" || doc.completed_on) {
			return [__("Completed"), "green", "status,=,Completed"];
		}
		if (
			doc.status === "Overdue" ||
			(doc.docstatus === 1 && doc.sla_due_date && doc.sla_due_date < frappe.datetime.get_today())
		) {
			return [__("Overdue"), "red", "status,=,Overdue"];
		}
		if (doc.status === "Pending" || doc.docstatus === 1) {
			return [__("Pending"), "orange", "status,=,Pending"];
		}
		if (doc.status === "Cancelled" || doc.docstatus === 2) {
			return [__("Cancelled"), "red", "status,=,Cancelled"];
		}
		return [__("Draft"), "grey", "status,=,Draft"];
	},
};
