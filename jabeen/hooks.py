app_name = "jabeen"
app_title = "Jabeen"
app_publisher = "Beveren Software"
app_description = "An App for Jabeen & Its Subsidiary Companies specific Customization"
app_email = "abid@beverensoftware.com"
app_license = "mit"

required_apps = ["erpnext"]

# Includes in <head>
# ------------------

doctype_js = {
	"Task": "public/js/task.js",
	"SLA Settings": "public/js/sla_settings.js",
	"Payroll Settings": "public/js/payroll_settings.js",
	"Material Request": "public/js/material_request.js",
	"Overtime Request": "public/js/overtime_request.js",
	"Payroll Entry": "public/js/payroll_entry.js",
	"Job Offer": "public/js/job_offer.js",
	"Designation": "public/js/designation.js",
	"Employee": "public/js/employee.js",
	"Salary Structure Assignment": "public/js/salary_structure_assignment.js",
	"Interview Type": "public/js/interview_type.js",
	"Interview Feedback": "public/js/interview_feedback.js",
	"Interview": "public/js/interview.js",
	"Supplier Quotation": "public/js/supplier_quotation.js",
	"Technical Evaluation": "public/js/technical_evaluation.js",
	"Supplier": "public/js/supplier.js",
	"Purchase Order": ["public/js/purchase_order.js", "public/js/finance_review_reason.js"],
	"Purchase Receipt": "public/js/finance_review_reason.js",
	"Purchase Invoice": "public/js/finance_review_reason.js",
	"Contract": "public/js/contract.js",
	"Employee Advance": "public/js/employee_advance.js",
}

doctype_list_js = {
	"Material Request": "public/js/material_request_list.js",
	"ToDo": "public/js/todo_list.js",
}

doctype_tree_js = {
	"Employee Grade": "public/js/employee_grade_tree.js",
}

# Installation & Uninstallation
# -----------------------------

after_install = "jabeen.setup.install.after_install"
after_migrate = "jabeen.setup.install.after_migrate"
before_uninstall = "jabeen.setup.uninstall.before_uninstall"

# Permissions
# -----------

permission_query_conditions = {
	"Service Request": "jabeen.overrides.permissions.get_service_request_permission_query_conditions",
	"Material Request": "jabeen.overrides.permissions.get_material_request_permission_query_conditions",
	"Request for Quotation": "jabeen.overrides.permissions.get_rfq_permission_query_conditions",
	"Supplier Quotation": "jabeen.overrides.permissions.get_supplier_quotation_permission_query_conditions",
	"Technical Evaluation": "jabeen.overrides.permissions.get_technical_evaluation_permission_query_conditions",
	"Purchase Order": "jabeen.overrides.permissions.get_purchase_order_permission_query_conditions",
	"ToDo": "jabeen.overrides.permissions.get_todo_permission_query_conditions",
}

has_permission = {
	"Service Request": "jabeen.overrides.permissions.has_service_request_permission",
	"Task": "jabeen.overrides.permissions.has_task_permission",
	"Material Request": "jabeen.overrides.permissions.has_material_request_permission",
	"Request for Quotation": "jabeen.overrides.permissions.has_rfq_permission",
	"Supplier Quotation": "jabeen.overrides.permissions.has_supplier_quotation_permission",
	"Technical Evaluation": "jabeen.overrides.permissions.has_technical_evaluation_permission",
	"Purchase Order": "jabeen.overrides.permissions.has_purchase_order_permission",
	"ToDo": "jabeen.overrides.permissions.has_todo_permission",
}

# Document Events
# ---------------

