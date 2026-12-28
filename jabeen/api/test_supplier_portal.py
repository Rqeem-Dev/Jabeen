import frappe
from frappe.tests import UnitTestCase

from jabeen.api.supplier_portal import (
	get_commercial_proposal_details,
	get_rfq_details,
	get_supplier_portal_data,
	invite_supplier_to_portal,
	submit_rfq_quotation,
	update_commercial_proposal,
	update_supplier_onboarding,
)


class TestSupplierPortal(UnitTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.company = frappe.db.get_value("Company", {}, "name")
		self.supplier = frappe.db.get_value("Supplier", {"disabled": 0}, "name") or frappe.db.get_value(
			"Supplier", {}, "name"
		)
		self.other_supplier = frappe.db.get_value("Supplier", {"name": ["!=", self.supplier]}, "name")
		frappe.db.set_value("Supplier", self.supplier, {"disabled": 0, "workflow_state": "Approved"})
		self.item = frappe.db.get_value("Item", {"disabled": 0, "is_purchase_item": 1}, "name")
		if not self.item:
			self.item = frappe.db.get_value("Item", {"disabled": 0}, "name")

	def test_invite_onboarding_and_rfq_proposal_submission(self):
		portal_email = "portal_supplier_test@example.com"
		frappe.db.delete("Portal User", {"user": portal_email, "parent": ["!=", self.supplier]})
		res = invite_supplier_to_portal(
			supplier=self.supplier,
			email=portal_email,
			first_name="Portal Supplier",
			send_welcome_email=0,
		)
		self.assertEqual(res["user"], portal_email)
		user = frappe.get_doc("User", portal_email)
		self.assertEqual(user.user_type, "Website User")
		self.assertEqual([r.role for r in user.roles], ["Supplier"])

		# Create a submitted RFQ inviting self.supplier (not other_supplier)
		warehouse = frappe.db.get_value("Warehouse", {"company": self.company, "is_group": 0}, "name")
		stock_uom = frappe.db.get_value("Item", self.item, "stock_uom") or "Nos"
		rfq = frappe.get_doc(
			{
				"doctype": "Request for Quotation",
				"company": self.company,
				"transaction_date": frappe.utils.nowdate(),
				"custom_valid_till": frappe.utils.add_days(frappe.utils.nowdate(), 7),
				"message_for_supplier": "Please submit Commercial & Technical Proposal",
				"suppliers": [{"supplier": self.supplier}],
				"items": [
					{
						"item_code": self.item,
						"qty": 2,
						"uom": stock_uom,
						"stock_uom": stock_uom,
						"conversion_factor": 1,
						"warehouse": warehouse,
						"schedule_date": frappe.utils.add_days(frappe.utils.nowdate(), 7),
					}
				],
			}
		)
		rfq.insert(ignore_permissions=True)
		rfq.submit()

		# Switch to Website User Supplier
		frappe.set_user(portal_email)
		portal_data = get_supplier_portal_data()
		self.assertEqual(portal_data["supplier"]["name"], self.supplier)
		self.assertIn("enabled_sections", portal_data)
		self.assertTrue(any(r["name"] == rfq.name for r in portal_data["open_rfqs"]))

		rfq_details = get_rfq_details(rfq.name)
		self.assertEqual(len(rfq_details["items"]), 1)

		sub_res = submit_rfq_quotation(
			rfq_name=rfq.name,
			items=[{"rfq_item_name": rfq_details["items"][0]["name"], "qty": 2, "rate": 250}],
			quotation_number="QTN-PORTAL-001",
			technical_proposal="/files/tech_proposal.pdf",
			commercial_proposal="/files/comm_proposal.pdf",
			technical_notes="Portal technical proposal",
		)
		self.assertTrue(sub_res["commercial_proposal"])
		self.assertTrue(sub_res["technical_evaluation"])

		sq = frappe.get_doc("Supplier Quotation", sub_res["commercial_proposal"])
		self.assertIn(sq.workflow_state, ("Awaiting Technical Evaluation", "Awaiting Technical Evaluator"))
		self.assertEqual(sq.custom_technical_evaluation, sub_res["technical_evaluation"])

		# Onboarding update using ZATCA National Address & standard Bank Account
		onb_res = update_supplier_onboarding(
			tax_id="310291100700003",
			cr_no="1010123456",
			address_line1="King Fahd Road",
			address_line2="1234",
			city="Al Olaya",
			county="Riyadh",
			pincode="12345",
			bank_name="Al Rajhi Bank",
			bank_account_no="1234567890",
			iban="SA0380000000608010167519",
			documents=[{"document_name": "VAT Certificate", "attachment": "/files/vat.pdf"}],
		)
		self.assertGreaterEqual(onb_res["onboarding"]["percentage"], 75)
		ba = frappe.db.get_value(
			"Bank Account", {"party_type": "Supplier", "party": self.supplier}, ["bank", "iban"], as_dict=True
		)
		self.assertEqual(ba.bank, "Al Rajhi Bank")
		self.assertEqual(ba.iban, "SA0380000000608010167519")

		prop_details = get_commercial_proposal_details(sub_res["commercial_proposal"])
		self.assertEqual(len(prop_details["items"]), 1)
		self.assertFalse(prop_details["can_edit"])
		self.assertEqual(prop_details["technical_notes"], "Portal technical proposal")
		self.assertRaises(
			frappe.ValidationError,
			update_commercial_proposal,
			name=sub_res["commercial_proposal"],
			items=[{"item_name_row": prop_details["items"][0]["name"], "rate": 250}],
		)

		# Backend enables Allow Supplier to Edit
		frappe.db.set_value(
			"Supplier Quotation", sub_res["commercial_proposal"], "custom_allow_supplier_edit", 1
		)
		unlocked_details = get_commercial_proposal_details(sub_res["commercial_proposal"])
		self.assertTrue(unlocked_details["can_edit"])

		upd_res = update_commercial_proposal(
			name=sub_res["commercial_proposal"],
			items=[{"item_name_row": prop_details["items"][0]["name"], "rate": 250}],
			quotation_number="QT-SUP-UPD-001",
			terms="Updated delivery terms",
			technical_notes="Updated technical notes",
		)
		self.assertEqual(upd_res["grand_total"], 500.0)
		self.assertEqual(
			frappe.db.get_value("Supplier Quotation", sub_res["commercial_proposal"], "quotation_number"),
			"QT-SUP-UPD-001",
		)
		self.assertEqual(
			frappe.db.get_value("Technical Evaluation", sub_res["technical_evaluation"], "technical_notes"),
			"Updated technical notes",
		)

		locked_details = get_commercial_proposal_details(sub_res["commercial_proposal"])
		self.assertFalse(locked_details["can_edit"])
		self.assertTrue(locked_details["supplier_updated"])
		self.assertEqual(
			frappe.db.get_value(
				"Supplier Quotation", sub_res["commercial_proposal"], "custom_allow_supplier_edit"
			),
			0,
		)
		self.assertRaises(
			frappe.ValidationError,
			update_commercial_proposal,
			name=sub_res["commercial_proposal"],
			items=[{"item_name_row": prop_details["items"][0]["name"], "rate": 300}],
		)

		# Submitting without required PDF proposals is blocked
		self.assertRaises(
			frappe.ValidationError,
			submit_rfq_quotation,
			rfq_name=rfq.name,
			items=[{"rfq_item_name": rfq_details["items"][0]["name"], "qty": 2, "rate": 120}],
			quotation_number="QT-DRAFT-001",
		)
		draft_sub = submit_rfq_quotation(
			rfq_name=rfq.name,
			items=[{"rfq_item_name": rfq_details["items"][0]["name"], "qty": 2, "rate": 120}],
			quotation_number="QT-DRAFT-001",
			technical_proposal="/files/tech2.pdf",
			commercial_proposal="/files/comm2.pdf",
		)
		draft_details = get_commercial_proposal_details(draft_sub["commercial_proposal"])
		self.assertFalse(draft_details["can_edit"])
		self.assertRaises(
			frappe.ValidationError,
			update_commercial_proposal,
			name=draft_sub["commercial_proposal"],
			items=[{"item_name_row": draft_details["items"][0]["name"], "rate": 150}],
		)

	def test_onboarding_template_and_purchase_master_manager_activation(self):
		suffix = frappe.generate_hash(length=6)
		tpl = frappe.get_doc(
			{
				"doctype": "Supplier Onboarding Template",
				"template_name": f"Test Two Step Onboarding {suffix}",
				"is_default": 0,
				"steps": [
					{"step_name": "Company & Tax", "is_mandatory": 1},
					{"step_name": "Bank Account", "is_mandatory": 1},
				],
			}
		).insert(ignore_permissions=True)

		sup = frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": f"Test Template Supplier {suffix}",
				"supplier_group": frappe.db.get_value("Supplier Group", {}, "name"),
				"custom_onboarding_template": tpl.name,
			}
		)
		frappe.set_user(
			"test_buyer_a@example.com"
			if frappe.db.exists("User", "test_buyer_a@example.com")
			else "Administrator"
		)
		if frappe.session.user != "Administrator":
			sup.insert(ignore_permissions=True)
			self.assertEqual(sup.disabled, 1)
			sup.disabled = 0
			self.assertRaises(frappe.PermissionError, sup.save)

		# Purchase Master Manager can activate even when onboarding is incomplete
		pmm_email = "test_pmm_onb@example.com"
		if not frappe.db.exists("User", pmm_email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": pmm_email,
					"first_name": "PMM",
					"enabled": 1,
					"user_type": "System User",
					"roles": [{"role": "Purchase Master Manager"}, {"role": "Purchase Manager"}],
				}
			).insert(ignore_permissions=True)
		frappe.set_user("Administrator")
		if sup.is_new():
			sup.insert(ignore_permissions=True)
		frappe.set_user(pmm_email)
		sup.reload()
		self.assertEqual(sup.disabled, 1)
		sup.workflow_state = "Approved"
		sup.disabled = 0
		sup.save(ignore_permissions=True)
		self.assertEqual(sup.disabled, 0)
