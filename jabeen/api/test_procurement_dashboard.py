# Copyright (c) 2026, Jabeen and Contributors
# See license.txt

import json
import unittest

import frappe
from frappe.utils import add_days, today

from jabeen.api.procurement_dashboard import (
	_get_user_role_scope,
	approve_awarded_proposal,
	bulk_assign_commercial_committee,
	bulk_assign_technical_evaluators,
	create_standalone_technical_proposal,
	get_buyer_users,
	get_commercial_evaluator_users,
	get_pr_procurement_details,
	get_procurement_dashboard_summary,
	get_technical_evaluator_users,
	link_existing_commercial_proposal,
	process_commercial_proposal_decision,
	reassign_pr_buyer,
	send_for_awarding,
	submit_commercial_evaluation_batch,
	submit_technical_evaluation_batch,
)


class TestProcurementDashboard(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company = (
			frappe.defaults.get_user_default("Company")
			or frappe.db.get_single_value("Global Defaults", "default_company")
			or frappe.db.get_value("Company", {}, "name")
		)
		cls.warehouse = frappe.db.get_value("Warehouse", {"company": cls.company, "is_group": 0}, "name")
		cls.item_code = frappe.db.get_value("Item", {"is_purchase_item": 1, "disabled": 0}, "name")
		cls.supplier = frappe.db.get_value("Supplier", {"disabled": 0}, "name")

		if not cls.supplier:
			sup = frappe.get_doc(
				{
					"doctype": "Supplier",
					"supplier_name": "Test Dashboard Supplier",
					"supplier_type": "Company",
					"disabled": 0,
				}
			).insert(ignore_permissions=True)
			cls.supplier = sup.name

	def setUp(self):
		frappe.set_user("Administrator")

	def _create_pr(self, approved=True):
		mr = frappe.get_doc(
			{
				"doctype": "Material Request",
				"material_request_type": "Purchase",
				"jabeen_request_type": "Material",
				"company": self.company,
				"transaction_date": today(),
				"schedule_date": add_days(today(), 7),
				"items": [
					{
						"item_code": self.item_code,
						"qty": 5,
						"schedule_date": add_days(today(), 7),
						"warehouse": self.warehouse,
					}
				],
			}
		).insert(ignore_permissions=True)
		if approved:
			frappe.db.set_value(
				"Material Request",
				mr.name,
				{"docstatus": 1, "workflow_state": "Approved"},
			)
			mr.reload()
		return mr

	def _create_sq(self, pr_name, rate=100):
		sq = frappe.get_doc(
			{
				"doctype": "Supplier Quotation",
				"supplier": self.supplier,
				"company": self.company,
				"transaction_date": today(),
				"custom_purchase_request": pr_name,
				"items": [
					{
						"item_code": self.item_code,
						"qty": 5,
						"rate": rate,
						"warehouse": self.warehouse,
					}
				],
			}
		).insert(ignore_permissions=True)
		return sq

	def test_summary_and_pr_drilldown(self):
		pr = self._create_pr()
		sq1 = self._create_sq(pr.name, rate=100)
		sq2 = self._create_sq(pr.name, rate=250)

		summary = get_procurement_dashboard_summary(search=pr.name)
		self.assertFalse(summary["is_tech_evaluator_only"])
		self.assertTrue(any(r["name"] == pr.name for r in summary["purchase_requests"]))
		self.assertTrue(any(r["pr_id"] == pr.name for r in summary["commercial_proposals"]))

		details = get_pr_procurement_details(pr.name)
		self.assertEqual(details["pr"]["name"], pr.name)
		self.assertEqual(len(details["items"]), 1)
		self.assertEqual(len(details["commercial_proposals"]), 2)
		# Verify Lowest / Highest ranking & auto_priority
		self.assertEqual(details["commercial_proposals"][0]["name"], sq1.name)
		self.assertEqual(details["commercial_proposals"][0]["value_label"], "Lowest Value")
		self.assertEqual(details["commercial_proposals"][0]["auto_priority"], "1")
		self.assertEqual(details["commercial_proposals"][1]["name"], sq2.name)
		self.assertEqual(details["commercial_proposals"][1]["value_label"], "Highest Value")

	def test_standalone_te_assign_and_batch_submit(self):
		pr = self._create_pr()
		te_res = create_standalone_technical_proposal(
			purchase_request=pr.name,
			supplier=self.supplier,
			technical_notes="Standalone test proposal",
		)
		te_name = te_res["name"]
		self.assertTrue(frappe.db.exists("Technical Evaluation", te_name))

		assign_res = bulk_assign_technical_evaluators(
			technical_evaluations=json.dumps([te_name]),
			assigned_evaluators="Administrator",
		)
		self.assertIn(te_name, assign_res["updated"])
		self.assertEqual(
			frappe.db.get_value("Technical Evaluation", te_name, "workflow_state"),
			"Awaiting Evaluation",
		)

		submit_res = submit_technical_evaluation_batch(
			purchase_request=pr.name,
			decisions=json.dumps(
				[{"name": te_name, "decision": "Approved", "justification": "Meets all technical specs"}]
			),
			working_sheet="/files/test_working_sheet.xlsx",
		)
		self.assertTrue(any(r["name"] == te_name for r in submit_res["submitted"]))
		te_doc = frappe.get_doc("Technical Evaluation", te_name)
		self.assertEqual(te_doc.workflow_state, "Approved")
		self.assertEqual(te_doc.working_sheet, "/files/test_working_sheet.xlsx")

		sq = self._create_sq(pr.name, rate=100)
		link_res = link_existing_commercial_proposal(technical_evaluation=te_name, supplier_quotation=sq.name)
		self.assertEqual(link_res["supplier_quotation"], sq.name)
		self.assertEqual(
			frappe.db.get_value("Technical Evaluation", te_name, "supplier_quotation"),
			sq.name,
		)

	def test_commercial_decision_send_for_awarding_and_approve(self):
		pr = self._create_pr()
		sq1 = self._create_sq(pr.name, rate=120)
		sq2 = self._create_sq(pr.name, rate=180)
		for sq in (sq1, sq2):
			frappe.db.set_value(
				"Supplier Quotation", sq.name, "workflow_state", "Awaiting Technical Evaluation"
			)
			te_res = create_standalone_technical_proposal(
				purchase_request=pr.name,
				supplier=self.supplier,
				technical_notes=f"TE for {sq.name}",
			)
			te_name = te_res["name"]
			frappe.db.set_value("Technical Evaluation", te_name, "supplier_quotation", sq.name)
			frappe.db.set_value("Supplier Quotation", sq.name, "custom_technical_evaluation", te_name)
			submit_technical_evaluation_batch(
				purchase_request=pr.name,
				decisions=json.dumps([{"name": te_name, "decision": "Approved"}]),
				working_sheet="/files/test_ws.xlsx",
				justification="Tech OK",
			)

		bulk_assign_commercial_committee(
			supplier_quotations=json.dumps([sq1.name, sq2.name]),
			commercial_evaluators="Administrator",
		)
		self.assertEqual(
			frappe.db.get_value("Supplier Quotation", sq1.name, "workflow_state"),
			"Awaiting Commercial Committee",
		)

		batch_res = submit_commercial_evaluation_batch(
			purchase_request=pr.name,
			decisions=json.dumps([{"name": sq1.name, "decision": "Approved", "priority": "1"}]),
		)
		self.assertEqual(batch_res["submitted"][0]["workflow_state"], "Approved")
		self.assertEqual(frappe.db.get_value("Supplier Quotation", sq1.name, "docstatus"), 1)

		award_res = send_for_awarding(purchase_request=pr.name, recommended_sq=sq1.name)
		self.assertEqual(award_res["recommended_sq"], sq1.name)
		self.assertEqual(
			frappe.db.get_value("Supplier Quotation", sq1.name, "workflow_state"),
			"Recommended for Award",
		)

		# PO against non-Awarded SQ must be blocked
		po_blocked = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier,
				"company": self.company,
				"transaction_date": today(),
				"schedule_date": add_days(today(), 7),
				"custom_po_type": "PO Material",
				"custom_purchase_request": pr.name,
				"custom_supplier_quotation": sq1.name,
				"items": [
					{
						"item_code": self.item_code,
						"qty": 5,
						"rate": 120,
						"schedule_date": add_days(today(), 7),
						"warehouse": self.warehouse,
					}
				],
			}
		)
		with self.assertRaises(frappe.ValidationError):
			po_blocked.insert(ignore_permissions=True)

		# CEO approves -> Awarded
		ceo_res = approve_awarded_proposal(supplier_quotation=sq1.name)
		self.assertEqual(ceo_res["workflow_state"], "Awarded")

		details = get_pr_procurement_details(pr.name)
		self.assertEqual(details["awarding"]["recommended"]["name"], sq1.name)

		# PO against Awarded SQ succeeds
		po_ok = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier,
				"company": self.company,
				"transaction_date": today(),
				"schedule_date": add_days(today(), 7),
				"custom_po_type": "PO Material",
				"custom_purchase_request": pr.name,
				"custom_supplier_quotation": sq1.name,
				"items": [
					{
						"item_code": self.item_code,
						"qty": 5,
						"rate": 120,
						"schedule_date": add_days(today(), 7),
						"warehouse": self.warehouse,
					}
				],
			}
		).insert(ignore_permissions=True)
		self.assertTrue(frappe.db.exists("Purchase Order", po_ok.name))

	def test_stage_gating_blocks_commercial_before_te_approval(self):
		pr = self._create_pr()
		sq = self._create_sq(pr.name, rate=150)

		with self.assertRaises(frappe.ValidationError):
			bulk_assign_commercial_committee(
				supplier_quotations=json.dumps([sq.name]),
				commercial_evaluators="Administrator",
			)

		with self.assertRaises(frappe.ValidationError):
			process_commercial_proposal_decision(
				supplier_quotation=sq.name,
				decision="Approved",
				priority="1",
			)

		with self.assertRaises(frappe.ValidationError):
			send_for_awarding(purchase_request=pr.name, recommended_sq=sq.name)

	def test_po_lifecycle_statuses_and_multi_filter(self):
		draft_pr = self._create_pr(approved=False)
		approved_pr = self._create_pr(approved=True)

		summary_pending = get_procurement_dashboard_summary()
		pr_names = {r["name"]: r for r in summary_pending["purchase_requests"]}
		self.assertNotIn(draft_pr.name, pr_names)
		self.assertIn(approved_pr.name, pr_names)
		self.assertEqual(pr_names[approved_pr.name]["status_label"], "New")

		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier,
				"company": self.company,
				"transaction_date": today(),
				"schedule_date": add_days(today(), 7),
				"custom_po_type": "PO Material",
				"custom_purchase_request": approved_pr.name,
				"items": [
					{
						"item_code": self.item_code,
						"qty": 5,
						"rate": 100,
						"schedule_date": add_days(today(), 7),
						"warehouse": self.warehouse,
					}
				],
			}
		).insert(ignore_permissions=True)

		s_po_draft = get_procurement_dashboard_summary(search=approved_pr.name)
		self.assertEqual(s_po_draft["purchase_requests"][0]["status_label"], "PO Issued")

		frappe.db.set_value("Purchase Order", po.name, {"docstatus": 1, "workflow_state": "Approved"})
		s_default_pending = get_procurement_dashboard_summary(search=approved_pr.name)
		self.assertEqual(s_default_pending["purchase_requests"], [])

		s_all = get_procurement_dashboard_summary(search=approved_pr.name, status_filter="__all__")
		self.assertEqual(s_all["purchase_requests"][0]["status_label"], "Completed")

		s_multi = get_procurement_dashboard_summary(
			search=approved_pr.name,
			status_filter=json.dumps(["New", "Completed"]),
		)
		self.assertEqual(len(s_multi["purchase_requests"]), 1)

	def test_role_scope_and_buyer_users(self):
		scope = _get_user_role_scope("Administrator")
		self.assertTrue(scope["is_full_access"])
		self.assertEqual(scope["visible_tabs"], ["pr", "te", "commercial", "awarding"])
		buyers = get_buyer_users()
		self.assertIsInstance(buyers, list)
		evaluators = get_technical_evaluator_users()
		self.assertIsInstance(evaluators, list)
		comm_evaluators = get_commercial_evaluator_users()
		self.assertIsInstance(comm_evaluators, list)

	def test_reassign_buyer(self):
		pr = self._create_pr()
		res = reassign_pr_buyer(purchase_request=pr.name, buyer="Administrator")
		self.assertEqual(res["buyer"], "Administrator")
		assigned = frappe.parse_json(frappe.db.get_value("Material Request", pr.name, "_assign") or "[]")
		self.assertIn("Administrator", assigned)

		res_clear = reassign_pr_buyer(purchase_request=pr.name, buyer="")
		self.assertEqual(res_clear["buyer"], "")
		assigned_after = frappe.parse_json(
			frappe.db.get_value("Material Request", pr.name, "_assign") or "[]"
		)
		self.assertEqual(assigned_after, [])

		res_multi = reassign_pr_buyer(purchase_request=pr.name, buyers=json.dumps(["Administrator"]))
		self.assertEqual(res_multi["buyers"], ["Administrator"])

	def test_pr_filters_and_can_create_po(self):
		pr = self._create_pr(approved=True)
		s_approved = get_procurement_dashboard_summary(
			search=pr.name,
			request_type="Material",
			status_filter="New",
		)
		row2 = next((r for r in s_approved["purchase_requests"] if r["name"] == pr.name), None)
		self.assertIsNotNone(row2)
		self.assertTrue(row2["is_approved"])
		self.assertTrue(row2["can_create_po"])

		frappe.db.set_value("Material Request", pr.name, "per_ordered", 100)
		s_full = get_procurement_dashboard_summary(search=pr.name)
		row3 = next((r for r in s_full["purchase_requests"] if r["name"] == pr.name), None)
		self.assertFalse(row3["can_create_po"])