doc_events = {
	"Material Request": {
		"before_insert": "jabeen.services.procurement_manager.set_material_request_defaults",
		"validate": "jabeen.services.procurement_manager.set_material_request_defaults",
	},
	"Request for Quotation": {
		"validate": [
			"jabeen.services.procurement_manager.validate_buyer_on_procurement_doc",
			"jabeen.services.procurement_manager.validate_rfq_requirements",
		],
	},
	"Supplier Quotation": {
		"validate": [
			"jabeen.services.procurement_manager.validate_buyer_on_procurement_doc",
			"jabeen.services.procurement_manager.validate_rfq_not_expired_for_quotation",
			"jabeen.services.procurement_manager.validate_supplier_quotation_evaluation",
		],
		"before_submit": "jabeen.services.procurement_manager.validate_supplier_quotation_evaluation",
		"on_cancel": "jabeen.services.procurement_manager.handle_supplier_quotation_cancel",
		"on_trash": "jabeen.services.procurement_manager.handle_supplier_quotation_trash",
	},
	"Technical Evaluation": {
		"validate": "jabeen.services.procurement_manager.populate_purchase_request_reference",
	},
	"Supplier": {
		"before_insert": "jabeen.api.supplier_portal.validate_supplier_onboarding_status",
		"validate": "jabeen.api.supplier_portal.validate_supplier_onboarding_status",
	},
	"Task": {
		"validate": "jabeen.services.internal_service_manager.validate_internal_service_task",
		"on_update": "jabeen.services.internal_service_manager.handle_task_completion",
	},
	"Purchase Order": {
		"before_insert": [
			"jabeen.services.internal_service_manager.propagate_task_reference_on_procurement",
			"jabeen.services.procurement_manager.populate_procurement_department",
		],
		"validate": [
			"jabeen.services.internal_service_manager.propagate_task_reference_on_procurement",
			"jabeen.services.procurement_manager.populate_procurement_department",
			"jabeen.services.procurement_manager.validate_buyer_on_procurement_doc",
			"jabeen.services.procurement_manager.set_purchase_order_defaults_and_validate",
		],
		"on_update_after_submit": "jabeen.services.procurement_manager.retrigger_po_workflow_on_update_items",
	},
	"Purchase Receipt": {
		"before_insert": [
			"jabeen.services.internal_service_manager.propagate_task_reference_on_procurement",
			"jabeen.services.procurement_manager.populate_procurement_department",
		],
		"validate": [
			"jabeen.services.internal_service_manager.propagate_task_reference_on_procurement",
			"jabeen.services.procurement_manager.populate_procurement_department",
		],
	},
	"Purchase Invoice": {
		"before_insert": [
			"jabeen.services.internal_service_manager.propagate_task_reference_on_procurement",
			"jabeen.services.procurement_manager.populate_procurement_department",
		],
		"validate": [
			"jabeen.services.internal_service_manager.propagate_task_reference_on_procurement",
			"jabeen.services.procurement_manager.populate_procurement_department",
		],
	},
	"Contract": {
		"before_insert": "jabeen.services.procurement_manager.populate_procurement_department",
		"validate": "jabeen.services.procurement_manager.populate_procurement_department",
	},
	"Overtime Request": {
		"validate": "jabeen.services.payroll_utils.populate_section_manager",
		"on_submit": "jabeen.services.payroll_utils.on_overtime_request_submit",
	},
	"Item": {
		"validate": "jabeen.services.procurement_manager.enforce_item_disabled_until_approved",
		"on_update": "jabeen.services.procurement_manager.handle_item_workflow_assignment",
	},
	"Job Applicant": {
		"before_insert": "jabeen.services.recruitment_manager.validate_job_applicant",
		"validate": "jabeen.services.recruitment_manager.validate_job_applicant",
	},
	"Job Offer": {
		"validate": [
			"jabeen.services.recruitment_manager.validate_job_offer_prerequisites",
			"jabeen.services.position_grading_policy.validate_grade_against_designation",
		],
		"on_update_after_submit": "jabeen.services.recruitment_manager.validate_job_offer_prerequisites",
	},
	"Employee": {
		"validate": "jabeen.services.position_grading_policy.validate_grade_against_designation",
	},
	"Designation": {
		"validate": "jabeen.services.position_grading_policy.validate_designation_category",
	},
	"Salary Structure Assignment": {
		"validate": "jabeen.services.position_grading_policy.validate_grade_against_designation",
	},
	"Interview Type": {
		"validate": "jabeen.services.recruitment_manager.validate_interview_type",
	},
	"Interview Feedback": {
		"validate": "jabeen.services.recruitment_manager.validate_interview_feedback",
	},
	"Notification Log": {
		"after_insert": "jabeen.api.ess.send_ess_push_notification",
	},
	"Employee Advance": {
		"validate": "jabeen.services.employee_advance_manager.validate_employee_advance",
	},
	"Expense Claim": {
		"before_insert": "jabeen.services.payroll_utils.set_expense_claim_defaults",
	},
	"Salary Slip": {
		"on_submit": "jabeen.services.payroll_utils.sync_sport_club_installments_from_salary_slip",
		"on_cancel": "jabeen.services.payroll_utils.sync_sport_club_installments_from_salary_slip",
	},
	"Payment Entry": {
		"before_submit": "jabeen.services.procurement_manager.validate_payment_entry_attachment",
	},
}

# Scheduled Tasks
# ---------------

scheduler_events = {
	"daily": [
		"jabeen.services.internal_service_manager.update_overdue_service_requests",
		"jabeen.services.procurement_manager.process_rfq_deadlines",
	],
}

# Overriding Dashboards
# ---------------------

override_doctype_dashboards = {
	"Material Request": "jabeen.overrides.dashboards.extend_material_request_dashboard",
	"Task": "jabeen.overrides.dashboards.extend_task_dashboard",
	"Purchase Order": "jabeen.overrides.dashboards.extend_purchase_order_dashboard",
	"Purchase Receipt": "jabeen.overrides.dashboards.extend_purchase_receipt_dashboard",
	"Purchase Invoice": "jabeen.overrides.dashboards.extend_purchase_invoice_dashboard",
	"Contract": "jabeen.overrides.dashboards.extend_contract_dashboard",
	"Overtime Request": "jabeen.overrides.hr_dashboards.extend_overtime_request_dashboard",
	"Business Trip": "jabeen.overrides.hr_dashboards.extend_business_trip_dashboard",
	"Expense Claim": "jabeen.overrides.hr_dashboards.extend_expense_claim_dashboard",
	"Supplier Quotation": "jabeen.overrides.dashboards.extend_supplier_quotation_dashboard",
	"Technical Evaluation": "jabeen.overrides.dashboards.extend_technical_evaluation_dashboard",
}

website_route_rules = [
	{"from_route": "/portal", "to_route": "jabeen_portal"},
	{"from_route": "/supplier-portal", "to_route": "jabeen_portal"},
]

get_website_user_home_page = "jabeen.api.supplier_portal.get_supplier_home_page"

override_whitelisted_methods = {
	"frappe.desk.query_report.run": "jabeen.overrides.general_ledger.run_query_report",
}

ignore_links_on_delete = ["Technical Evaluation"]

jinja = {
	"methods": [
		"jabeen.services.procurement_manager.get_contract_attachment_pages",
	],
}
