# Copyright (c) 2026, Beveren Software and Contributors
# See license.txt

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import UnitTestCase

from jabeen.api import ess


class TestESS(UnitTestCase):
	def test_ess_page_desk_icon_and_sidebar_exist(self):
		self.assertTrue(frappe.db.exists("Role", "Employee Self Service"))
		self.assertTrue(frappe.db.exists("Page", "ess-dashboard"))
		self.assertEqual(frappe.db.get_value("Page", "ess-dashboard", "title"), "ESS")
		self.assertTrue(frappe.db.exists("Desktop Icon", "ESS"))
		self.assertEqual(frappe.db.get_value("Desktop Icon", "ESS", "link_type"), "Workspace Sidebar")
		self.assertEqual(frappe.db.get_value("Desktop Icon", "ESS", "link_to"), "ESS")
		icon_roles = [r.role for r in frappe.get_doc("Desktop Icon", "ESS").roles]
		self.assertIn("Employee Self Service", icon_roles)
		sidebar = frappe.get_doc("Sidebar", "ESS")
		self.assertEqual(sidebar.items[0].label, "Home")

	def test_dashboard_data_includes_checkins_my_and_team_requests(self):
		with (
			patch.object(ess, "_get_current_employee", return_value=None),
			patch.object(ess, "_get_team_approvals", return_value=[{"name": "BT-0001"}]),
		):
			data = ess.get_ess_dashboard_data()

		self.assertIn("recent_checkins", data)
		self.assertIn("my_requests", data)
		self.assertEqual(data["team_approvals"], [{"name": "BT-0001"}])

	def test_request_details_and_workflow_action(self):
		fake_doc = SimpleNamespace(
			name="HR-OT-0001",
			employee="HR-EMP-0001",
			employee_name="Test Employee",
			posting_date="2026-12-17",
			workflow_state="Awaiting Direct Manager",
			docstatus=0,
			check_permission=lambda _p: None,
		)
		with (
			patch.object(frappe, "get_doc", return_value=fake_doc),
			patch.object(ess, "get_workflow_name", return_value="Overtime Workflow"),
			patch.object(
				ess,
				"get_transitions",
				return_value=[{"action": "Approve", "next_state": "Awaiting HR Officer"}],
			),
		):
			details = ess.get_ess_request_details("Overtime Request", "HR-OT-0001")

		self.assertEqual(details["status"], "Awaiting Direct Manager")
		self.assertEqual(details["actions"][0]["action"], "Approve")

		updated_doc = SimpleNamespace(name="HR-OT-0001", workflow_state="Awaiting HR Officer")
		with (
			patch.object(frappe, "get_doc", return_value=fake_doc),
			patch.object(ess, "get_workflow_name", return_value="Overtime Workflow"),
			patch.object(ess, "apply_workflow", return_value=updated_doc) as mock_apply,
		):
			res = ess.apply_ess_workflow_action("Overtime Request", "HR-OT-0001", "Approve")

		mock_apply.assert_called_once_with(fake_doc, "Approve")
		self.assertEqual(res["status"], "Awaiting HR Officer")

	def test_send_ess_push_notification_forwards_when_enabled(self):
		log_doc = SimpleNamespace(
			name="NL-0001",
			document_type="Business Trip",
			document_name="BT-0001",
			for_user="emp@jabeen.com",
			subject="<b>Business Trip Approved</b>",
			email_content="<p>Your trip is approved.</p>",
		)
		mock_push = MagicMock()
		mock_push.is_enabled.return_value = True

		with patch("frappe.push_notification.PushNotification", return_value=mock_push):
			ess.send_ess_push_notification(log_doc)

		mock_push.send_notification_to_user.assert_called_once()
		args, kwargs = mock_push.send_notification_to_user.call_args
		self.assertEqual(args[0], "emp@jabeen.com")
		self.assertEqual(args[1], "Business Trip Approved")
		self.assertIn("/desk/business-trip/BT-0001", kwargs["link"])

	def test_save_and_load_ess_card_order(self):
		custom_order = ["employee_checkin", "leave_application", "employee"]
		saved = ess.save_ess_card_order(custom_order)
		self.assertEqual(saved[:3], custom_order)
		self.assertEqual(set(saved), set(ess.DEFAULT_CARD_ORDER))

	def test_create_ess_checkin_validates_and_inserts(self):
		fake_emp = SimpleNamespace(name="HR-EMP-0001")
		fake_doc = MagicMock()
		fake_doc.name = "EMP-CHK-0001"
		fake_doc.log_type = "IN"
		fake_doc.time = "2026-12-17 08:00:00"

		with (
			patch.object(ess, "_get_current_employee", return_value=fake_emp),
			patch.object(frappe, "new_doc", return_value=fake_doc),
		):
			res = ess.create_ess_checkin(log_type="IN", latitude=26.4207, longitude=50.0888)

		self.assertEqual(res["name"], "EMP-CHK-0001")
		self.assertEqual(res["log_type"], "IN")
		self.assertEqual(fake_doc.latitude, 26.4207)
		self.assertEqual(fake_doc.longitude, 50.0888)
		fake_doc.insert.assert_called_once()
