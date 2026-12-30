"""Dashboard connection extensions for Internal Service Management."""

from frappe import _


def extend_material_request_dashboard(data):
	non_standard = dict(data.get("non_standard_fieldnames") or {})
	non_standard["Technical Evaluation"] = "purchase_request"
	non_standard["Blanket Order"] = "custom_purchase_request"
	non_standard["Contract"] = "custom_purchase_request"
	data["non_standard_fieldnames"] = non_standard

	internal_links = dict(data.get("internal_links") or {})
	internal_links["Service Request"] = "jabeen_source_service_request"
	internal_links["Task"] = "jabeen_source_task"
	data["internal_links"] = internal_links

	transactions = list(data.get("transactions") or [])
	transactions.append(
		{
			"label": _("Procurement"),
			"items": ["Technical Evaluation", "Blanket Order", "Contract"],
		}
	)
	transactions.append(
		{
			"label": _("Internal Service"),
			"items": ["Service Request", "Task"],
		}
	)
	data["transactions"] = transactions
	return data


def extend_task_dashboard(data):
	non_standard = dict(data.get("non_standard_fieldnames") or {})
	non_standard.update(
		{
			"Material Request": "jabeen_source_task",
			"Purchase Order": "jabeen_source_task",
			"Purchase Receipt": "jabeen_source_task",
			"Purchase Invoice": "jabeen_source_task",
		}
	)
	data["non_standard_fieldnames"] = non_standard

	internal_links = dict(data.get("internal_links") or {})
	internal_links["Service Request"] = "jabeen_service_request"
	data["internal_links"] = internal_links

	transactions = list(data.get("transactions") or [])
	transactions.append(
		{
			"label": _("Internal Service"),
			"items": [
				"Service Request",
				"Material Request",
				"Purchase Order",
				"Purchase Receipt",
				"Purchase Invoice",
			],
		}
	)
	data["transactions"] = transactions
	return data


def extend_purchase_order_dashboard(data):
	data = _add_service_request_links_to_purchasing_doc(data)
	internal_links = dict(data.get("internal_links") or {})
	internal_links["Material Request"] = "custom_purchase_request"
	internal_links["Supplier Quotation"] = "custom_supplier_quotation"
	internal_links["Request for Quotation"] = "custom_request_for_quotation"
	data["internal_links"] = internal_links

	transactions = list(data.get("transactions") or [])
	ref_group = next((g for g in transactions if g.get("label") == _("Reference")), None)
	if ref_group:
		items = list(ref_group.get("items") or [])
		for dt in ("Material Request", "Supplier Quotation", "Request for Quotation"):
			if dt not in items:
				items.append(dt)
		ref_group["items"] = items
	else:
		transactions.append(
			{
				"label": _("Procurement References"),
				"items": ["Material Request", "Supplier Quotation", "Request for Quotation"],
			}
		)
	data["transactions"] = transactions
	return data


def extend_purchase_receipt_dashboard(data):
	return _add_service_request_links_to_purchasing_doc(data)


def extend_purchase_invoice_dashboard(data):
	data = _add_service_request_links_to_purchasing_doc(data, include_material_request=True)
	internal_links = dict(data.get("internal_links") or {})
	internal_links["Contract"] = "custom_contract"
	data["internal_links"] = internal_links
	transactions = list(data.get("transactions") or [])
	transactions.append({"label": _("Contract"), "items": ["Contract"]})
	data["transactions"] = transactions
	return data


def extend_contract_dashboard(data):
	data = data or {}
	data["fieldname"] = "contract"
	non_standard = dict(data.get("non_standard_fieldnames") or {})
	non_standard["Purchase Invoice"] = "custom_contract"
	data["non_standard_fieldnames"] = non_standard

	internal_links = dict(data.get("internal_links") or {})
	internal_links["Supplier Quotation"] = "custom_supplier_quotation"
	internal_links["Material Request"] = "custom_purchase_request"
	data["internal_links"] = internal_links

	transactions = list(data.get("transactions") or [])
	transactions.append({"label": _("Billing"), "items": ["Purchase Invoice"]})
	transactions.append(
		{
			"label": _("Procurement"),
			"items": ["Supplier Quotation", "Material Request"],
		}
	)
	data["transactions"] = transactions
	return data


def _add_service_request_links_to_purchasing_doc(data, include_material_request: bool = False):
	internal_links = dict(data.get("internal_links") or {})
	internal_links["Service Request"] = "jabeen_source_service_request"
	internal_links["Task"] = "jabeen_source_task"
	if include_material_request and "Material Request" not in internal_links:
		internal_links["Material Request"] = ["items", "material_request"]
	data["internal_links"] = internal_links

	items = ["Service Request", "Task"]
	if include_material_request:
		items.append("Material Request")

	transactions = list(data.get("transactions") or [])
	transactions.append({"label": _("Internal Service"), "items": items})
	data["transactions"] = transactions
	return data


def extend_supplier_quotation_dashboard(data):
	non_standard = dict(data.get("non_standard_fieldnames") or {})
	non_standard["Contract"] = "custom_supplier_quotation"
	data["non_standard_fieldnames"] = non_standard

	transactions = list(data.get("transactions") or [])
	transactions.append(
		{
			"label": _("Technical Evaluation"),
			"items": ["Technical Evaluation"],
		}
	)
	transactions.append(
		{
			"label": _("Contract"),
			"items": ["Contract"],
		}
	)
	data["transactions"] = transactions
	return data


def extend_technical_evaluation_dashboard(data):
	internal_links = dict(data.get("internal_links") or {})
	internal_links["Request for Quotation"] = "request_for_quotation"
	internal_links["Material Request"] = "purchase_request"
	data["internal_links"] = internal_links

	transactions = list(data.get("transactions") or [])
	transactions.append(
		{
			"label": _("Procurement"),
			"items": ["Request for Quotation", "Material Request"],
		}
	)
	data["transactions"] = transactions
	return data
