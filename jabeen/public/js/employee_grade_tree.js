frappe.treeview_settings["Employee Grade"] = {
	breadcrumb: "HR",
	title: __("Employee Grade Tree"),
	root_label: "All Grades",
	get_tree_nodes: "jabeen.services.position_grading_policy.get_employee_grade_children",
	add_tree_node: "jabeen.services.position_grading_policy.add_employee_grade_node",
	fields: [
		{
			fieldtype: "Data",
			fieldname: "__newname",
			label: __("Grade Name"),
			reqd: 1,
		},
		{
			fieldtype: "Check",
			fieldname: "custom_is_group",
			label: __("Is Group"),
		},
	],
	ignore_fields: ["parent_employee_grade"],
	onload(treeview) {
		treeview.make_tree();
	},
};
