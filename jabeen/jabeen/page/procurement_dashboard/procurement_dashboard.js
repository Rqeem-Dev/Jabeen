frappe.pages["procurement-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Dashboard"),
		single_column: true,
	});

	wrapper.procurement_hub = new ProcurementHub(page);
};

frappe.pages["procurement-dashboard"].refresh = function (wrapper) {
	if (wrapper.procurement_hub) {
		wrapper.procurement_hub.refresh();
	}
};

class ProcurementHub {
	constructor(page) {
		this.page = page;
		this.state = {
			active_section: "pr", // pr | te | commercial | awarding
			drilldown_pr: null,
			drilldown_subtab: "overview", // overview | te | commercial | awarding
			commercial_filter: "all", // all | pending | approved | rejected
			te_filter: "all", // pending | approved | rejected | all
			company: "",
			status_mode: "pending", // all | pending | approved | rejected
			summary: null,
			pr_details: null,
			working_sheet_url: "",
			te_decisions: {},
			te_justifications: {},
			comm_decisions: {},
			comm_priorities: {},
		};

		this.setup_page_actions();
		this.render_shell();
		this.refresh();
	}

	setup_page_actions(scope = null) {
		this.page.clear_primary_action();
		const can_create_pr =
			!scope ||
			(!scope.is_tech_evaluator_only && !scope.is_commercial_only && !scope.is_ceo_only);
		if (can_create_pr) {
			this.page.set_primary_action(__("New Purchase Request"), () => {
				frappe.new_doc("Material Request");
			});
		}
		this.page.set_secondary_action(__("Refresh"), () => {
			this.refresh();
		});
	}

	render_shell() {
		this.$root = $(`<div class="ph-container"></div>`).appendTo(this.page.main);
	}

	refresh() {
		if (this.state.drilldown_pr) {
			this.load_pr_details(this.state.drilldown_pr);
		} else {
			this.load_summary();
		}
	}

	get_status_filter_arg() {
		return "__all__";
	}

	load_summary() {
		frappe.call({
			method: "jabeen.api.procurement_dashboard.get_procurement_dashboard_summary",
			args: {
				company: this.state.company || undefined,
				status_filter: this.get_status_filter_arg(),
			},
			freeze: false,
			callback: (r) => {
				if (!r.message) return;
				this.state.summary = r.message;
				const scope = r.message.role_scope || {};
				this.setup_page_actions(scope);
				const visible = scope.visible_tabs || ["pr", "te", "commercial", "awarding"];
				if (!visible.includes(this.state.active_section)) {
					this.state.active_section = visible[0] || "pr";
					this.state.status_mode = "pending";
				}
				this.render_level1();
			},
		});
	}

	load_pr_details(pr_name) {
		this.state.drilldown_pr = pr_name;
		frappe.call({
			method: "jabeen.api.procurement_dashboard.get_pr_procurement_details",
			args: { purchase_request: pr_name },
			freeze: true,
			freeze_message: __("Loading Purchase Request details..."),
			callback: (r) => {
				if (!r.message) return;
				this.state.pr_details = r.message;
				this.state.working_sheet_url = "";
				this.state.te_decisions = {};
				this.state.te_justifications = {};
				this.state.comm_decisions = {};
				this.state.comm_priorities = {};
				const scope = r.message.role_scope || {};
				if (scope.is_tech_evaluator_only) {
					this.state.drilldown_subtab = "te";
				} else if (scope.is_commercial_only) {
					this.state.drilldown_subtab = "commercial";
				} else if (scope.is_ceo_only) {
					this.state.drilldown_subtab = "awarding";
				}
				this.render_drilldown();
			},
		});
	}

	render_level1() {
		const data = this.state.summary;
		if (!data) return;

		const kpis = data.kpis || {};
		const scope = data.role_scope || {};
		const visible = scope.visible_tabs || ["pr", "te", "commercial", "awarding"];
		const esc = frappe.utils.escape_html;

		const section_rows_map = {
			pr: data.purchase_requests || [],
			te: data.technical_evaluations || [],
			commercial: data.commercial_proposals || [],
			awarding: data.awarding || [],
		};
		const active_total = (section_rows_map[this.state.active_section] || []).length;
		const status_mode = this.state.status_mode || "pending";

		const filter_by_status = (list, section) => {
			if (status_mode === "all") return list;
			if (section === "pr") {
				if (status_mode === "pending") {
					return list.filter(
						(r) => r.status_label !== "Completed" && r.status_label !== "Rejected"
					);
				}
				if (status_mode === "approved") {
					return list.filter((r) =>
						["Awarded", "PO Issued", "Completed"].includes(r.status_label)
					);
				}
				if (status_mode === "rejected") {
					return list.filter(
						(r) => r.status_label === "Rejected" || r.workflow_state === "Rejected"
					);
				}
			} else if (section === "te") {
				if (status_mode === "pending") {
					return list.filter((r) => !["Approved", "Rejected"].includes(r.te_state));
				}
				if (status_mode === "approved") {
					return list.filter((r) => r.te_state === "Approved");
				}
				if (status_mode === "rejected") {
					return list.filter((r) => r.te_state === "Rejected");
				}
			} else if (section === "commercial") {
				if (status_mode === "pending") {
					return list.filter((r) => !["Approved", "Rejected"].includes(r.comm_state));
				}
				if (status_mode === "approved") {
					return list.filter((r) => r.comm_state === "Approved");
				}
				if (status_mode === "rejected") {
					return list.filter((r) => r.comm_state === "Rejected");
				}
			} else if (section === "awarding") {
				if (status_mode === "pending") {
					return list.filter((r) =>
						["Recommended for Award", "Awaiting CEO Approval"].includes(r.award_state)
					);
				}
				if (status_mode === "approved") {
					return list.filter((r) =>
						["Awarded", "PO Issued", "Completed"].includes(r.award_state)
					);
				}
				if (status_mode === "rejected") {
					return list.filter((r) => r.award_state === "Rejected");
				}
			}
			return list;
		};

		const all_tabs = [
			{
				key: "pr",
				title: __("Purchase Request"),
				count: filter_by_status(section_rows_map.pr, "pr").length,
			},
			{
				key: "te",
				title: __("Technical Evaluation"),
				count: filter_by_status(section_rows_map.te, "te").length,
			},
			{
				key: "commercial",
				title: __("Commercial Proposals"),
				count: filter_by_status(section_rows_map.commercial, "commercial").length,
			},
			{
				key: "awarding",
				title: __("Awarding"),
				count: filter_by_status(section_rows_map.awarding, "awarding").length,
			},
		];
		const tabs = all_tabs.filter((t) => visible.includes(t.key));

		const html = `
			<div class="ph-section-tabs">
				${tabs
					.map(
						(t) => `
					<div class="ph-tab-card ${this.state.active_section === t.key ? "active" : ""}" data-section="${
							t.key
						}">
						<span class="ph-tab-title">${t.title}</span>
						<span class="ph-tab-count">${t.count}</span>
					</div>
				`
					)
					.join("")}
			</div>

			<div class="ph-toolbar">
				<div class="ph-pill-group">
					<button type="button" class="ph-pill-btn ${
						status_mode === "all" ? "active" : ""
					}" data-mainfilter="all">${__("All")} (${active_total})</button>
					<button type="button" class="ph-pill-btn ${
						status_mode === "pending" ? "active" : ""
					}" data-mainfilter="pending">${__("Pending")}</button>
					<button type="button" class="ph-pill-btn ${
						status_mode === "approved" ? "active" : ""
					}" data-mainfilter="approved">${__("Approved")}</button>
					<button type="button" class="ph-pill-btn ${
						status_mode === "rejected" ? "active" : ""
					}" data-mainfilter="rejected">${__("Rejected")}</button>
				</div>
			</div>
			<div class="ph-section-body"></div>
		`;

		this.$root.html(html);

		this.$root.find("[data-mainfilter]").on("click", (e) => {
			this.state.status_mode = $(e.currentTarget).data("mainfilter");
			this.render_level1();
		});

		this.$root.find(".ph-tab-card").on("click", (e) => {
			const next_sec = $(e.currentTarget).data("section");
			this.state.active_section = next_sec;
			this.state.status_mode = "pending";
			this.render_level1();
		});

