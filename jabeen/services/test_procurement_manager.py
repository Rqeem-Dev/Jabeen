import frappe
from frappe.tests import UnitTestCase

from jabeen.overrides.permissions import (
	has_rfq_permission,
	has_supplier_quotation_permission,
	has_technical_evaluation_permission,
)
from jabeen.services.procurement_manager import (
	set_commercial_assignment,
	submit_for_technical_evaluation,
)


class TestProcurementEvaluation(UnitTestCase):
	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_value("Company", {}, "name")
		self.supplier = frappe.db.get_value("Supplier", {"disabled": 0}, "name") or frappe.db.get_value(
			"Supplier", {}, "name"
		)
		if frappe.db.get_value("Supplier", self.supplier, "disabled"):
			frappe.db.set_value("Supplier", self.supplier, {"disabled": 0, "workflow_state": "Approved"})
		self.item = frappe.db.get_value("Item", {"disabled": 0, "is_purchase_item": 1}, "name")
		if not self.item:
			self.item = frappe.db.get_value("Item", {"disabled": 0}, "name")

		self.buyer_a = self._ensure_user("test_buyer_a@example.com", ["Buyer", "Purchase User"])
		self.buyer_b = self._ensure_user("test_buyer_b@example.com", ["Buyer", "Purchase User"])
		self.tech_eval_1 = self._ensure_user("test_tech_1@example.com", ["Technical Evaluator"])
		self.tech_eval_2 = self._ensure_user("test_tech_2@example.com", ["Technical Evaluator"])
		self.comm_eval_1 = self._ensure_user("test_comm_1@example.com", ["Commercial Evaluator"])
		self.comm_eval_2 = self._ensure_user("test_comm_2@example.com", ["Commercial Evaluator"])
		self.pm_user = self._ensure_user("test_pm_eval@example.com", ["Purchase Manager"])

	def _ensure_user(self, email: str, roles: list[str]) -> str:
		if not frappe.db.exists("User", email):
			user = frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": email.split("@")[0],
					"enabled": 1,
					"user_type": "System User",
					"roles": [{"role": r} for r in roles],
				}
			)
			user.insert(ignore_permissions=True)
		else:
			user = frappe.get_doc("User", email)
			existing_roles = {r.role for r in user.roles}
			for r in roles:
				if r not in existing_roles:
					user.append("roles", {"role": r})
			user.save(ignore_permissions=True)
		return email

	def _make_supplier_quotation(self, owner: str) -> "frappe.model.document.Document":
		frappe.set_user(owner)
		sq = frappe.get_doc(
			{
				"doctype": "Supplier Quotation",
				"supplier": self.supplier,
				"company": self.company,
				"transaction_date": frappe.utils.nowdate(),
				"items": [
					{
						"item_code": self.item,
						"qty": 1,
						"rate": 100,
					}
				],
			}
		)
		sq.insert(ignore_permissions=True)
		return sq

	def test_buyer_and_evaluator_visibility(self):
		sq = self._make_supplier_quotation(self.buyer_a)
		self.assertTrue(has_supplier_quotation_permission(sq, user=self.buyer_a))
		self.assertFalse(has_supplier_quotation_permission(sq, user=self.buyer_b))
		self.assertTrue(has_supplier_quotation_permission(sq, user=self.pm_user))
		self.assertFalse(has_supplier_quotation_permission(sq, user=self.comm_eval_1))

		res = submit_for_technical_evaluation(
			supplier_quotation=sq.name,
			technical_proposal="/files/proposal.pdf",
			assigned_evaluators=[self.tech_eval_1],
			technical_notes="Please review specs",
		)
		te = frappe.get_doc("Technical Evaluation", res["technical_evaluation"])

		# Assigned evaluator and Buyer A and Purchase Manager can see TE; Buyer B and unassigned tech_eval_2 cannot
		self.assertTrue(has_technical_evaluation_permission(te, user=self.buyer_a))
		self.assertTrue(has_technical_evaluation_permission(te, user=self.tech_eval_1))
		self.assertTrue(has_technical_evaluation_permission(te, user=self.pm_user))
		self.assertFalse(has_technical_evaluation_permission(te, user=self.buyer_b))
		self.assertFalse(has_technical_evaluation_permission(te, user=self.tech_eval_2))

		# Unassigned evaluator cannot see TE even if state is Draft (before assignment)
		te_draft = frappe.copy_doc(te)
		te_draft.workflow_state = "Draft"
		self.assertFalse(has_technical_evaluation_permission(te_draft, user=self.tech_eval_1))

		# RFQ owner visibility
		rfq_stub = frappe._dict({"owner": self.buyer_a, "_assign": "[]"})
		self.assertTrue(has_rfq_permission(rfq_stub, user=self.buyer_a))
		self.assertFalse(has_rfq_permission(rfq_stub, user=self.buyer_b))
		self.assertTrue(has_rfq_permission(rfq_stub, user=self.pm_user))

	def test_technical_evaluation_gates_and_sync(self):
		sq = self._make_supplier_quotation(self.buyer_a)
		res = submit_for_technical_evaluation(
			supplier_quotation=sq.name,
			technical_proposal="/files/proposal.pdf",
			assigned_evaluators=[self.tech_eval_1],
		)
		te = frappe.get_doc("Technical Evaluation", res["technical_evaluation"])

		# Move SQ to Awaiting Technical Evaluation
		sq.reload()
		sq.workflow_state = "Awaiting Technical Evaluation"
		sq.save(ignore_permissions=True)

		# Assigned Technical Evaluator can read assigned TE, but NOT Supplier Quotation
		frappe.set_user(self.tech_eval_1)
		self.assertFalse(frappe.has_permission("Supplier Quotation", "read", doc=sq.name))
		self.assertRaises(
			frappe.PermissionError, frappe.get_list, "Supplier Quotation", filters={"name": sq.name}
		)
		frappe.set_user(self.buyer_a)

		# While TE is Awaiting Evaluation, no workflow transitions are shown on SQ
		from frappe.model.workflow import get_transitions

		self.assertEqual(get_transitions(sq), [])

		# Cannot accept SQ before Technical Evaluation is Approved
		sq.reload()
		sq.workflow_state = "Awaiting Commercial Assignment"
		self.assertRaises(frappe.ValidationError, sq.save)

		# Technical Evaluation requires justification (working_sheet is optional)
		frappe.set_user(self.tech_eval_1)
		te.workflow_state = "Approved"
		self.assertRaises(frappe.ValidationError, te.save)

		# Approve TE with justification only (working_sheet optional) -> SQ advances to Awaiting Commercial Assignment
		te.reload()
		te.justification = "Meets all technical requirements."
		te.workflow_state = "Approved"
		te.submit()

		sq.reload()
		self.assertEqual(sq.workflow_state, "Awaiting Commercial Assignment")

		# Commercial assignment & visibility
		frappe.set_user(self.buyer_a)
		set_commercial_assignment(sq.name, commercial_evaluators=[self.comm_eval_1])
		sq.reload()
		sq.workflow_state = "Awaiting Commercial Committee"
		sq.save(ignore_permissions=True)

		self.assertTrue(has_supplier_quotation_permission(sq, user=self.comm_eval_1))
		self.assertFalse(has_supplier_quotation_permission(sq, user=self.comm_eval_2))

		# Assigned commercial evaluator must set Priority before approving SQ
		frappe.set_user(self.comm_eval_1)
		sq.workflow_state = "Approved"
		self.assertRaises(frappe.ValidationError, sq.submit)

		sq.reload()
		sq.custom_supplier_priority = "1"
		sq.workflow_state = "Awaiting CEO Approval"
		sq.save(ignore_permissions=True)

		ceo_email = self._ensure_user("test_ceo_proc@example.com", ["CEO", "Purchase Manager"])
		frappe.set_user(ceo_email)
		sq.reload()
		sq.workflow_state = "Approved"
		sq.submit()
		self.assertEqual(sq.docstatus, 1)

	def test_rejected_technical_evaluation_rejects_supplier_quotation(self):
		sq = self._make_supplier_quotation(self.buyer_a)
		res = submit_for_technical_evaluation(
			supplier_quotation=sq.name,
			technical_proposal="/files/proposal.pdf",
			assigned_evaluators=[self.tech_eval_1],
		)
		sq.reload()
		sq.workflow_state = "Awaiting Technical Evaluation"
		sq.save(ignore_permissions=True)

		frappe.set_user(self.tech_eval_1)
		te = frappe.get_doc("Technical Evaluation", res["technical_evaluation"])
		te.working_sheet = "/files/working_sheet.xlsx"
		te.justification = "Does not meet spec."
		te.workflow_state = "Rejected"
		te.submit()

		sq.reload()
		self.assertEqual(sq.workflow_state, "Rejected")

	def test_cancel_and_amend_technical_evaluation(self):
		sq = self._make_supplier_quotation(self.buyer_a)
		res = submit_for_technical_evaluation(
			supplier_quotation=sq.name,
			technical_proposal="/files/proposal.pdf",
			assigned_evaluators=[self.tech_eval_1],
		)
		sq.reload()
		sq.workflow_state = "Awaiting Technical Evaluation"
		sq.save(ignore_permissions=True)

		frappe.set_user(self.tech_eval_1)
		te = frappe.get_doc("Technical Evaluation", res["technical_evaluation"])
		te.working_sheet = "/files/working_sheet.xlsx"
		te.justification = "Approved initially."
		te.workflow_state = "Approved"
		te.submit()

		frappe.set_user("Administrator")
		te.cancel()
		te.reload()
		sq.reload()
		self.assertEqual(te.workflow_state, "Cancelled")
		self.assertIsNone(sq.custom_technical_evaluation)
		self.assertEqual(sq.workflow_state, "Draft")

		# Amend and re-submit without "Cannot link cancelled document" error
		te_amended = frappe.copy_doc(te)
		te_amended.docstatus = 0
		te_amended.amended_from = te.name
		te_amended.workflow_state = "Awaiting Evaluation"
		te_amended.insert(ignore_permissions=True)
		sq.reload()
		self.assertEqual(sq.custom_technical_evaluation, te_amended.name)
		self.assertEqual(sq.workflow_state, "Awaiting Technical Evaluation")

	def test_delete_supplier_quotation_deletes_linked_technical_evaluation(self):
		frappe.set_user("test_buyer_a@example.com")
		sq = frappe.get_doc(
			{
				"doctype": "Supplier Quotation",
				"supplier": self.supplier,
				"company": self.company,
				"transaction_date": frappe.utils.nowdate(),
				"items": [{"item_code": self.item, "qty": 1, "rate": 100}],
			}
		).insert(ignore_permissions=True)

		res = submit_for_technical_evaluation(
			supplier_quotation=sq.name,
			technical_proposal="/files/tech_del_test.pdf",
			assigned_evaluators=[self.tech_eval_1],
			technical_notes="Delete cascade test",
		)
		te_name = res["technical_evaluation"]
		self.assertTrue(frappe.db.exists("Technical Evaluation", te_name))

		frappe.delete_doc("Supplier Quotation", sq.name, ignore_permissions=True)
		self.assertFalse(frappe.db.exists("Supplier Quotation", sq.name))
		self.assertFalse(frappe.db.exists("Technical Evaluation", te_name))
