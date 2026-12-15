"""SLA calculation helpers driven by Holiday List (Working Days) or Calendar Days."""

import datetime

import frappe
from frappe.utils import add_days, date_diff, getdate


def get_sla_holiday_dates(holiday_list: str | None) -> set[datetime.date]:
	if not holiday_list:
		return set()
	rows = frappe.get_all(
		"Holiday",
		filters={"parent": holiday_list},
		pluck="holiday_date",
	)
	return {getdate(d) for d in rows if d}


def calculate_sla_due_date(
	start_date,
	sla_duration: int | float,
	calculation_type: str = "Working Days",
	holiday_list: str | None = None,
) -> datetime.date | None:
	"""Calculate SLA due date from start_date given duration in Calendar Days or Working Days."""
	if not start_date:
		return None

	start = getdate(start_date)
	days = int(sla_duration or 0)
	if days <= 0:
		return start

	if calculation_type == "Calendar Days":
		return getdate(add_days(start, days))

	holidays = get_sla_holiday_dates(holiday_list)
	if not holidays:
		return getdate(add_days(start, days))

	current = start
	counted = 0
	while counted < days:
		current = getdate(add_days(current, 1))
		if current not in holidays:
			counted += 1
	return current


def calculate_elapsed_days(
	start_date,
	end_date,
	calculation_type: str = "Working Days",
	holiday_list: str | None = None,
) -> int:
	"""Calculate elapsed Calendar Days or Working Days between start_date and end_date."""
	if not start_date or not end_date:
		return 0

	start = getdate(start_date)
	end = getdate(end_date)
	if end <= start:
		return 0

	if calculation_type == "Calendar Days":
		return int(date_diff(end, start))

	holidays = get_sla_holiday_dates(holiday_list)
	if not holidays:
		return int(date_diff(end, start))

	current = start
	counted = 0
	while current < end:
		current = getdate(add_days(current, 1))
		if current not in holidays:
			counted += 1
	return counted


def get_sla_start_date(sr_doc):
	"""Return the SLA start date for a Service Request (currently Request Date; extensible to Approved Date)."""
	return sr_doc.transaction_date