		const $body = this.$root.find(".ph-section-body");
		if (this.state.active_section === "pr") {
			this.render_pr_table($body, filter_by_status(section_rows_map.pr, "pr"));
		} else if (this.state.active_section === "te") {
			this.render_te_table($body, filter_by_status(section_rows_map.te, "te"));
		} else if (this.state.active_section === "commercial") {
			this.render_commercial_table(
				$body,
				filter_by_status(section_rows_map.commercial, "commercial")
			);
		} else if (this.state.active_section === "awarding") {
			this.render_awarding_table(
				$body,
				filter_by_status(section_rows_map.awarding, "awarding")
			);
		}
	}

	render_pr_table($container, rows) {
		const esc = frappe.utils.escape_html;
		if (!rows.length) {
			$container.html(
				`<div class="ph-card"><div class="ph-empty-state">${__(
					"No Purchase Requests found."
				)}</div></div>`
			);
			return;
		}

		const body_html = rows
			.map((r) => {
				const assignees = r.assignees || [];
				const visible_assignees = assignees.slice(0, 3);
				const extra_count = assignees.length - visible_assignees.length;
				const avatars_html = assignees.length
					? `<span class="ph-assignees-stack">${visible_assignees
							.map((a) => {
								const label = esc(a.full_name || a.user);
								if (a.user_image) {
									return `<span class="ph-avatar-circle" title="${label}"><img src="${esc(
										a.user_image
									)}" alt="${label}" /></span>`;
								}
								const abbr = esc(frappe.get_abbr(a.full_name || a.user, 2));
								const clr = this.get_avatar_color_class(a.full_name || a.user);
								return `<span class="ph-avatar-circle ${clr}" title="${label}">${abbr}</span>`;
							})
							.join("")}${
							extra_count > 0
								? `<span class="ph-avatar-circle ph-avatar-overflow">+${extra_count}</span>`
								: ""
					  }</span>`
					: `+ ${__("Assign")}`;
				const assign_cls = assignees.length
					? "ph-assign-btn"
					: "ph-assign-btn ph-assign-empty";

				let menu_items = "";
				if (r.is_approved) {
					menu_items += `
						<li><a class="dropdown-item ph-act-rfq" data-pr="${esc(r.name)}">${__(
						"Request for Quotation"
					)}</a></li>
						<li><a class="dropdown-item ph-act-sq" data-pr="${esc(r.name)}">${__(
						"Supplier Quotation"
					)}</a></li>
						<li><a class="dropdown-item ph-act-te" data-pr="${esc(r.name)}" data-company="${esc(
						r.company || ""
					)}">${__("Technical Evaluation")}</a></li>
					`;
					if (r.can_create_po) {
						menu_items += `
							<li><a class="dropdown-item ph-act-po" data-pr="${esc(r.name)}">${__("Purchase Order")}</a></li>
						`;
					}
				}

				const action_ctrl = menu_items
					? `<div class="btn-group">
							<button type="button" class="btn btn-xs ph-core-actions-btn ph-action-toggle">
								<span>${__("Actions")}</span>
								${frappe.utils.icon("select", "xs")}
							</button>
							<ul class="dropdown-menu dropdown-menu-right">
								${menu_items}
							</ul>
						</div>`
					: `<span class="text-muted small">-</span>`;

				return `
			<tr class="ph-clickable-row" data-pr="${esc(r.name)}">
				<td><span class="ph-link">${esc(r.name)}</span></td>
				<td>${esc(r.buyer_name || "-")}</td>
				<td>${esc(r.requested_by || "-")}</td>
				<td>${r.schedule_date ? frappe.datetime.str_to_user(r.schedule_date) : "-"}</td>
				<td>${this.status_badge(r.status_label)}</td>
				<td class="text-right">
					<div class="ph-pr-action-wrap">
						<button type="button" class="${assign_cls}" data-pr="${esc(r.name)}" title="${__(
					"Assign / Reassign Buyer"
				)}">
							${avatars_html}
						</button>
						${action_ctrl}
					</div>
				</td>
			</tr>
		`;
			})
			.join("");

		$container.html(`
			<div class="ph-card">
				<div class="ph-table-wrap" style="overflow: visible;">
					<table class="ph-table">
						<thead>
							<tr>
								<th>${__("Purchase Request ID")}</th>
								<th>${__("Buyer Name")}</th>
								<th>${__("Requested By")}</th>
								<th>${__("Required By")}</th>
								<th>${__("Status")}</th>
								<th class="text-right">${__("Action")}</th>
							</tr>
						</thead>
						<tbody>${body_html}</tbody>
					</table>
				</div>
			</div>
		`);

		$container.find(".ph-assign-btn").on("click", (e) => {
			e.stopPropagation();
			const pr_name = $(e.currentTarget).data("pr");
			const row = rows.find((x) => x.name === pr_name);
			this.open_simple_buyer_assign_dialog(pr_name, (row && row.assignees) || []);
		});

		$container.find(".ph-action-toggle").on("click", (e) => {
			e.preventDefault();
			e.stopPropagation();
			const $group = $(e.currentTarget).closest(".btn-group");
			const was_open = $group.hasClass("open");
			$container.find(".btn-group.open").removeClass("open");
			if (!was_open) {
				$group.addClass("open");
			}
		});

		$(document)
			.off("click.ph_dropdown")
			.on("click.ph_dropdown", (e) => {
				if (!$(e.target).closest(".ph-pr-action-wrap .btn-group").length) {
					this.$root.find(".btn-group.open").removeClass("open");
				}
			});

		$container.find(".ph-act-open").on("click", (e) => {
			e.stopPropagation();
			frappe.set_route("Form", "Material Request", $(e.currentTarget).data("pr"));
		});

		$container.find(".ph-act-rfq").on("click", (e) => {
			e.stopPropagation();
			frappe.model.open_mapped_doc({
				method: "erpnext.stock.doctype.material_request.material_request.make_request_for_quotation",
				source_name: $(e.currentTarget).data("pr"),
			});
		});

		$container.find(".ph-act-sq").on("click", (e) => {
			e.stopPropagation();
			frappe.model.open_mapped_doc({
				method: "erpnext.stock.doctype.material_request.material_request.make_supplier_quotation",
				source_name: $(e.currentTarget).data("pr"),
			});
		});

		$container.find(".ph-act-te").on("click", (e) => {
			e.stopPropagation();
			const pr_name = $(e.currentTarget).data("pr");
			const company = $(e.currentTarget).data("company");
			frappe.new_doc("Technical Evaluation", {
				purchase_request: pr_name,
				company: company || undefined,
			});
		});

		$container.find(".ph-act-po").on("click", (e) => {
			e.stopPropagation();
			frappe.model.open_mapped_doc({
				method: "erpnext.stock.doctype.material_request.material_request.make_purchase_order",
				source_name: $(e.currentTarget).data("pr"),
			});
		});

		this.bind_row_clicks($container, "overview");
	}

	get_avatar_color_class(label) {
		const str = String(label || "");
		let hash = 0;
		for (let i = 0; i < str.length; i++) {
			hash = (hash * 31 + str.charCodeAt(i)) % 8;
		}
		return `ph-avatar-c${Math.abs(hash) % 8}`;
	}

	render_hover_avatar_stack(items, empty_label, hover_title) {
		const esc = frappe.utils.escape_html;
		const list = (items || []).filter(Boolean);
		if (!list.length) {
			return `<span class="text-muted">${esc(empty_label || "-")}</span>`;
		}

		const normalized = list.map((item) =>
			typeof item === "string"
				? { full_name: item, user_image: "" }
				: {
						full_name: item.full_name || item.user || "-",
						user_image: item.user_image || "",
				  }
		);
		const visible = normalized.slice(0, 4);
		const extra = normalized.length - visible.length;
		const names_json = esc(JSON.stringify(normalized.map((x) => x.full_name)));

		const circles = visible
			.map((p) => {
				const label = esc(p.full_name);
				const clr = this.get_avatar_color_class(p.full_name);
				if (p.user_image) {
					return `<span class="ph-avatar-circle ${clr}"><img src="${esc(
						p.user_image
					)}" alt="${label}" /></span>`;
				}
				return `<span class="ph-avatar-circle ${clr}">${esc(
					frappe.get_abbr(p.full_name, 2)
				)}</span>`;
			})
			.join("");

		const extra_badge =
			extra > 0 ? `<span class="ph-avatar-circle ph-avatar-overflow">+${extra}</span>` : "";

		return `<span class="ph-hover-avatar-stack ph-assignees-stack" data-hover-title="${esc(
			hover_title || ""
		)}" data-hover-items="${names_json}">${circles}${extra_badge}</span>`;
	}

	bind_hover_popovers($container) {
		const esc = frappe.utils.escape_html;
		const remove_popover = () => {
			$(".ph-hover-popover").remove();
		};
		remove_popover();

		$container
			.find(".ph-hover-avatar-stack")
			.on("mouseenter", (e) => {
				remove_popover();
				const $el = $(e.currentTarget);
				let items = [];
				try {
					items = JSON.parse($el.attr("data-hover-items") || "[]");
				} catch {
					items = [];
				}
				if (!items.length) return;
				const title = $el.attr("data-hover-title") || "";
				const $pop = $(`
					<div class="ph-hover-popover">
						${title ? `<div class="ph-hover-popover-title">${esc(title)}</div>` : ""}
						<ul class="ph-hover-bullet-list">
							${items.map((name) => `<li>${esc(name)}</li>`).join("")}
						</ul>
					</div>
				`).appendTo(document.body);

				const rect = e.currentTarget.getBoundingClientRect();
				const pop_h = $pop.outerHeight();
				const pop_w = $pop.outerWidth();
				let top = rect.top - pop_h - 8;
				if (top < 8) {
					top = rect.bottom + 8;
				}
				let left = rect.left;
				if (left + pop_w > window.innerWidth - 12) {
					left = Math.max(12, window.innerWidth - pop_w - 12);
				}
				$pop.css({ top: `${top}px`, left: `${left}px` });
			})
			.on("mouseleave", remove_popover);
	}

	render_te_table($container, rows) {
		const esc = frappe.utils.escape_html;
		if (!rows.length) {
			$container.html(
				`<div class="ph-card"><div class="ph-empty-state">${__(
					"No Technical Evaluations assigned."
				)}</div></div>`
			);
			return;
		}

		const body_html = rows
			.map((r) => {
				const suppliers_html = this.render_hover_avatar_stack(
					r.supplier_list || [],
					"-",
					__("Suppliers")
				);
				const evaluators_html = this.render_hover_avatar_stack(
					r.evaluator_profiles || [],
					__("Unassigned"),
					__("Technical Evaluators")
				);
				return `
			<tr class="ph-clickable-row" data-pr="${esc(r.pr_id)}">
				<td class="ph-te-id-col"><span class="ph-link">${esc(r.pr_id)}</span></td>
				<td>${this.status_badge(r.te_state)}</td>
				<td>${suppliers_html}</td>
				<td>${evaluators_html}</td>
				<td><strong>${r.total_te || 0}</strong></td>
			</tr>
		`;
			})
			.join("");

		$container.html(`
			<div class="ph-card">
				<div class="ph-table-wrap">
					<table class="ph-table">
						<thead>
							<tr>
								<th>${__("PR ID")}</th>
								<th>${__("Technical Evaluation State")}</th>
								<th>${__("Suppliers")}</th>
								<th>${__("Technical Evaluators")}</th>
								<th>${__("Total Technical Proposals")}</th>
							</tr>
						</thead>
						<tbody>${body_html}</tbody>
					</table>
				</div>
			</div>
		`);

		this.bind_hover_popovers($container);
		this.bind_row_clicks($container, "te");
	}

	render_commercial_table($container, rows) {
		const esc = frappe.utils.escape_html;
		if (!rows.length) {
			$container.html(
				`<div class="ph-card"><div class="ph-empty-state">${__(
					"No Commercial Proposals found."
				)}</div></div>`
			);
			return;
		}

		const body_html = rows
			.map((r) => {
				const suppliers_html = this.render_hover_avatar_stack(
					r.supplier_list || [],
					"-",
					__("Suppliers")
				);
				const evaluators_html = this.render_hover_avatar_stack(
					r.evaluator_profiles || [],
					__("Unassigned"),
					__("Commercial Evaluators")
				);
				return `
			<tr class="ph-clickable-row" data-pr="${esc(r.pr_id)}">
				<td class="ph-te-id-col"><span class="ph-link">${esc(r.pr_id)}</span></td>
				<td>${suppliers_html}</td>
				<td>${evaluators_html}</td>
				<td>${format_currency(r.lowest_net_total || 0, r.currency)}</td>
				<td>${this.status_badge(r.comm_state)}</td>
				<td><strong>${r.total_sq || 0}</strong></td>
			</tr>
		`;
			})
			.join("");

		$container.html(`
			<div class="ph-card">
				<div class="ph-table-wrap">
					<table class="ph-table">
						<thead>
							<tr>
								<th>${__("PR ID")}</th>
								<th>${__("Suppliers")}</th>
								<th>${__("Commercial Evaluators")}</th>
								<th>${__("Lowest Net Value (Excl. VAT)")}</th>
								<th>${__("Commercial Status")}</th>
								<th>${__("Total Commercial Proposals")}</th>
							</tr>
						</thead>
						<tbody>${body_html}</tbody>
					</table>
				</div>
			</div>
		`);

		this.bind_hover_popovers($container);
		this.bind_row_clicks($container, "commercial");
	}

	render_awarding_table($container, rows) {
		const esc = frappe.utils.escape_html;
		if (!rows.length) {
			$container.html(
				`<div class="ph-card"><div class="ph-empty-state">${__(
					"No proposals pending awarding."
				)}</div></div>`
			);
			return;
		}

		const body_html = rows
			.map((r) => {
				const can_approve = Boolean(r.can_ceo_approve && r.recommended_sq);
				return `
				<tr class="ph-clickable-row" data-pr="${esc(r.pr_id)}">
					<td class="ph-te-id-col"><span class="ph-link">${esc(r.pr_id)}</span></td>
					<td>
						<div><strong>${esc(r.recommended_supplier || "-")}</strong></div>
						<div class="text-muted small">${esc(r.recommended_sq || "")}</div>
					</td>
					<td>${format_currency(r.recommended_net_total || 0, r.currency)}</td>
					<td>${this.status_badge(r.award_state)}</td>
					<td class="text-right">
						${
							can_approve
								? `<button class="btn btn-xs btn-success ph-quick-approve" data-sq="${esc(
										r.recommended_sq
								  )}">${__("Approve")}</button>`
								: `<button class="btn btn-xs btn-default">${__("View")}</button>`
						}
					</td>
				</tr>
			`;
			})
			.join("");

		$container.html(`
			<div class="ph-card">
				<div class="ph-table-wrap">
					<table class="ph-table">
						<thead>
							<tr>
								<th>${__("PR ID")}</th>
								<th>${__("Recommended Supplier / Proposal")}</th>
								<th>${__("Net Value (Excl. VAT)")}</th>
								<th>${__("Status")}</th>
								<th class="text-right">${__("Action")}</th>
							</tr>
						</thead>
						<tbody>${body_html}</tbody>
					</table>
				</div>
			</div>
		`);

		$container.find(".ph-quick-approve").on("click", (e) => {
			e.stopPropagation();
			this.approve_awarding($(e.currentTarget).data("sq"));
		});

		this.bind_row_clicks($container, "awarding");
	}

	render_po_table($container, rows) {
		const esc = frappe.utils.escape_html;
		if (!rows.length) {
			$container.html(
				`<div class="ph-card"><div class="ph-empty-state">${__(
					"No Purchase Orders found."
				)}</div></div>`
			);
			return;
		}

		const body_html = rows
			.map((po) => {
				const actions_html = (po.available_actions || [])
					.map((a) => {
						const cls = a.action === "Reject" ? "btn-danger" : "btn-primary";
						return `<button class="btn btn-xs ${cls} ph-po-wf-btn" data-po="${esc(
							po.name
						)}" data-action="${esc(a.action)}" data-enduser="${esc(
							po.custom_end_user || ""
						)}">${esc(a.action)}</button>`;
					})
					.join("");
				return `
				<tr>
					<td><a class="ph-link" href="/desk/purchase-order/${encodeURIComponent(po.name)}">${esc(
					po.name
				)}</a></td>
					<td>${
						po.pr_id
							? `<span class="ph-link ph-open-pr-drill" data-pr="${esc(
									po.pr_id
							  )}">${esc(po.pr_id)}</span>`
							: "-"
					}</td>
					<td>${esc(po.supplier_name || po.supplier || "-")}</td>
					<td>${esc(po.custom_po_type || "-")}</td>
					<td>${format_currency(po.grand_total || 0, po.currency)}</td>
					<td>${this.status_badge(po.workflow_state)}</td>
					<td><div class="ph-actions-cell">${
						actions_html ||
						`<a class="btn btn-xs btn-default" href="/desk/purchase-order/${encodeURIComponent(
							po.name
						)}">${__("Open")}</a>`
					}</div></td>
				</tr>
			`;
			})
			.join("");

		$container.html(`
			<div class="ph-card">
				<div class="ph-table-wrap">
					<table class="ph-table">
						<thead>
							<tr>
								<th>${__("PO ID")}</th>
								<th>${__("Purchase Request")}</th>
								<th>${__("Supplier")}</th>
								<th>${__("Order Type")}</th>
								<th>${__("Grand Total")}</th>
								<th>${__("Workflow Status")}</th>
								<th>${__("Actions")}</th>
							</tr>
						</thead>
						<tbody>${body_html}</tbody>
					</table>
				</div>
			</div>
		`);

		$container.find(".ph-open-pr-drill").on("click", (e) => {
			this.state.drilldown_subtab = "po";
			this.load_pr_details($(e.currentTarget).data("pr"));
		});

		this.bind_po_workflow_buttons($container, false);
	}

	bind_row_clicks($container, default_subtab) {
		$container.find(".ph-open-doc").on("click", (e) => {
			e.stopPropagation();
			frappe.set_route(
				"Form",
				$(e.currentTarget).data("doctype"),
				$(e.currentTarget).data("name")
			);
		});

		$container.find(".ph-clickable-row").on("click", (e) => {
			const pr = $(e.currentTarget).data("pr");
			if (!pr) return;
			this.state.drilldown_subtab = default_subtab;
			this.load_pr_details(pr);
		});
	}

	/* ---------------- LEVEL 2: DRILL-DOWN ---------------- */

	render_drilldown() {
		const details = this.state.pr_details;
		if (!details || !details.pr) return;

		const pr = details.pr;
		const scope = details.role_scope || {};
		const esc = frappe.utils.escape_html;
		const sub = this.state.drilldown_subtab;

		let subtabs = [];
		if (scope.is_tech_evaluator_only) {
			subtabs = [
				{
					key: "te",
					label: `${__("Technical Proposal")} (${
						(details.technical_proposals || []).length
					})`,
				},
			];
		} else if (scope.is_commercial_only) {
			subtabs = [
				{
					key: "commercial",
					label: `${__("Commercial Proposal")} (${
						(details.commercial_proposals || []).length
					})`,
				},
			];
		} else if (scope.is_ceo_only) {
			subtabs = [{ key: "awarding", label: __("Awarding") }];
		} else {
			subtabs = [
				{ key: "overview", label: __("Overview & Items") },
				{
					key: "te",
					label: `${__("Technical Proposal")} (${
						(details.technical_proposals || []).length
					})`,
				},
				{
					key: "commercial",
					label: `${__("Commercial Proposal")} (${
						(details.commercial_proposals || []).length
					})`,
				},
				{ key: "awarding", label: __("Awarding") },
			];
		}

		const html = `
			<div class="ph-drilldown-header">
				<div class="ph-drilldown-top">
					<div class="ph-drilldown-title-wrap">
						<button class="btn btn-default btn-sm ph-back-btn">&larr; ${__("Back")}</button>
						<h3 class="ph-drilldown-title">${esc(pr.name)}</h3>
						${this.status_badge(pr.status_label)}
					</div>
				</div>
				<div class="ph-meta-grid">
					<div class="ph-meta-item">
						<span class="ph-meta-label">${__("Buyer Name")}</span>
						<span class="ph-meta-value">${esc(pr.buyer_name || "-")}</span>
					</div>
					<div class="ph-meta-item">
						<span class="ph-meta-label">${__("Requested By")}</span>
						<span class="ph-meta-value">${esc(pr.requested_by || "-")}</span>
					</div>
					<div class="ph-meta-item">
						<span class="ph-meta-label">${__("Required By")}</span>
						<span class="ph-meta-value">${
							pr.schedule_date ? frappe.datetime.str_to_user(pr.schedule_date) : "-"
						}</span>
					</div>
					<div class="ph-meta-item">
						<span class="ph-meta-label">${__("Company")}</span>
						<span class="ph-meta-value">${esc(pr.company || "-")}</span>
					</div>
					<div class="ph-meta-item">
						<span class="ph-meta-label">${__("PR Status")}</span>
						<span class="ph-meta-value">${esc(pr.workflow_state || "-")}</span>
					</div>
				</div>
			</div>

			<div class="ph-subtabs">
				${subtabs
					.map(
						(t) => `
					<button class="ph-subtab-btn ${sub === t.key ? "active" : ""}" data-subtab="${t.key}">
						${t.label}
					</button>
				`
					)
					.join("")}
			</div>

			<div class="ph-drilldown-body"></div>
		`;

		this.$root.html(html);

		this.$root.find(".ph-back-btn").on("click", () => {
			this.state.drilldown_pr = null;
			this.state.pr_details = null;
			this.load_summary();
		});

		this.$root.find(".ph-open-pr-form").on("click", () => {
			frappe.set_route("Form", "Material Request", pr.name);
		});

		this.$root.find(".ph-reassign-buyer-btn").on("click", () => {
			this.open_reassign_buyer_dialog(pr.name);
		});

		this.$root.find(".ph-create-rfq-btn").on("click", () => {
			frappe.model.open_mapped_doc({
				method: "erpnext.stock.doctype.material_request.material_request.make_request_for_quotation",
				source_name: pr.name,
			});
		});

		this.$root.find(".ph-subtab-btn").on("click", (e) => {
			this.state.drilldown_subtab = $(e.currentTarget).data("subtab");
			this.render_drilldown();
		});

		const $body = this.$root.find(".ph-drilldown-body");
		if (sub === "overview") {
			this.render_pr_overview($body, details);
		} else if (sub === "te") {
			this.render_te_drilldown($body, details);
		} else if (sub === "commercial") {
			this.render_commercial_drilldown($body, details);
		} else if (sub === "awarding") {
			this.render_awarding_drilldown($body, details);
		} else if (sub === "po") {
			this.render_po_drilldown($body, details);
		}
	}

	render_pr_overview($container, details) {
		const esc = frappe.utils.escape_html;
		const items = details.items || [];
		const rfqs = details.rfqs || [];

		const item_rows = items
			.map(
				(it, idx) => `
			<tr>
				<td>${idx + 1}</td>
				<td><strong>${esc(it.item_code)}</strong><div class="text-muted small">${esc(
					it.item_name || ""
				)}</div></td>
				<td>${it.qty || 0} ${esc(it.uom || "")}</td>
				<td>${it.schedule_date ? frappe.datetime.str_to_user(it.schedule_date) : "-"}</td>
			</tr>
		`
			)
			.join("");

		const rfq_rows = rfqs
			.map(
				(r) => `
			<tr>
				<td><a class="ph-link" href="/desk/request-for-quotation/${encodeURIComponent(r.name)}">${esc(
					r.name
				)}</a></td>
				<td>${r.transaction_date ? frappe.datetime.str_to_user(r.transaction_date) : "-"}</td>
				<td>${r.custom_valid_till ? frappe.datetime.str_to_user(r.custom_valid_till) : "-"}</td>
				<td>${this.status_badge(r.status)}</td>
			</tr>
		`
			)
			.join("");

		$container.html(`
			<div class="ph-card">
				<div class="ph-card-header">
					<h4 class="ph-card-title">${__("List of Items")} (${items.length})</h4>
				</div>
				<div class="ph-table-wrap">
					<table class="ph-table">
						<thead>
							<tr>
								<th>#</th>
								<th>${__("Item")}</th>
								<th>${__("Qty / UOM")}</th>
								<th>${__("Required By")}</th>
							</tr>
						</thead>
						<tbody>${
							item_rows ||
							`<tr><td colspan="4" class="text-center text-muted">${__(
								"No items"
							)}</td></tr>`
						}</tbody>
					</table>
				</div>
			</div>

			<div class="ph-card">
				<div class="ph-card-header">
					<h4 class="ph-card-title">${__("Linked Request for Quotations")} (${rfqs.length})</h4>
				</div>
				<div class="ph-table-wrap">
					<table class="ph-table">
						<thead>
							<tr>
								<th>${__("RFQ ID")}</th>
								<th>${__("Date")}</th>
								<th>${__("Valid Till")}</th>
								<th>${__("Status")}</th>
							</tr>
						</thead>
						<tbody>${
							rfq_rows ||
							`<tr><td colspan="4" class="text-center text-muted">${__(
								"No RFQs created yet"
							)}</td></tr>`
						}</tbody>
					</table>
				</div>
			</div>
		`);
	}

	render_te_drilldown($container, details) {
		const esc = frappe.utils.escape_html;
		const all_rows = details.technical_proposals || [];
		const pr_name = details.pr.name;
		const scope = details.role_scope || {};
		const te_filter = this.state.te_filter || "all";

		const rows = all_rows.filter((te) => {
			const wf = te.workflow_state || "Draft";
			if (te_filter === "pending") {
				return te.docstatus === 0 && wf !== "Approved" && wf !== "Rejected";
			}
			if (te_filter === "approved") return wf === "Approved";
			if (te_filter === "rejected") return wf === "Rejected";
			return true;
		});

		const has_pending = all_rows.some(
			(r) =>
				r.docstatus === 0 &&
				r.workflow_state !== "Approved" &&
				r.workflow_state !== "Rejected"
		);
		const staged_count = Object.values(this.state.te_decisions).filter(Boolean).length;

		const body_html = rows
			.map((te) => {
				const chips = [];
				const tech_files =
					te.technical_attachments && te.technical_attachments.length
						? te.technical_attachments
						: te.technical_proposal
						? [
								{
									file_url: te.technical_proposal,
									file_name: __("Technical Proposal"),
								},
						  ]
						: [];
				tech_files.forEach((f, idx) => {
					const label =
						tech_files.length > 1
							? `${__("Technical Proposal")} ${idx + 1}`
							: __("Technical Proposal");
					chips.push(
						`<a class="ph-attach-chip" target="_blank" href="${esc(
							f.file_url
						)}" title="${esc(f.file_name || label)}">${label}</a>`
					);
				});
				if (te.working_sheet) {
					chips.push(
						`<a class="ph-attach-chip ph-attach-ws" target="_blank" href="${esc(
							te.working_sheet
						)}">${__("Working Sheet")}</a>`
					);
				}
				const attachment_html = `<div class="ph-attach-group">${chips.join(
					""
				)}<button type="button" class="btn btn-xs btn-default ph-add-attach-btn" data-doctype="Technical Evaluation" data-name="${esc(
					te.name
				)}" title="${__("Add Attachments")}" aria-label="${__(
					"Add Attachments"
				)}">${frappe.utils.icon("attachment", "xs")}</button></div>`;

				const is_final =
					te.docstatus === 1 ||
					te.workflow_state === "Approved" ||
					te.workflow_state === "Rejected";

				const just_val =
					this.state.te_justifications[te.name] !== undefined
						? this.state.te_justifications[te.name]
						: te.justification || "";
				const just_ctrl = is_final
					? `<span class="small text-muted">${esc(te.justification || "-")}</span>`
					: `<input type="text" class="form-control input-xs ph-te-just-input" data-te="${esc(
							te.name
					  )}" value="${esc(just_val)}" placeholder="${__("Justification...")}" />`;

				const eval_profiles = te.assigned_evaluator_profiles || [];
				let eval_html = "";
				if (eval_profiles.length) {
					const first_name = esc(eval_profiles[0].full_name || eval_profiles[0].user);
					const extra = eval_profiles.length > 1 ? ` +${eval_profiles.length - 1}` : "";
					eval_html = `<button type="button" class="ph-eval-chip ph-te-assign-row" data-te="${esc(
						te.name
					)}" title="${__("Assign / Reassign Evaluator")}">
						${this.render_assignee_avatars(eval_profiles)}
						<span>${first_name}${extra}</span>
					</button>`;
				} else if (!is_final && !scope.is_tech_evaluator_only) {
					eval_html = `<button type="button" class="ph-assign-btn ph-assign-empty ph-te-assign-row" data-te="${esc(
						te.name
					)}" title="${__("Assign Evaluator")}">+ ${__("Assign")}</button>`;
				}

				const decision_val = this.state.te_decisions[te.name] || "";
				let action_btns = "";
				if (!is_final) {
					action_btns = `
						<button type="button" class="btn btn-xs ph-te-decision-btn ph-te-approve-btn ${
							decision_val === "Approve" ? "active" : ""
						}" data-te="${esc(te.name)}" data-decision="Approve">${__(
						"Approve"
					)}</button>
						<button type="button" class="btn btn-xs ph-te-decision-btn ph-te-reject-btn ${
							decision_val === "Reject" ? "active" : ""
						}" data-te="${esc(te.name)}" data-decision="Reject">${__(
						"Reject"
					)}</button>
					`;
				} else if (
					te.workflow_state === "Approved" &&
					!te.supplier_quotation &&
					!scope.is_tech_evaluator_only
				) {
					action_btns = `
						<div class="btn-group">
							<button type="button" class="btn btn-xs ph-core-actions-btn ph-action-toggle">
								<span>${__("Actions")}</span>
								${frappe.utils.icon("select", "xs")}
							</button>
							<ul class="dropdown-menu dropdown-menu-right">
								<li><a class="dropdown-item ph-te-create-new-sq" data-te="${esc(te.name)}" data-supplier="${esc(
						te.supplier || ""
					)}">${__("Create New Commercial Proposal")}</a></li>
								<li><a class="dropdown-item ph-te-link-sq" data-te="${esc(te.name)}">${__(
						"Link Existing Commercial Proposal"
					)}</a></li>
							</ul>
						</div>
					`;
				}

				return `
				<tr>
					<td class="ph-te-id-col"><a class="ph-link" href="/desk/technical-evaluation/${encodeURIComponent(
						te.name
					)}">${esc(te.name)}</a></td>
					<td><strong>${esc(te.supplier_name || te.supplier || "-")}</strong></td>
					<td>${attachment_html}</td>
					<td>${just_ctrl}</td>
					<td>${this.status_badge(te.workflow_state)}</td>
					<td class="text-right">
						<div class="ph-pr-action-wrap">
							${action_btns}
							${eval_html}
						</div>
					</td>
				</tr>
			`;
			})
			.join("");

		$container.html(`
			<div class="ph-card">
				<div class="ph-card-header">
					<div class="ph-actions-cell">
						<h4 class="ph-card-title">${__("Technical Evaluations")}</h4>
						<div class="ph-pill-group">
							<button class="ph-pill-btn ${te_filter === "all" ? "active" : ""}" data-tefilter="all">${__(
			"All"
		)} (${all_rows.length})</button>
							<button class="ph-pill-btn ${
								te_filter === "pending" ? "active" : ""
							}" data-tefilter="pending">${__("Pending")}</button>
							<button class="ph-pill-btn ${
								te_filter === "approved" ? "active" : ""
							}" data-tefilter="approved">${__("Approved")}</button>
							<button class="ph-pill-btn ${
								te_filter === "rejected" ? "active" : ""
							}" data-tefilter="rejected">${__("Rejected")}</button>
						</div>
					</div>
					<div class="ph-actions-cell ph-pr-action-wrap">
						${
							!scope.is_tech_evaluator_only
								? `<div class="btn-group">
										<button type="button" class="btn btn-xs ph-core-actions-btn ph-action-toggle">
											<span>${__("Actions")}</span>
											${frappe.utils.icon("select", "xs")}
										</button>
										<ul class="dropdown-menu dropdown-menu-right">
											<li><a class="dropdown-item ph-new-standalone-te">${__("New Technical Proposal")}</a></li>
											<li><a class="dropdown-item ph-assign-all-te">${__("Assign All")}</a></li>
										</ul>
								   </div>`
								: ""
						}
						${
							has_pending
								? `<button class="btn btn-xs btn-primary ph-save-te-btn">${__(
										"Save"
								  )}${staged_count ? ` (${staged_count})` : ""}</button>`
								: ""
						}
					</div>
				</div>
				<div class="ph-table-wrap">
					<table class="ph-table">
						<thead>
							<tr>
								<th class="ph-te-id-col">${__("TE ID")}</th>
								<th>${__("Supplier")}</th>
								<th>${__("Attachments")}</th>
								<th>${__("Justification")}</th>
								<th>${__("Status")}</th>
								<th class="text-right">${__("Action")}</th>
							</tr>
						</thead>
						<tbody>${
							body_html ||
							`<tr><td colspan="6" class="text-center text-muted">${__(
								"No Technical Evaluations match this filter."
							)}</td></tr>`
						}</tbody>
					</table>
				</div>
			</div>
		`);

		$container.find("[data-tefilter]").on("click", (e) => {
			this.state.te_filter = $(e.currentTarget).data("tefilter");
			this.render_te_drilldown($container, details);
		});

		$container.find(".ph-te-just-input").on("input", (e) => {
			const $in = $(e.currentTarget);
			this.state.te_justifications[$in.data("te")] = $in.val();
		});

		$container.find(".ph-te-decision-btn").on("click", (e) => {
			const $btn = $(e.currentTarget);
			const te_name = $btn.data("te");
			const dec = $btn.data("decision");
			this.state.te_decisions[te_name] = this.state.te_decisions[te_name] === dec ? "" : dec;
			this.render_te_drilldown($container, details);
		});

		$container.find(".ph-te-assign-row").on("click", (e) => {
			if (scope.is_tech_evaluator_only) return;
			const te_name = $(e.currentTarget).data("te");
			const te_row = all_rows.find((x) => x.name === te_name);
			if (!te_row || te_row.docstatus === 1) return;
			this.open_simple_te_assign_dialog([te_name], te_row.assigned_evaluators || []);
		});

		$container.find(".ph-action-toggle").on("click", (e) => {
			e.preventDefault();
			e.stopPropagation();
			const $group = $(e.currentTarget).closest(".btn-group");
			const was_open = $group.hasClass("open");
			$container.find(".btn-group.open").removeClass("open");
			if (!was_open) $group.addClass("open");
		});

		$(document)
			.off("click.ph_te_dropdown")
			.on("click.ph_te_dropdown", (e) => {
				if (!$(e.target).closest(".ph-pr-action-wrap .btn-group").length) {
					$container.find(".btn-group.open").removeClass("open");
				}
			});

		$container.find(".ph-te-create-new-sq").on("click", (e) => {
			const $btn = $(e.currentTarget);
			frappe.new_doc("Supplier Quotation", {
				supplier: $btn.data("supplier") || undefined,
				custom_purchase_request: pr_name,
				custom_technical_evaluation: $btn.data("te"),
				company: details.pr.company || undefined,
			});
		});

		$container.find(".ph-te-link-sq").on("click", (e) => {
			this.open_link_sq_dialog($(e.currentTarget).data("te"), pr_name);
		});

		$container.find(".ph-new-standalone-te").on("click", () => {
			this.open_standalone_te_dialog(pr_name, details.rfqs || []);
		});

		$container.find(".ph-assign-all-te").on("click", () => {
			const te_names = all_rows.filter((r) => r.docstatus === 0).map((r) => r.name);
			if (!te_names.length) {
				frappe.msgprint(__("No pending Technical Evaluations available to assign."));
				return;
			}
			this.open_simple_te_assign_dialog(te_names, []);
		});

		$container.find(".ph-add-attach-btn").on("click", (e) => {
			const $btn = $(e.currentTarget);
			this.open_add_attachments_dialog($btn.data("doctype"), $btn.data("name"), pr_name);
		});

		$container.find(".ph-save-te-btn").on("click", () => {
			const decisions = [];
			const missing_just = [];
			Object.keys(this.state.te_decisions).forEach((te) => {
				if (this.state.te_decisions[te]) {
					const row_just = (this.state.te_justifications[te] || "").trim();
					if (!row_just) missing_just.push(te);
					decisions.push({
						name: te,
						decision:
							this.state.te_decisions[te] === "Approve" ? "Approved" : "Rejected",
						justification: row_just,
					});
				}
			});
			if (!decisions.length) {
				frappe.msgprint(
					__(
						"Please click Approve or Reject on at least one Technical Evaluation first."
					)
				);
				return;
			}
			if (missing_just.length) {
				frappe.msgprint(
					__("Please enter Justification for: {0}", [missing_just.join(", ")])
				);
				return;
			}
			frappe.confirm(__("Submit {0} Technical Evaluation(s)?", [decisions.length]), () => {
				frappe.call({
					method: "jabeen.api.procurement_dashboard.submit_technical_evaluation_batch",
					args: {
						purchase_request: pr_name,
						decisions: JSON.stringify(decisions),
					},
					freeze: true,
					callback: () => {
						frappe.show_alert({
							message: __("Technical Evaluation submitted"),
							indicator: "green",
						});
						this.load_pr_details(pr_name);
					},
				});
			});
		});
	}

	render_commercial_drilldown($container, details) {
		const esc = frappe.utils.escape_html;
		const all_rows = details.commercial_proposals || [];
		const pr_name = details.pr.name;
		const filter_mode = this.state.commercial_filter || "all";

		const rows = all_rows.filter((sq) => {
			const wf = sq.workflow_state || "Draft";
			if (filter_mode === "pending") {
				return sq.docstatus === 0 && wf !== "Approved" && wf !== "Rejected";
			}
			if (filter_mode === "approved") return wf === "Approved";
			if (filter_mode === "rejected") return wf === "Rejected";
			return true;
		});

		const assignable_sqs = all_rows
			.filter((sq) => sq.can_assign_commercial)
			.map((sq) => sq.name);

		const body_html = rows
			.map((sq) => {
				const hl_badge =
					sq.value_label === "Lowest Value" || sq.value_label === "Highest Value"
						? `<span class="ph-badge ${
								sq.value_label === "Lowest Value"
									? "ph-badge-green"
									: "ph-badge-orange"
						  }">${esc(sq.value_label)}</span>`
						: "";
				const priority =
					this.state.comm_priorities[sq.name] !== undefined
						? this.state.comm_priorities[sq.name]
						: sq.custom_supplier_priority || sq.auto_priority || "";
				const priority_cls =
					String(priority) === "1"
						? "ph-priority-pill ph-priority-1"
						: "ph-priority-pill";
				const is_editable =
					sq.docstatus === 0 &&
					sq.workflow_state !== "Approved" &&
					sq.workflow_state !== "Awarded" &&
					sq.workflow_state !== "Rejected";

				const priority_ctrl = is_editable
					? `<input type="text" class="form-control input-xs ph-comm-priority-input" data-sq="${esc(
							sq.name
					  )}" value="${esc(String(priority))}" />`
					: `<span class="${priority_cls}">${esc(String(priority || "-"))}</span>`;

				const comm_profiles = sq.commercial_evaluator_profiles || [];
				let eval_html = "";
				if (comm_profiles.length) {
					const first_name = esc(comm_profiles[0].full_name || comm_profiles[0].user);
					const extra = comm_profiles.length > 1 ? ` +${comm_profiles.length - 1}` : "";
					eval_html = `<button type="button" class="ph-eval-chip ph-comm-assign-row" data-sq="${esc(
						sq.name
					)}" title="${__("Assign / Reassign Commercial Committee")}">
						${this.render_assignee_avatars(comm_profiles)}
						<span>${first_name}${extra}</span>
					</button>`;
				} else if (sq.can_assign_commercial) {
					eval_html = `<button type="button" class="ph-assign-btn ph-assign-empty ph-comm-assign-row" data-sq="${esc(
						sq.name
					)}" title="${__("Assign Commercial Committee")}">+ ${__("Assign")}</button>`;
				}

				const staged_dec = this.state.comm_decisions[sq.name] || "";
				let actions_html = "";
				if (sq.can_commercial_decide) {
					actions_html += `<button type="button" class="btn btn-xs ph-te-decision-btn ph-te-approve-btn ph-comm-decision-btn ${
						staged_dec === "Approved" ? "active" : ""
					}" data-sq="${esc(sq.name)}" data-decision="Approved">${__(
						"Approve"
					)}</button>`;
					actions_html += `<button type="button" class="btn btn-xs ph-te-decision-btn ph-te-reject-btn ph-comm-decision-btn ${
						staged_dec === "Rejected" ? "active" : ""
					}" data-sq="${esc(sq.name)}" data-decision="Rejected">${__(
						"Reject"
					)}</button>`;
				}
				if (sq.can_award) {
					actions_html += `<button type="button" class="btn btn-xs btn-primary ph-send-award" data-sq="${esc(
						sq.name
					)}">${__("Award")}</button>`;
				}

				const sq_chips = (sq.attachments || []).map(
					(f, idx) =>
						`<a class="ph-attach-chip" target="_blank" href="${esc(
							f.file_url
						)}" title="${esc(f.file_name || __("Attachment"))}">${esc(
							f.file_name || `${__("Attachment")} ${idx + 1}`
						)}</a>`
				);
				const sq_attach_html = `<div class="ph-attach-group">${sq_chips.join(
					""
				)}<button type="button" class="btn btn-xs btn-default ph-add-attach-btn" data-doctype="Supplier Quotation" data-name="${esc(
					sq.name
				)}" title="${__("Add Attachments")}" aria-label="${__(
					"Add Attachments"
				)}">${frappe.utils.icon("attachment", "xs")}</button></div>`;

				return `
				<tr data-sq="${esc(sq.name)}">
					<td class="ph-te-id-col"><a class="ph-link" href="/desk/supplier-quotation/${encodeURIComponent(
						sq.name
					)}">${esc(sq.name)}</a></td>
					<td class="ph-comm-supplier-col"><strong>${esc(sq.supplier_name || sq.supplier)}</strong></td>
					<td>
						<div>${format_currency(sq.net_total || 0, sq.currency)}</div>
						${hl_badge}
					</td>
					<td>${priority_ctrl}</td>
					<td>${sq_attach_html}</td>
					<td class="ph-comm-status-col">${this.status_badge(sq.workflow_state)}</td>
					<td class="text-right">
						<div class="ph-pr-action-wrap">
							${actions_html}
							${eval_html}
							${!actions_html && !eval_html ? `<span class="text-muted small">-</span>` : ""}
						</div>
					</td>
				</tr>
			`;
			})
			.join("");

		const has_pending_comm = all_rows.some((r) => r.can_commercial_decide);
		const staged_comm_count = Object.values(this.state.comm_decisions).filter(Boolean).length;

		$container.html(`
			<div class="ph-card">
				<div class="ph-card-header">
					<div class="ph-actions-cell">
						<h4 class="ph-card-title">${__("Commercial Proposals")}</h4>
						<div class="ph-pill-group">
							<button class="ph-pill-btn ${filter_mode === "all" ? "active" : ""}" data-cfilter="all">${__(
			"All"
		)} (${all_rows.length})</button>
							<button class="ph-pill-btn ${
								filter_mode === "pending" ? "active" : ""
							}" data-cfilter="pending">${__("Pending")}</button>
							<button class="ph-pill-btn ${
								filter_mode === "approved" ? "active" : ""
							}" data-cfilter="approved">${__("Approved")}</button>
							<button class="ph-pill-btn ${
								filter_mode === "rejected" ? "active" : ""
							}" data-cfilter="rejected">${__("Rejected")}</button>
						</div>
					</div>
					<div class="ph-actions-cell ph-pr-action-wrap">
						<div class="btn-group">
							<button type="button" class="btn btn-xs ph-core-actions-btn ph-action-toggle">
								<span>${__("Actions")}</span>
								${frappe.utils.icon("select", "xs")}
							</button>
							<ul class="dropdown-menu dropdown-menu-right">
								<li><a class="dropdown-item ph-new-comm-sq">${__("New Commercial Proposal")}</a></li>
								${
									assignable_sqs.length
										? `<li><a class="dropdown-item ph-assign-all-comm">${__(
												"Assign All"
										  )} (${assignable_sqs.length})</a></li>`
										: ""
								}
							</ul>
						</div>
						${
							has_pending_comm
								? `<button class="btn btn-xs btn-primary ph-save-comm-btn">${__(
										"Save"
								  )}${staged_comm_count ? ` (${staged_comm_count})` : ""}</button>`
								: ""
						}
					</div>
				</div>
				<div class="ph-table-wrap">
					<table class="ph-table">
						<thead>
							<tr>
								<th class="ph-te-id-col">${__("ID")}</th>
								<th class="ph-comm-supplier-col">${__("Supplier")}</th>
								<th>${__("Net Value (Excl. VAT)")}</th>
								<th>${__("Priority")}</th>
								<th>${__("Attachments")}</th>
								<th class="ph-comm-status-col">${__("Status")}</th>
								<th class="text-right">${__("Action")}</th>
							</tr>
						</thead>
						<tbody>${
							body_html ||
							`<tr><td colspan="7" class="text-center text-muted">${__(
								"No Commercial Proposals match this filter."
							)}</td></tr>`
						}</tbody>
					</table>
				</div>
			</div>
		`);

		$container.find("[data-cfilter]").on("click", (e) => {
			this.state.commercial_filter = $(e.currentTarget).data("cfilter");
			this.render_commercial_drilldown($container, details);
		});

		$container.find(".ph-action-toggle").on("click", (e) => {
			e.preventDefault();
			e.stopPropagation();
			const $group = $(e.currentTarget).closest(".btn-group");
			const was_open = $group.hasClass("open");
			$container.find(".btn-group.open").removeClass("open");
			if (!was_open) $group.addClass("open");
		});

		$(document)
			.off("click.ph_comm_dropdown")
			.on("click.ph_comm_dropdown", (e) => {
				if (!$(e.target).closest(".ph-pr-action-wrap .btn-group").length) {
					$container.find(".btn-group.open").removeClass("open");
				}
			});

		$container.find(".ph-new-comm-sq").on("click", () => {
			frappe.new_doc("Supplier Quotation", {
				custom_purchase_request: pr_name,
				company: details.pr.company || undefined,
			});
		});

		$container.find(".ph-assign-all-comm").on("click", () => {
			this.open_simple_commercial_assign_dialog(assignable_sqs, []);
		});

		$container.find(".ph-comm-assign-row").on("click", (e) => {
			const sq_name = $(e.currentTarget).data("sq");
			const sq_row = all_rows.find((x) => x.name === sq_name);
			this.open_simple_commercial_assign_dialog(
				[sq_name],
				(sq_row && sq_row.commercial_evaluators) || []
			);
		});

		$container.find(".ph-comm-priority-input").on("input", (e) => {
			const $in = $(e.currentTarget);
			this.state.comm_priorities[$in.data("sq")] = $in.val();
		});

		$container.find(".ph-comm-decision-btn").on("click", (e) => {
			const $btn = $(e.currentTarget);
			const sq = $btn.data("sq");
			const dec = $btn.data("decision");
			this.state.comm_decisions[sq] = this.state.comm_decisions[sq] === dec ? "" : dec;
			this.render_commercial_drilldown($container, details);
		});

		$container.find(".ph-add-attach-btn").on("click", (e) => {
			const $btn = $(e.currentTarget);
			this.open_add_attachments_dialog($btn.data("doctype"), $btn.data("name"), pr_name);
		});

		$container.find(".ph-save-comm-btn").on("click", () => {
			const decisions = [];
			Object.keys(this.state.comm_decisions).forEach((sq) => {
				const dec = this.state.comm_decisions[sq];
				if (dec) {
					const sq_row = all_rows.find((x) => x.name === sq) || {};
					const prio =
						this.state.comm_priorities[sq] !== undefined
							? this.state.comm_priorities[sq]
							: sq_row.custom_supplier_priority || sq_row.auto_priority || "1";
					decisions.push({ name: sq, decision: dec, priority: prio });
				}
			});
			if (!decisions.length) {
				frappe.msgprint(
					__("Please click Approve or Reject on at least one Commercial Proposal first.")
				);
				return;
			}
			const has_approval = decisions.some((d) => d.decision === "Approved");
			if (has_approval) {
				this.open_comm_submit_popup(pr_name, decisions);
				return;
			}
			frappe.call({
				method: "jabeen.api.procurement_dashboard.submit_commercial_evaluation_batch",
				args: {
					purchase_request: pr_name,
					decisions: JSON.stringify(decisions),
				},
				freeze: true,
				callback: () => {
					frappe.show_alert({
						message: __("Commercial Proposals updated"),
						indicator: "green",
					});
					this.load_pr_details(pr_name);
				},
			});
		});

		$container.find(".ph-send-award").on("click", (e) => {
			const sq = $(e.currentTarget).data("sq");
			frappe.confirm(__("Recommend {0} for Awarding?", [sq]), () => {
				frappe.call({
					method: "jabeen.api.procurement_dashboard.send_for_awarding",
					args: { purchase_request: pr_name, recommended_sq: sq },
					freeze: true,
					callback: () => {
						frappe.show_alert({
							message: __("Recommended for Award"),
							indicator: "green",
						});
						this.state.drilldown_subtab = "awarding";
						this.load_pr_details(pr_name);
					},
				});
			});
		});
	}

	render_awarding_drilldown($container, details) {
		const esc = frappe.utils.escape_html;
		const awarding = details.awarding || {};
		const rec = awarding.recommended;
		const subs = awarding.alternatives || [];
		const pr_name = details.pr.name;
		const scope = details.role_scope || {};

		let top_html = "";
		if (rec) {
			const is_awarded = rec.workflow_state === "Awarded";
			const can_ceo_approve =
				!is_awarded &&
				(rec.workflow_state === "Recommended for Award" ||
					rec.workflow_state === "Awaiting CEO Approval") &&
				(scope.is_ceo_only || scope.is_full_access);
			const can_create_order = is_awarded && !scope.is_ceo_only;

			top_html = `
				<div class="ph-award-top-card">
					<div class="ph-award-top-header">
						<div>
							<span class="ph-badge ${is_awarded ? "ph-badge-green" : "ph-badge-blue"}">${
				is_awarded ? __("Awarded Proposal") : __("Recommended for Award")
			}</span>
							<h4 class="ph-card-title" style="margin-top: 6px;">
								${esc(rec.supplier_name || rec.supplier)} &mdash;
								<a class="ph-link" href="/desk/supplier-quotation/${encodeURIComponent(rec.name)}">${esc(
				rec.name
			)}</a>
							</h4>
						</div>
						<div class="ph-actions-cell">
							${
								can_ceo_approve
									? `<button class="btn btn-sm btn-success ph-ceo-approve-btn" data-sq="${esc(
											rec.name
									  )}">${__("Approve")}</button>`
									: ""
							}
							${
								can_create_order
									? `<button class="btn btn-sm btn-primary ph-create-po-btn" data-sq="${esc(
											rec.name
									  )}">${__("Create Purchase Order")}</button>
									   <button class="btn btn-sm btn-default ph-create-bo-btn" data-sq="${esc(rec.name)}">${__(
											"Create Blanket Order"
									  )}</button>
									   <button class="btn btn-sm btn-default ph-create-contract-btn" data-sq="${esc(rec.name)}">${__(
											"Create Contract"
									  )}</button>`
									: ""
							}
						</div>
					</div>
					<div class="ph-meta-grid">
						<div class="ph-meta-item">
							<span class="ph-meta-label">${__("Net Value (Excl. Tax)")}</span>
							<span class="ph-meta-value"><strong>${format_currency(
								rec.net_total || 0,
								rec.currency
							)}</strong></span>
						</div>
						<div class="ph-meta-item">
							<span class="ph-meta-label">${__("Total (Incl. Tax)")}</span>
							<span class="ph-meta-value">${format_currency(rec.grand_total || 0, rec.currency)}</span>
						</div>
						<div class="ph-meta-item">
							<span class="ph-meta-label">${__("Priority")}</span>
							<span class="ph-meta-value">${esc(
								String(rec.custom_supplier_priority || rec.auto_priority || "-")
							)}</span>
						</div>
						<div class="ph-meta-item">
							<span class="ph-meta-label">${__("Status")}</span>
							<span class="ph-meta-value">${this.status_badge(rec.workflow_state)}</span>
						</div>
						<div class="ph-meta-item">
							<span class="ph-meta-label">${__("Remark")}</span>
							<span class="ph-meta-value">${esc(rec.custom_commercial_remarks || "-")}</span>
						</div>
					</div>
				</div>
			`;
		} else {
			top_html = `<div class="ph-card"><div class="ph-empty-state">${__(
				"No approved proposal is pending or awarded yet."
			)}</div></div>`;
		}

		const is_awarded_top = Boolean(rec && rec.workflow_state === "Awarded");
		const can_ceo_approve_any = !is_awarded_top && (scope.is_ceo_only || scope.is_full_access);
		const sub_rows = subs
			.map(
				(s) => `
			<tr>
				<td class="ph-te-id-col"><a class="ph-link" href="/desk/supplier-quotation/${encodeURIComponent(
					s.name
				)}">${esc(s.name)}</a></td>
				<td><strong>${esc(s.supplier_name || s.supplier)}</strong></td>
				<td><strong>${format_currency(s.net_total || 0, s.currency)}</strong></td>
				<td>${format_currency(s.grand_total || 0, s.currency)}</td>
				<td>${esc(String(s.custom_supplier_priority || s.auto_priority || "-"))}</td>
				<td>${this.status_badge(s.workflow_state)}</td>
				<td class="text-right">
					${
						can_ceo_approve_any
							? `<button class="btn btn-xs btn-success ph-ceo-approve-btn" data-sq="${esc(
									s.name
							  )}">${__("Approve")}</button>`
							: `<span class="text-muted small">-</span>`
					}
				</td>
			</tr>
		`
			)
			.join("");

		$container.html(`
			${top_html}
			<div class="ph-card">
				<div class="ph-card-header">
					<h4 class="ph-card-title">${__("Alternative Proposals")} (${subs.length})</h4>
				</div>
				<div class="ph-table-wrap">
					<table class="ph-table">
						<thead>
							<tr>
								<th class="ph-te-id-col">${__("ID")}</th>
								<th>${__("Supplier")}</th>
								<th>${__("Net Value (Excl. Tax)")}</th>
								<th>${__("Total (Incl. Tax)")}</th>
								<th>${__("Priority")}</th>
								<th>${__("Status")}</th>
								<th class="text-right">${__("Action")}</th>
							</tr>
						</thead>
						<tbody>${
							sub_rows ||
							`<tr><td colspan="7" class="text-center text-muted">${__(
								"No alternative proposals"
							)}</td></tr>`
						}</tbody>
					</table>
				</div>
			</div>
		`);

		$container.find(".ph-ceo-approve-btn").on("click", (e) => {
			this.approve_awarding($(e.currentTarget).data("sq"), pr_name);
		});

		$container.find(".ph-create-po-btn").on("click", (e) => {
			frappe.model.open_mapped_doc({
				method: "erpnext.buying.doctype.supplier_quotation.supplier_quotation.make_purchase_order",
				source_name: $(e.currentTarget).data("sq"),
			});
		});

		$container.find(".ph-create-bo-btn").on("click", (e) => {
			frappe.model.open_mapped_doc({
				method: "jabeen.services.procurement_manager.make_blanket_order",
				source_name: $(e.currentTarget).data("sq"),
			});
		});

		$container.find(".ph-create-contract-btn").on("click", (e) => {
			frappe.model.open_mapped_doc({
				method: "jabeen.services.procurement_manager.make_contract_from_sq",
				source_name: $(e.currentTarget).data("sq"),
			});
		});
	}

	render_po_drilldown($container, details) {
		const esc = frappe.utils.escape_html;
		const rows = details.purchase_orders || [];

		const body_html = rows
			.map((po) => {
				const actions_html = (po.available_actions || [])
					.map((a) => {
						const cls = a.action === "Reject" ? "btn-danger" : "btn-primary";
						return `<button class="btn btn-xs ${cls} ph-po-wf-btn" data-po="${esc(
							po.name
						)}" data-action="${esc(a.action)}" data-enduser="${esc(
							po.custom_end_user || ""
						)}">${esc(a.action)}</button>`;
					})
					.join("");

				return `
				<tr>
					<td><a class="ph-link" href="/desk/purchase-order/${encodeURIComponent(po.name)}">${esc(
					po.name
				)}</a></td>
					<td>${esc(po.supplier_name || po.supplier || "-")}</td>
					<td>${esc(po.custom_po_type || "-")}</td>
					<td>${esc(po.custom_end_user || "-")}</td>
					<td>${format_currency(po.grand_total || 0, po.currency)}</td>
					<td>${this.status_badge(po.workflow_state)}</td>
					<td><div class="ph-actions-cell">${
						actions_html ||
						`<a class="btn btn-xs btn-default" href="/desk/purchase-order/${encodeURIComponent(
							po.name
						)}">${__("Open")}</a>`
					}</div></td>
				</tr>
			`;
			})
			.join("");

		$container.html(`
			<div class="ph-card">
				<div class="ph-card-header">
					<h4 class="ph-card-title">${__("Purchase Orders")} (${rows.length})</h4>
				</div>
				<div class="ph-table-wrap">
					<table class="ph-table">
						<thead>
							<tr>
								<th>${__("PO ID")}</th>
								<th>${__("Supplier")}</th>
								<th>${__("Order Type")}</th>
								<th>${__("End User")}</th>
								<th>${__("Grand Total")}</th>
								<th>${__("Workflow Status")}</th>
								<th>${__("Workflow Actions")}</th>
							</tr>
						</thead>
						<tbody>${
							body_html ||
							`<tr><td colspan="7" class="text-center text-muted">${__(
								"No Purchase Orders created yet."
							)}</td></tr>`
						}</tbody>
					</table>
				</div>
			</div>
		`);

		this.bind_po_workflow_buttons($container, true);
	}

	bind_po_workflow_buttons($container, is_drilldown) {
		$container.find(".ph-po-wf-btn").on("click", (e) => {
			const $btn = $(e.currentTarget);
			const po_name = $btn.data("po");
			const action = $btn.data("action");
			const existing_end_user = $btn.data("enduser");

			if (action === "Send for End User Confirmation" && !existing_end_user) {
				const d = new frappe.ui.Dialog({
					title: __("Select End User for {0}", [po_name]),
					fields: [
						{
							fieldname: "end_user",
							fieldtype: "Link",
							label: __("End User"),
							options: "User",
							reqd: 1,
						},
					],
					primary_action_label: __("Send for Confirmation"),
					primary_action: (values) => {
						d.hide();
						this.execute_po_workflow(po_name, action, values.end_user, is_drilldown);
					},
				});
				d.show();
				return;
			}

			frappe.confirm(__("Apply workflow action '{0}' on {1}?", [action, po_name]), () => {
				this.execute_po_workflow(po_name, action, null, is_drilldown);
			});
		});
	}

	execute_po_workflow(po_name, action, end_user, is_drilldown) {
		frappe.call({
			method: "jabeen.api.procurement_dashboard.apply_po_workflow_action",
			args: {
				purchase_order: po_name,
				action: action,
				end_user: end_user || undefined,
			},
			freeze: true,
			callback: () => {
				frappe.show_alert({
					message: __("Purchase Order {0} updated", [po_name]),
					indicator: "green",
				});
				if (is_drilldown && this.state.drilldown_pr) {
					this.load_pr_details(this.state.drilldown_pr);
				} else {
					this.load_summary();
				}
			},
		});
	}

	/* ---------------- DIALOGS & HELPERS ---------------- */

	render_assignee_avatars(assignees) {
		const esc = frappe.utils.escape_html;
		if (!assignees || !assignees.length) {
			return `+ ${__("Assign")}`;
		}
		const visible = assignees.slice(0, 3);
		const extra = assignees.length - visible.length;
		return `<span class="ph-assignees-stack">${visible
			.map((a) => {
				const label = esc(a.full_name || a.user);
				if (a.user_image) {
					return `<span class="ph-avatar-circle" title="${label}"><img src="${esc(
						a.user_image
					)}" alt="${label}" /></span>`;
				}
				const abbr = esc(frappe.get_abbr(a.full_name || a.user, 2));
				return `<span class="ph-avatar-circle" title="${label}">${abbr}</span>`;
			})
			.join("")}${
			extra > 0 ? `<span class="ph-avatar-circle ph-avatar-overflow">+${extra}</span>` : ""
		}</span>`;
	}

	open_simple_commercial_assign_dialog(sq_names, current_users) {
		const d = new frappe.ui.Dialog({
			title: __("Assign Commercial Committee ({0})", [sq_names.length]),
			fields: [
				{
					fieldname: "commercial_group",
					fieldtype: "Link",
					label: __("Commercial Committee Group (Optional)"),
					options: "User Group",
				},
				{
					fieldname: "evaluators",
					fieldtype: "MultiSelectPills",
					label: __("Commercial Evaluators (Multiple Persons)"),
					default: current_users || [],
					get_data: (txt) =>
						frappe
							.xcall(
								"jabeen.api.procurement_dashboard.get_commercial_evaluator_users",
								{
									search: txt || "",
								}
							)
							.then((res) => res || []),
				},
			],
			primary_action_label: __("Assign"),
			primary_action: (values) => {
				frappe.call({
					method: "jabeen.api.procurement_dashboard.bulk_assign_commercial_committee",
					args: {
						supplier_quotations: JSON.stringify(sq_names),
						commercial_group: values.commercial_group || undefined,
						commercial_evaluators: JSON.stringify(values.evaluators || []),
					},
					freeze: true,
					callback: () => {
						d.hide();
						frappe.show_alert({
							message: __("Commercial Committee updated"),
							indicator: "green",
						});
						this.load_pr_details(this.state.drilldown_pr);
					},
				});
			},
		});
		d.show();
	}

	open_simple_te_assign_dialog(te_names, current_users) {
		const d = new frappe.ui.Dialog({
			title: __("Assign Technical Evaluators ({0})", [te_names.length]),
			fields: [
				{
					fieldname: "evaluators",
					fieldtype: "MultiSelectPills",
					label: __("Technical Evaluators"),
					default: current_users || [],
					get_data: (txt) =>
						frappe
							.xcall(
								"jabeen.api.procurement_dashboard.get_technical_evaluator_users",
								{
									search: txt || "",
								}
							)
							.then((res) => res || []),
				},
			],
			primary_action_label: __("Assign"),
			primary_action: (values) => {
				frappe.call({
					method: "jabeen.api.procurement_dashboard.bulk_assign_technical_evaluators",
					args: {
						technical_evaluations: JSON.stringify(te_names),
						assigned_evaluators: JSON.stringify(values.evaluators || []),
					},
					freeze: true,
					callback: () => {
						d.hide();
						frappe.show_alert({
							message: __("Technical Evaluators updated"),
							indicator: "green",
						});
						this.load_pr_details(this.state.drilldown_pr);
					},
				});
			},
		});
		d.show();
	}

	open_link_sq_dialog(te_name, pr_name) {
		const d = new frappe.ui.Dialog({
			title: __("Link Existing Commercial Proposal — {0}", [te_name]),
			fields: [
				{
					fieldname: "supplier_quotation",
					fieldtype: "Link",
					label: __("Supplier Quotation"),
					options: "Supplier Quotation",
					reqd: 1,
					get_query: () => ({
						filters: {
							custom_purchase_request: pr_name,
							docstatus: ["<", 2],
						},
					}),
				},
			],
			primary_action_label: __("Link"),
			primary_action: (values) => {
				frappe.call({
					method: "jabeen.api.procurement_dashboard.link_existing_commercial_proposal",
					args: {
						technical_evaluation: te_name,
						supplier_quotation: values.supplier_quotation,
					},
					freeze: true,
					callback: () => {
						d.hide();
						frappe.show_alert({
							message: __("Commercial Proposal linked"),
							indicator: "green",
						});
						this.load_pr_details(pr_name);
					},
				});
			},
		});
		d.show();
	}

	open_comm_submit_popup(pr_name, decisions) {
		const d = new frappe.ui.Dialog({
			title: __("Commercial Committee Approval ({0})", [decisions.length]),
			fields: [
				{
					fieldname: "approval_doc",
					fieldtype: "Attach",
					label: __("Commercial Committee Approval Document"),
					reqd: 1,
				},
			],
			primary_action_label: __("Submit"),
			primary_action: (values) => {
				frappe.call({
					method: "jabeen.api.procurement_dashboard.submit_commercial_evaluation_batch",
					args: {
						purchase_request: pr_name,
						decisions: JSON.stringify(decisions),
						approval_doc: values.approval_doc,
					},
					freeze: true,
					callback: () => {
						d.hide();
						frappe.show_alert({
							message: __("Commercial Proposals updated"),
							indicator: "green",
						});
						this.load_pr_details(pr_name);
					},
				});
			},
		});
		d.show();
	}

	open_add_attachments_dialog(doctype, docname, pr_name) {
		new frappe.ui.FileUploader({
			doctype,
			docname,
			folder: "Home/Attachments",
			allow_multiple: true,
			on_success: () => {
				frappe.show_alert({
					message: __("Attachment added to {0}", [docname]),
					indicator: "green",
				});
				this.load_pr_details(pr_name);
			},
		});
	}

	open_te_submit_popup(pr_name, decisions) {
		const d = new frappe.ui.Dialog({
			title: __("Save Technical Evaluation ({0})", [decisions.length]),
			fields: [
				{
					fieldname: "working_sheet",
					fieldtype: "Attach",
					label: __("Working Sheet (Attached to all evaluated proposals)"),
					reqd: 1,
				},
			],
			primary_action_label: __("Submit"),
			primary_action: (values) => {
				frappe.call({
					method: "jabeen.api.procurement_dashboard.submit_technical_evaluation_batch",
					args: {
						purchase_request: pr_name,
						decisions: JSON.stringify(decisions),
						working_sheet: values.working_sheet,
					},
					freeze: true,
					callback: () => {
						d.hide();
						frappe.show_alert({
							message: __("Technical Evaluation submitted"),
							indicator: "green",
						});
						this.load_pr_details(pr_name);
					},
				});
			},
		});
		d.show();
	}

	open_simple_buyer_assign_dialog(pr_name, assignees) {
		const current_users = (assignees || []).map((a) => a.user);
		const d = new frappe.ui.Dialog({
			title: __("Assign Buyers — {0}", [pr_name]),
			fields: [
				{
					fieldname: "buyers",
					fieldtype: "MultiSelectPills",
					label: __("Buyers"),
					default: current_users,
					get_data: (txt) =>
						frappe
							.xcall("jabeen.api.procurement_dashboard.get_buyer_users", {
								search: txt || "",
							})
							.then((res) => res || []),
				},
			],
			primary_action_label: __("Assign"),
			primary_action: (values) => {
				frappe.call({
					method: "jabeen.api.procurement_dashboard.reassign_pr_buyer",
					args: {
						purchase_request: pr_name,
						buyers: JSON.stringify(values.buyers || []),
					},
					freeze: true,
					callback: () => {
						d.hide();
						frappe.show_alert({ message: __("Buyers updated"), indicator: "green" });
						this.refresh();
					},
				});
			},
		});
		d.show();
	}

	open_reassign_buyer_dialog(pr_name) {
		const d = new frappe.ui.Dialog({
			title: __("Reassign Buyer for {0}", [pr_name]),
			fields: [
				{
					fieldname: "buyer",
					fieldtype: "Link",
					label: __("New Buyer (leave blank to unassign)"),
					options: "User",
				},
			],
			primary_action_label: __("Update Buyer"),
			primary_action: (values) => {
				frappe.call({
					method: "jabeen.api.procurement_dashboard.reassign_pr_buyer",
					args: { purchase_request: pr_name, buyer: values.buyer || "" },
					freeze: true,
					callback: () => {
						d.hide();
						frappe.show_alert({ message: __("Buyer updated"), indicator: "green" });
						this.load_pr_details(pr_name);
					},
				});
			},
		});
		d.show();
	}

	open_standalone_te_dialog(pr_name, rfqs) {
		const rfq_options = [""].concat(rfqs.map((r) => r.name));
		const uploaded_files = [];
		const d = new frappe.ui.Dialog({
			title: __("New Technical Proposal"),
			fields: [
				{
					fieldname: "supplier",
					fieldtype: "Link",
					label: __("Supplier"),
					options: "Supplier",
					reqd: 1,
				},
				{
					fieldname: "request_for_quotation",
					fieldtype: "Select",
					label: __("Request for Quotation"),
					options: rfq_options.join("\n"),
				},
				{
					fieldname: "multi_tp_html",
					fieldtype: "HTML",
					options: `
						<div style="margin-bottom:8px;">
							<label class="control-label">${__("Technical Proposal Attachments (Multiple)")}</label>
							<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:4px;">
								<button type="button" class="btn btn-xs btn-default ph-add-tp-file">+ ${__("Attach File")}</button>
								<span class="ph-tp-file-list small text-muted">${__("No files attached")}</span>
							</div>
						</div>`,
				},
				{
					fieldname: "technical_notes",
					fieldtype: "Small Text",
					label: __("Technical Notes"),
				},
			],
			primary_action_label: __("Create"),
			primary_action: (values) => {
				frappe.call({
					method: "jabeen.api.procurement_dashboard.create_standalone_technical_proposal",
					args: {
						purchase_request: pr_name,
						supplier: values.supplier,
						request_for_quotation: values.request_for_quotation,
						technical_proposals: JSON.stringify(uploaded_files),
						technical_notes: values.technical_notes,
					},
					freeze: true,
					callback: () => {
						d.hide();
						this.load_pr_details(pr_name);
					},
				});
			},
		});
		d.show();
		d.$wrapper.find(".ph-add-tp-file").on("click", () => {
			new frappe.ui.FileUploader({
				doctype: "Material Request",
				docname: pr_name,
				on_success: (file_doc) => {
					if (file_doc && file_doc.file_url) {
						uploaded_files.push(file_doc.file_url);
						d.$wrapper
							.find(".ph-tp-file-list")
							.text(`${uploaded_files.length} ${__("file(s) attached")}`);
					}
				},
			});
		});
	}

	open_assign_te_dialog(te_names) {
		const d = new frappe.ui.Dialog({
			title: __("Assign Technical Evaluator ({0})", [te_names.length]),
			fields: [
				{
					fieldname: "evaluator_group",
					fieldtype: "Link",
					label: __("Evaluator Group"),
					options: "User Group",
				},
				{
					fieldname: "assigned_evaluators",
					fieldtype: "Small Text",
					label: __("Assigned Evaluators (User IDs, comma-separated)"),
				},
			],
			primary_action_label: __("Assign"),
			primary_action: (values) => {
				frappe.call({
					method: "jabeen.api.procurement_dashboard.bulk_assign_technical_evaluators",
					args: {
						technical_evaluations: JSON.stringify(te_names),
						evaluator_group: values.evaluator_group,
						assigned_evaluators: values.assigned_evaluators,
					},
					freeze: true,
					callback: () => {
						d.hide();
						this.load_pr_details(this.state.drilldown_pr);
					},
				});
			},
		});
		d.show();
	}

	open_assign_commercial_dialog(sq_names) {
		const d = new frappe.ui.Dialog({
			title: __("Assign Commercial Committee ({0})", [sq_names.length]),
			fields: [
				{
					fieldname: "commercial_group",
					fieldtype: "Link",
					label: __("Commercial Committee Group"),
					options: "User Group",
				},
				{
					fieldname: "commercial_evaluators",
					fieldtype: "Small Text",
					label: __("Commercial Evaluators (User IDs, comma-separated)"),
				},
			],
			primary_action_label: __("Assign"),
			primary_action: (values) => {
				frappe.call({
					method: "jabeen.api.procurement_dashboard.bulk_assign_commercial_committee",
					args: {
						supplier_quotations: JSON.stringify(sq_names),
						commercial_group: values.commercial_group,
						commercial_evaluators: values.commercial_evaluators,
					},
					freeze: true,
					callback: () => {
						d.hide();
						this.load_pr_details(this.state.drilldown_pr);
					},
				});
			},
		});
		d.show();
	}

	approve_awarding(sq_name, pr_name) {
		frappe.confirm(__("Approve awarded proposal {0}?", [sq_name]), () => {
			frappe.call({
				method: "jabeen.api.procurement_dashboard.approve_awarded_proposal",
				args: { supplier_quotation: sq_name },
				freeze: true,
				callback: () => {
					frappe.show_alert({
						message: __("Proposal {0} Approved", [sq_name]),
						indicator: "green",
					});
					if (pr_name) {
						this.load_pr_details(pr_name);
					} else {
						this.load_summary();
					}
				},
			});
		});
	}

	status_badge(status) {
		const s = status || "Pending";
		const lower = s.toLowerCase();
		let cls = "ph-badge-gray";
		if (
			lower.includes("approved") ||
			lower.includes("awarded") ||
			lower.includes("completed")
		) {
			cls = "ph-badge-green";
		} else if (
			lower.includes("reject") ||
			lower.includes("cancel") ||
			lower.includes("expired")
		) {
			cls = "ph-badge-red";
		} else if (lower.includes("po issued")) {
			cls = "ph-badge-teal";
		} else if (
			lower.includes("awaiting ceo") ||
			lower === "new" ||
			lower.includes("rfq") ||
			lower.includes("open")
		) {
			cls = "ph-badge-blue";
		} else if (lower.includes("awaiting commercial") || lower.includes("commercial")) {
			cls = "ph-badge-purple";
		} else if (
			lower.includes("awaiting") ||
			lower.includes("pending") ||
			lower.includes("recommended") ||
			lower.includes("partial")
		) {
			cls = "ph-badge-orange";
		} else if (lower.includes("technical")) {
			cls = "ph-badge-purple";
		}
		return `<span class="ph-badge ${cls}">${frappe.utils.escape_html(s)}</span>`;
	}
}
