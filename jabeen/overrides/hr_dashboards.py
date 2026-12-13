"""Custom dashboard connections for Overtime Request and Business Trip."""


def extend_overtime_request_dashboard(data: dict) -> dict:
	return {
		"fieldname": "ref_docname",
		"non_standard_fieldnames": {
			"Salary Slip": "additional_salary",
		},
		"internal_links": {
			"Salary Slip": ["Salary Detail", "additional_salary"],
		},
		"transactions": [
			{"label": "Payroll", "items": ["Additional Salary", "Salary Slip"]},
		],
	}


def extend_business_trip_dashboard(data: dict) -> dict:
	return {
		"fieldname": "ref_docname",
		"non_standard_fieldnames": {
			"Salary Slip": "additional_salary",
		},
		"internal_links": {
			"Salary Slip": ["Salary Detail", "additional_salary"],
			"Expense Claim": ["Business Trip", "expense_claim"],
		},
		"transactions": [
			{"label": "Payroll & Expenses", "items": ["Additional Salary", "Salary Slip", "Expense Claim"]},
		],
	}
