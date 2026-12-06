from frappe import _


def get_data():
	return {
		"fieldname": "jabeen_service_request",
		"non_standard_fieldnames": {
			"Material Request": "jabeen_source_service_request",
			"Purchase Order": "jabeen_source_service_request",
			"Purchase Receipt": "jabeen_source_service_request",
			"Purchase Invoice": "jabeen_source_service_request",
		},
		"transactions": [
			{
				"label": _("Execution"),
				"items": ["Task"],
			},
			{
				"label": _("External Procurement"),
				"items": ["Material Request", "Purchase Order", "Purchase Receipt", "Purchase Invoice"],
			},
		],
	}
