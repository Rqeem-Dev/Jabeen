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
			"Expense Claim": "custom_business_trip",
		},
		"internal_links": {
			"Salary Slip": ["Salary Detail", "additional_salary"],
		},
		"transactions": [
			{"label": "Payroll & Expenses", "items": ["Additional Salary", "Salary Slip", "Expense Claim"]},
		],
	}


def extend_expense_claim_dashboard(data: dict) -> dict:
	data = data or {}
	non_standard = dict(data.get("non_standard_fieldnames") or {})
	non_standard["Business Trip"] = "expense_claim"
	non_standard["Education Expense"] = "expense_claim"
	data["non_standard_fieldnames"] = non_standard

	transactions = list(data.get("transactions") or [])
	placed = False
	for group in transactions:
		items = group.get("items") or []
		if group.get("label") == "Reference" or "Employee Advance" in items:
			if "Business Trip" not in items:
				items.append("Business Trip")
			if "Education Expense" not in items:
				items.append("Education Expense")
			placed = True
			break
	if not placed:
		transactions.append({"label": "Reference", "items": ["Business Trip", "Education Expense"]})
	data["transactions"] = transactions
	return data
