"""Explicit ownership registry for all Property Setters managed by the Jabeen app."""

APP_OWNED_PROPERTY_SETTERS: list[dict] = [
	{
		"doc_type": "Material Request",
		"doctype_or_field": "DocType",
		"property": "track_changes",
		"value": "1",
		"property_type": "Check",
		"module": "Jabeen",
	},
	{
		"doc_type": "Overtime Request",
		"doctype_or_field": "DocField",
		"field_name": "posting_date",
		"property": "permlevel",
		"value": "2",
		"property_type": "Int",
		"module": "Jabeen",
	},
]
