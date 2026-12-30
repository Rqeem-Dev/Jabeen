frappe.ready(() => {
	const root = document.getElementById("supplier-portal-app");
	if (!root) return;

	const state = {
		data: null,
		activeTab: "rfqs",
		autoOpened: false,
		search: "",
		statusFilter: "",
		page: 1,
		pageSize: 10,
	};

	const ICONS = {
		shield: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>',
		rfq: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M16 13H8"/><path d="M16 17H8"/><path d="M10 9H8"/></svg>',
		proposal:
			'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><rect width="20" height="14" x="2" y="7" rx="2"/><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/></svg>',
		order: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><path d="m7.5 4.27 9 5.15"/><path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/></svg>',
		invoice:
			'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><rect width="20" height="14" x="2" y="5" rx="2"/><line x1="2" x2="22" y1="10" y2="10"/></svg>',
		refresh:
			'<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/></svg>',
		arrow: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 17 17 7"/><path d="M7 7h10v10"/></svg>',
	};

	const ONBOARDING_STEPS = [
		{ step: 1, title: __("Company & Tax"), desc: __("VAT No, CR No & Website") },
		{
			step: 2,
			title: __("National Address"),
			desc: __("ZATCA Street, Building, District, City, Country & Postal Code"),
		},
		{ step: 3, title: __("Bank Account"), desc: __("Bank Name, Account Number & IBAN") },
		{
			step: 4,
			title: __("Documents"),
			desc: __("Upload required company & compliance documents"),
		},
	];

	function loadPortal() {
		frappe.call({
			method: "jabeen.api.supplier_portal.get_supplier_portal_data",
			callback(r) {
				if (r.exc || !r.message) {
					root.innerHTML = `<div class="sp-panel">${__(
						"Unable to load Supplier Portal."
					)}</div>`;
					return;
				}
				state.data = r.message;
				const enabled = state.data.enabled_sections || {};
				const tabMap = [
					["rfqs", "Request for Quotation"],
					["proposals", "Supplier Quotation"],
					["orders", "Purchase Order"],
					["invoices", "Purchase Invoice"],
				];
				const firstEnabled = tabMap.find(([, dt]) => Boolean(enabled[dt]));
				if (
					firstEnabled &&
					!tabMap.some(([k, dt]) => k === state.activeTab && enabled[dt])
				) {
					state.activeTab = firstEnabled[0];
				}
				try {
					render();
				} catch (err) {
					console.error("Supplier Portal render error:", err);
					root.innerHTML = `<div class="sp-panel">${__(
						"Unable to render Supplier Portal. Check browser console."
					)}</div>`;
				}
			},
			error(err) {
				console.error("Supplier Portal load error:", err);
				root.innerHTML = `<div class="sp-panel">${__(
					"Unable to load Supplier Portal. Please refresh or contact Procurement."
				)} <button class="sp-btn" style="margin-left:8px;" onclick="location.reload()">${__(
					"Retry"
				)}</button></div>`;
			},
		});
	}

	function statusBadge(status) {
		const s = (status || "Draft").toLowerCase();
		let cls = "sp-badge-gray";
		if (
			s.includes("approved") ||
			s.includes("completed") ||
			s.includes("paid") ||
			s === "active"
		)
			cls = "sp-badge-green";
		else if (
			s.includes("awaiting") ||
			s.includes("pending") ||
			s.includes("progress") ||
			s.includes("hold")
		)
			cls = "sp-badge-amber";
		else if (
			s.includes("reject") ||
			s.includes("cancel") ||
			s.includes("overdue") ||
			s === "disabled"
		)
			cls = "sp-badge-red";
		else if (s.includes("open") || s.includes("submitted")) cls = "sp-badge-blue";
		return `<span class="sp-badge ${cls}">${frappe.utils.escape_html(
			status || "Draft"
		)}</span>`;
	}

	function makePortalAttachControl(parent, label, initialUrl = "", isRequired = false) {
		let fileUrl = initialUrl || "";
		const required = isRequired || (label || "").endsWith(" *");
		const cleanLabel = (label || "").replace(/ \*$/, "");
		const starHtml = required ? '<span style="color:#dc2626;font-weight:700;"> *</span>' : "";
		const wrap = document.createElement("div");
		wrap.className = "frappe-control";
		wrap.innerHTML = `
			<div class="form-group">
				<label class="control-label">${frappe.utils.escape_html(cleanLabel)}${starHtml}</label>
				<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:4px;">
					<input type="file" style="display:none;" class="sp-attach-input">
					<button type="button" class="sp-btn sp-attach-btn">${__("Attach")}</button>
					<span class="sp-attach-status" style="font-size:12px;color:#4b5563;"></span>
				</div>
			</div>
		`;
		parent.appendChild(wrap);

		const fileInput = wrap.querySelector(".sp-attach-input");
		const attachBtn = wrap.querySelector(".sp-attach-btn");
		const statusEl = wrap.querySelector(".sp-attach-status");

		const renderStatus = () => {
			if (!fileUrl) {
				statusEl.innerHTML = "";
				attachBtn.textContent = __("Attach");
				return;
			}
			const fname = fileUrl.split("/").pop() || __("Attached");
			attachBtn.textContent = __("Change");
			statusEl.innerHTML = `
				<a href="${frappe.utils.escape_html(
					fileUrl
				)}" target="_blank" rel="noopener">${frappe.utils.escape_html(fname)}</a>
				<button type="button" class="sp-btn sp-attach-clear" style="padding:2px 6px;font-size:11px;margin-left:4px;">✕</button>
			`;
			statusEl.querySelector(".sp-attach-clear").onclick = () => {
				fileUrl = "";
				fileInput.value = "";
				renderStatus();
			};
		};
		renderStatus();

		attachBtn.onclick = () => fileInput.click();
		fileInput.onchange = async () => {
			const file = fileInput.files && fileInput.files[0];
			if (!file) return;
			attachBtn.disabled = true;
			attachBtn.textContent = __("Uploading...");
			try {
				const fd = new FormData();
				fd.append("file", file);
				const resp = await fetch(
					"/api/method/jabeen.api.supplier_portal.upload_portal_file",
					{
						method: "POST",
						headers: { "X-Frappe-CSRF-Token": frappe.csrf_token },
						body: fd,
					}
				);
				const data = await resp.json();
				if (!resp.ok || data.exc || !data.message?.file_url) {
					throw new Error(data._server_messages || __("Upload failed"));
				}
				fileUrl = data.message.file_url;
				renderStatus();
			} catch (err) {
				frappe.show_alert({
					message: __("Could not upload file. Please try again."),
					indicator: "red",
				});
				renderStatus();
			} finally {
				attachBtn.disabled = false;
			}
		};

		return { get_value: () => fileUrl };
	}

	function getStepStates(checklist, templateSteps) {
		const allowed =
			Array.isArray(templateSteps) && templateSteps.length ? templateSteps : [1, 2, 3, 4];
		const activeDefs = ONBOARDING_STEPS.filter((s) => allowed.includes(s.step));
		const stepMap = {};
		activeDefs.forEach((s) => {
			const items = (checklist || []).filter((c) => c.step === s.step);
			const done = items.length > 0 && items.every((c) => c.done);
			stepMap[s.step] = { ...s, done };
		});
		const firstIncomplete = activeDefs.find((s) => !stepMap[s.step].done);
		const currentStep = firstIncomplete
			? firstIncomplete.step
			: activeDefs[activeDefs.length - 1]?.step || 1;
		return activeDefs.map((s) => ({
			...stepMap[s.step],
			isCurrent: !stepMap[s.step].done && s.step === currentStep,
		}));
	}

	function mountNavbarRefresh() {
		if (document.getElementById("sp-refresh-btn")) return;
		const navTarget =
			document.querySelector(".navbar .navbar-nav .logged-in") ||
			document.querySelector(
				".navbar .navbar-collapse .navbar-nav:last-child li:last-child"
			);
		const navList =
			navTarget?.parentElement ||
			document.querySelector(".navbar .navbar-collapse .navbar-nav:last-child") ||
			document.querySelector(".navbar .navbar-nav");
		if (!navList) return;

		const li = document.createElement("li");
		li.className = "nav-item sp-nav-refresh";
		li.innerHTML = `<button type="button" class="sp-btn" id="sp-refresh-btn" title="${__(
			"Refresh"
		)}">${ICONS.refresh} ${__("Refresh")}</button>`;
		if (navTarget) {
			navList.insertBefore(li, navTarget);
		} else {
			navList.appendChild(li);
		}
		li.querySelector("#sp-refresh-btn").onclick = loadPortal;
	}

	function render() {
		const d = state.data;
		const sup = d.supplier || {};
		const onb = d.onboarding || {};
		const counts = d.counts || {};
		const summary = d.summary || {};
		const enabled = d.enabled_sections || {};
		const showRfqs = Boolean(enabled["Request for Quotation"]);
		const showProposals = Boolean(enabled["Supplier Quotation"]);
		const showOrders = Boolean(enabled["Purchase Order"]);
		const showInvoices = Boolean(enabled["Purchase Invoice"]);
		const steps = getStepStates(onb.checklist, onb.template_steps);
		const nextStep = steps.find((s) => s.isCurrent)?.step || steps[0]?.step || 1;

		mountNavbarRefresh();

		root.innerHTML = `
			<div class="sp-layout">
				<div class="sp-side-stack">
					<div class="sp-side-card">
						<h3 class="sp-section-title">${__("Quick Access")}</h3>
						<div class="sp-quick-list">
							<div class="sp-quick-item" id="sp-side-onboard" title="${__("Step-by-step Supplier Onboarding")}">
								<div class="sp-card-head">
									<div class="sp-icon sp-icon-emerald">${ICONS.shield}</div>
									<div>
										<p class="sp-card-title">${__("Onboarding")}</p>
										<div class="sp-card-sub">${onb.completed_steps || 0}/${onb.total_steps || 0} ${__(
			"completed"
		)}</div>
									</div>
								</div>
								${ICONS.arrow}
							</div>
							${
								showRfqs
									? `
							<div class="sp-quick-item" data-switch-tab="rfqs">
								<div class="sp-card-head">
									<div class="sp-icon sp-icon-blue">${ICONS.rfq}</div>
									<div>
										<p class="sp-card-title">${__("Open RFQs")}</p>
										<div class="sp-card-sub">${counts.open_rfqs || 0} ${__("invited")}</div>
									</div>
								</div>
								${ICONS.arrow}
							</div>`
									: ""
							}
							${
								showProposals
									? `
							<div class="sp-quick-item" data-switch-tab="proposals">
								<div class="sp-card-head">
									<div class="sp-icon sp-icon-violet">${ICONS.proposal}</div>
									<div>
										<p class="sp-card-title">${__("Proposals")}</p>
										<div class="sp-card-sub">${counts.commercial_proposals || 0} ${__("submitted")}</div>
									</div>
								</div>
								${ICONS.arrow}
							</div>`
									: ""
							}
							${
								showOrders
									? `
							<div class="sp-quick-item" data-switch-tab="orders">
								<div class="sp-card-head">
									<div class="sp-icon sp-icon-amber">${ICONS.order}</div>
									<div>
										<p class="sp-card-title">${__("Purchase Orders")}</p>
										<div class="sp-card-sub">${counts.purchase_orders || 0} ${__("orders")}</div>
									</div>
								</div>
								${ICONS.arrow}
							</div>`
									: ""
							}
							${
								showInvoices
									? `
							<div class="sp-quick-item" data-switch-tab="invoices">
								<div class="sp-card-head">
									<div class="sp-icon sp-icon-rose">${ICONS.invoice}</div>
									<div>
										<p class="sp-card-title">${__("Purchase Invoices")}</p>
										<div class="sp-card-sub">${counts.purchase_invoices || 0} ${__("invoices")}</div>
									</div>
								</div>
								${ICONS.arrow}
							</div>`
									: ""
							}
						</div>
					</div>

					<div class="sp-side-card">
						<h3 class="sp-section-title">${__("Onboarding Steps")}</h3>
						<div class="sp-step-list">
							${steps
								.map(
									(s, idx) => `
								<div class="sp-step-row ${
									s.done ? "is-done" : s.isCurrent ? "is-current" : ""
								}" data-onboard-step="${s.step}" title="${frappe.utils.escape_html(
										s.desc
									)}">
									<div>
										<div style="font-size:12.5px;font-weight:600;">${idx + 1}. ${frappe.utils.escape_html(
										s.title
									)}</div>
										<div class="sp-card-sub">${frappe.utils.escape_html(s.desc)}</div>
									</div>
									${
										s.done
											? statusBadge(__("Done"))
											: s.isCurrent
											? statusBadge(__("Next"))
											: statusBadge(__("Pending"))
									}
								</div>`
								)
								.join("")}
						</div>
					</div>
				</div>

				<div class="sp-main-col">
					${
						(onb.percentage || 0) < 100
							? `
					<div class="sp-alert-banner">
						<span><strong>${__("Action Required")}:</strong> ${__(
									"Please complete onboarding and upload required documents for Procurement review."
							  )}</span>
						<button class="sp-btn sp-btn-primary" id="sp-banner-onboard">${__("Complete Onboarding")}</button>
					</div>`
							: onb.status === "Awaiting Confirmation"
							? `
					<div class="sp-alert-banner">
						<span><strong>${__("Awaiting Confirmation")}:</strong> ${__(
									"Your onboarding documents have been submitted and are awaiting Procurement verification."
							  )}</span>
					</div>`
							: ""
					}
					<div class="sp-hero">
						<div>
							<h2 class="sp-hero-title">${__("Hey, {0}", [
								frappe.utils.escape_html(sup.supplier_name || sup.name),
							])}</h2>
							<div class="sp-hero-sub">
								<span>${frappe.utils.escape_html(sup.name)}</span>
								<span title="${__("Supplier Status")}">${statusBadge(
			sup.supplier_status === "Disabled"
				? onb.status === "Awaiting Confirmation" || onb.status === "Rejected"
					? onb.status
					: "Awaiting Onboarding"
				: sup.supplier_status || "Active"
		)}</span>
								${sup.tax_id ? `<span>${__("VAT No")}: ${frappe.utils.escape_html(sup.tax_id)}</span>` : ""}
								${sup.cr_no ? `<span>${__("CR No")}: ${frappe.utils.escape_html(sup.cr_no)}</span>` : ""}
							</div>
						</div>
					</div>

					<div class="sp-kpis">
						<div class="sp-kpi">
							<div class="sp-kpi-label">${__("Open RFQs")}</div>
							<div class="sp-kpi-val">${counts.open_rfqs || 0}</div>
						</div>
						<div class="sp-kpi">
							<div class="sp-kpi-label">${__("Pending Proposals")}</div>
							<div class="sp-kpi-val">${summary.pending_proposals || 0}</div>
						</div>
						<div class="sp-kpi">
							<div class="sp-kpi-label">${__("Purchase Orders Value")}</div>
							<div class="sp-kpi-val">${frappe.utils.escape_html(summary.currency || "SAR")} ${flt(
			summary.total_po_amount
		).toFixed(0)}</div>
						</div>
						<div class="sp-kpi">
							<div class="sp-kpi-label">${__("Outstanding Invoices")}</div>
							<div class="sp-kpi-val">${frappe.utils.escape_html(summary.currency || "SAR")} ${flt(
			summary.total_outstanding
		).toFixed(0)}</div>
						</div>
					</div>

					<div class="sp-panel">
						<div class="sp-tabs">
							${
								showRfqs
									? `<button class="sp-tab ${
											state.activeTab === "rfqs" ? "active" : ""
									  }" data-tab="rfqs">${__("Open RFQs")} (${
											counts.open_rfqs || 0
									  })</button>`
									: ""
							}
							${
								showProposals
									? `<button class="sp-tab ${
											state.activeTab === "proposals" ? "active" : ""
									  }" data-tab="proposals">${__("Proposals")} (${
											counts.commercial_proposals || 0
									  })</button>`
									: ""
							}
							${
								showOrders
									? `<button class="sp-tab ${
											state.activeTab === "orders" ? "active" : ""
									  }" data-tab="orders">${__("Purchase Orders")} (${
											counts.purchase_orders || 0
									  })</button>`
									: ""
							}
							${
								showInvoices
									? `<button class="sp-tab ${
											state.activeTab === "invoices" ? "active" : ""
									  }" data-tab="invoices">${__("Purchase Invoices")} (${
											counts.purchase_invoices || 0
									  })</button>`
									: ""
							}
						</div>
						<div id="sp-tab-content">${renderTabContent()}</div>
					</div>
				</div>
			</div>
		`;

		root.querySelector("#sp-side-onboard").onclick = () => openOnboardingModal(nextStep);
		const bannerBtn = root.querySelector("#sp-banner-onboard");
		if (bannerBtn) bannerBtn.onclick = () => openOnboardingModal(nextStep);

		root.querySelectorAll("[data-onboard-step]").forEach((el) => {
			el.onclick = () => openOnboardingModal(Number(el.dataset.onboardStep || 1));
		});

		root.querySelectorAll("[data-tab], [data-switch-tab]").forEach((btn) => {
			btn.onclick = () => {
				state.activeTab = btn.dataset.tab || btn.dataset.switchTab;
				state.search = "";
				state.statusFilter = "";
				state.page = 1;
				try {
					render();
				} catch (err) {
					console.error("Supplier Portal render error:", err);
					root.innerHTML = `<div class="sp-panel">${__(
						"Unable to render Supplier Portal. Check browser console."
					)}</div>`;
				}
			};
		});

		bindTabActions();
	}

	function refreshTabContent(preserveSearchFocus = false) {
		const tabBody = root.querySelector("#sp-tab-content");
		if (!tabBody) return;
		tabBody.innerHTML = renderTabContent();
		bindTabActions();
		if (preserveSearchFocus) {
			const inp = root.querySelector("#sp-filter-search");
			if (inp) {
				inp.focus();
				const len = inp.value.length;
				inp.setSelectionRange(len, len);
			}
		}
	}

	function bindTabActions() {
		const searchInp = root.querySelector("#sp-filter-search");
		if (searchInp) {
			searchInp.oninput = (e) => {
				state.search = e.target.value || "";
				state.page = 1;
				refreshTabContent(true);
			};
		}
		const statusSel = root.querySelector("#sp-filter-status");
		if (statusSel) {
			statusSel.onchange = (e) => {
				state.statusFilter = e.target.value || "";
				state.page = 1;
				refreshTabContent();
			};
		}
		const clearBtn = root.querySelector("#sp-filter-clear");
		if (clearBtn) {
			clearBtn.onclick = () => {
				state.search = "";
				state.statusFilter = "";
				state.page = 1;
				refreshTabContent();
			};
		}
		const pageSizeSel = root.querySelector("#sp-page-size");
		if (pageSizeSel) {
			pageSizeSel.onchange = (e) => {
				state.pageSize = Number(e.target.value || 10);
				state.page = 1;
				refreshTabContent();
			};
		}
		const prevBtn = root.querySelector("#sp-page-prev");
		if (prevBtn) {
			prevBtn.onclick = () => {
				if (state.page > 1) {
					state.page -= 1;
					refreshTabContent();
				}
			};
		}
		const nextBtn = root.querySelector("#sp-page-next");
		if (nextBtn) {
			nextBtn.onclick = () => {
				state.page += 1;
				refreshTabContent();
			};
		}

		root.querySelectorAll("[data-respond-rfq]").forEach((btn) => {
			btn.onclick = () => openRfqModal(btn.dataset.respondRfq);
		});
		root.querySelectorAll("[data-view-proposal]").forEach((btn) => {
			btn.onclick = () => openProposalDetailModal(btn.dataset.viewProposal);
		});
		root.querySelectorAll("[data-view-order]").forEach((btn) => {
			btn.onclick = () => openOrderDetailModal(btn.dataset.viewOrder);
		});
		root.querySelectorAll("[data-create-po-invoice]").forEach((btn) => {
			btn.onclick = () => openCreatePoInvoiceModal(btn.dataset.createPoInvoice);
		});
		root.querySelectorAll("[data-edit-po-invoice]").forEach((btn) => {
			btn.onclick = () => openCreatePoInvoiceModal(null, btn.dataset.editPoInvoice);
		});
	}

	function renderTabContent() {
		const d = state.data;
		const tabConfigs = {
			rfqs: {
				rows: d.open_rfqs || [],
				emptyMsg: __("No open RFQs at the moment."),
				getStatus: (r) => (r.is_expired ? "Expired" : r.proposal_state || "Open"),
				getSearchText: (r) =>
					`${r.name} ${r.company || ""} ${r.commercial_proposal || ""}`,
				headers: `<tr><th>${__("RFQ")}</th><th>${__("Company")}</th><th>${__(
					"Date"
				)}</th><th>${__("Valid Till")}</th><th>${__(
					"Proposal Status"
				)}</th><th></th></tr>`,
				renderRow: (r) => `
					<tr>
						<td><strong>${frappe.utils.escape_html(r.name)}</strong></td>
						<td>${frappe.utils.escape_html(r.company || "")}</td>
						<td>${frappe.utils.escape_html(r.transaction_date || "")}</td>
						<td>${frappe.utils.escape_html(r.custom_valid_till || "-")}</td>
						<td>${
							r.commercial_proposal
								? `${frappe.utils.escape_html(
										r.commercial_proposal
								  )} ${statusBadge(r.proposal_state)}`
								: statusBadge(r.is_expired ? "Expired" : "Open")
						}</td>
						<td style="text-align:right;">
							${
								r.commercial_proposal
									? `<button class="sp-btn" data-view-proposal="${frappe.utils.escape_html(
											r.commercial_proposal
									  )}">${__("View Proposal")}</button>`
									: r.is_expired
									? `<span class="sp-muted">${__("Expired")}</span>`
									: `<button class="sp-btn sp-btn-primary" data-respond-rfq="${frappe.utils.escape_html(
											r.name
									  )}">${__("Submit Proposal")}</button>`
							}
						</td>
					</tr>`,
			},
			proposals: {
				rows: d.commercial_proposals || [],
				emptyMsg: __("No Proposals submitted yet."),
				getStatus: (p) => p.workflow_state || p.status || "Draft",
				getSearchText: (p) => `${p.name} ${p.workflow_state || ""} ${p.status || ""}`,
				headers: `<tr><th>${__("Proposal")}</th><th>${__("Date")}</th><th>${__(
					"Valid Till"
				)}</th><th>${__("Total")}</th><th>${__("Stage")}</th><th></th></tr>`,
				renderRow: (p) => `
					<tr>
						<td><strong>${frappe.utils.escape_html(p.name)}</strong></td>
						<td>${frappe.utils.escape_html(p.transaction_date || "")}</td>
						<td>${frappe.utils.escape_html(p.valid_till || "-")}</td>
						<td>${frappe.utils.escape_html(p.currency || "")} ${flt(p.grand_total).toFixed(2)}</td>
						<td>${statusBadge(p.workflow_state || p.status)}</td>
						<td style="text-align:right;">
							<button class="sp-btn" data-view-proposal="${frappe.utils.escape_html(p.name)}">${__(
					"View"
				)}</button>
						</td>
					</tr>`,
			},
			orders: {
				rows: d.purchase_orders || [],
				emptyMsg: __("No Purchase Orders yet."),
				getStatus: (o) => o.status || "Draft",
				getSearchText: (o) => `${o.name} ${o.status || ""}`,
				headers: `<tr><th>${__("Purchase Order")}</th><th>${__("Date")}</th><th>${__(
					"Required By"
				)}</th><th>${__("Total")}</th><th>${__("Status")}</th><th></th></tr>`,
				renderRow: (o) => {
					const canInvoice =
						flt(o.per_billed) < 100 &&
						!["Closed", "Cancelled", "Completed"].includes(o.status);
					return `
					<tr>
						<td><strong>${frappe.utils.escape_html(o.name)}</strong></td>
						<td>${frappe.utils.escape_html(o.transaction_date || "")}</td>
						<td>${frappe.utils.escape_html(o.schedule_date || "-")}</td>
						<td>${frappe.utils.escape_html(o.currency || "")} ${flt(o.grand_total).toFixed(2)}</td>
						<td>${statusBadge(o.status)}</td>
						<td style="text-align:right;white-space:nowrap;">
							${
								canInvoice
									? `<button class="sp-btn sp-btn-primary" data-create-po-invoice="${frappe.utils.escape_html(
											o.name
									  )}" style="margin-right:6px;">${__(
											"Create Invoice"
									  )}</button>`
									: ""
							}
							<button class="sp-btn" data-view-order="${frappe.utils.escape_html(o.name)}">${__("View")}</button>
						</td>
					</tr>`;
				},
			},
			invoices: {
				rows: d.purchase_invoices || [],
				emptyMsg: __("No Purchase Invoices yet."),
				getStatus: (inv) => inv.workflow_state || inv.status || "Draft",
				getSearchText: (inv) =>
					`${inv.name} ${inv.workflow_state || ""} ${inv.status || ""}`,
				headers: `<tr><th>${__("Invoice")}</th><th>${__("Date")}</th><th>${__(
					"Due Date"
				)}</th><th>${__("Total")}</th><th>${__("Status")}</th><th></th></tr>`,
				renderRow: (inv) => {
					const wf = inv.workflow_state || (inv.docstatus === 1 ? "Submitted" : "Draft");
					const canEdit = inv.docstatus === 0 && wf === "Draft";
					return `
					<tr>
						<td><strong>${frappe.utils.escape_html(inv.name)}</strong></td>
						<td>${frappe.utils.escape_html(inv.posting_date || "")}</td>
						<td>${frappe.utils.escape_html(inv.due_date || "-")}</td>
						<td>${frappe.utils.escape_html(inv.currency || "")} ${flt(inv.grand_total).toFixed(2)}</td>
						<td>${statusBadge(wf)}</td>
						<td class="text-right">
							${
								canEdit
									? `<button class="sp-btn" data-edit-po-invoice="${frappe.utils.escape_html(
											inv.name
									  )}">${__("Edit")}</button>`
									: ""
							}
						</td>
					</tr>`;
				},
			},
		};

		const cfg = tabConfigs[state.activeTab] || tabConfigs.invoices;
		if (!cfg.rows.length) {
			return `<div class="text-muted">${cfg.emptyMsg}</div>`;
		}

		const statusOptions = Array.from(new Set(cfg.rows.map(cfg.getStatus).filter(Boolean)));
		const q = state.search.trim().toLowerCase();
		const filtered = cfg.rows.filter((row) => {
			if (state.statusFilter && cfg.getStatus(row) !== state.statusFilter) return false;
			if (q && !cfg.getSearchText(row).toLowerCase().includes(q)) return false;
			return true;
		});

		const total = filtered.length;
		const totalPages = Math.max(1, Math.ceil(total / state.pageSize));
		if (state.page > totalPages) state.page = totalPages;
		const startIdx = (state.page - 1) * state.pageSize;
		const paged = filtered.slice(startIdx, startIdx + state.pageSize);
		const showStart = total ? startIdx + 1 : 0;
		const showEnd = Math.min(startIdx + state.pageSize, total);

		const filterBarHtml = `
			<div class="sp-filter-bar">
				<input type="text" id="sp-filter-search" class="sp-filter-input" placeholder="${__(
					"Search by ID..."
				)}" value="${frappe.utils.escape_html(state.search)}">
				<select id="sp-filter-status" class="sp-filter-select">
					<option value="">${__("All Stages / Statuses")}</option>
					${statusOptions
						.map(
							(st) =>
								`<option value="${frappe.utils.escape_html(st)}" ${
									state.statusFilter === st ? "selected" : ""
								}>${frappe.utils.escape_html(st)}</option>`
						)
						.join("")}
				</select>
				${
					state.search || state.statusFilter
						? `<button type="button" class="sp-btn" id="sp-filter-clear">${__(
								"Clear"
						  )}</button>`
						: ""
				}
			</div>
		`;

		const paginationHtml = `
			<div class="sp-pagination">
				<div class="sp-pagination-info">
					<span>${__("Showing {0}–{1} of {2}", [showStart, showEnd, total])}</span>
					<select id="sp-page-size" class="sp-filter-select" style="width:auto;padding:4px 8px;">
						${[10, 20, 50]
							.map(
								(sz) =>
									`<option value="${sz}" ${
										state.pageSize === sz ? "selected" : ""
									}>${sz} / ${__("page")}</option>`
							)
							.join("")}
					</select>
				</div>
				<div class="sp-pagination-actions">
					<button type="button" class="sp-btn" id="sp-page-prev" ${state.page <= 1 ? "disabled" : ""}>${__(
			"Prev"
		)}</button>
					<span style="font-size:12px;color:#4b5563;">${__("Page {0} of {1}", [
						state.page,
						totalPages,
					])}</span>
					<button type="button" class="sp-btn" id="sp-page-next" ${
						state.page >= totalPages ? "disabled" : ""
					}>${__("Next")}</button>
				</div>
			</div>
		`;

		return `
			${filterBarHtml}
			${
				paged.length
					? `<div class="sp-table-wrap"><table class="sp-table"><thead>${
							cfg.headers
					  }</thead><tbody>${paged.map(cfg.renderRow).join("")}</tbody></table></div>`
					: `<div class="text-muted" style="padding:16px 0;">${__(
							"No matching records found."
					  )}</div>`
			}
			${paginationHtml}
		`;
	}

	function openProposalDetailModal(name) {
		frappe.call({
			method: "jabeen.api.supplier_portal.get_commercial_proposal_details",
			args: { name },
			callback(r) {
				if (r.exc || !r.message) return;
				const doc = r.message;
				const readOnlyMetaHtml = !doc.can_edit
					? `<div style="display:flex;justify-content:flex-start;flex-wrap:wrap;gap:16px;margin-bottom:10px;font-size:12.5px;">
						<div><strong>${__("Quotation Number")}:</strong> ${frappe.utils.escape_html(
							doc.quotation_number || "-"
					  )}</div>
						<div><strong>${__("Date")}:</strong> ${frappe.utils.escape_html(doc.transaction_date || "-")}</div>
						<div><strong>${__("Valid Till")}:</strong> ${frappe.utils.escape_html(doc.valid_till || "-")}</div>
					</div>`
					: "";

				const techReadOnlyHtml = `
					<div style="display:flex;flex-direction:column;gap:12px;font-size:13px;">
						<div>
							<div class="sp-kpi-label">${__("Technical Proposal Attachment")}</div>
							${
								doc.technical_proposal
									? `<a href="${frappe.utils.escape_html(
											doc.technical_proposal
									  )}" target="_blank" rel="noopener" class="sp-btn">${__(
											"View Attachment"
									  )}</a>`
									: `<span class="text-muted">${__("No attachment")}</span>`
							}
						</div>
						<div>
							<div class="sp-kpi-label">${__("Technical Notes")}</div>
							<div style="padding:8px 10px;border:1px solid #e5e7eb;border-radius:8px;background:#f9fafb;white-space:pre-wrap;">${frappe.utils.escape_html(
								doc.technical_notes || "-"
							)}</div>
						</div>
					</div>
				`;

				const backdrop = document.createElement("div");
				backdrop.className = "sp-onb-backdrop";
				backdrop.innerHTML = `
					<div class="sp-onb-modal">
						<div class="sp-onb-header">
							<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
								<strong style="font-size:15px;">${__("Proposal — {0}", [
									frappe.utils.escape_html(doc.name),
								])}</strong>
								${doc.supplier_updated ? statusBadge(__("Updated")) : ""}
							</div>
							<button type="button" class="sp-btn" id="sp-view-prop-x">✕</button>
						</div>
						<div class="sp-onb-tabs">
							<button type="button" class="sp-onb-tab is-current" data-vprop-tab="commercial">${__(
								"Commercial"
							)}</button>
							<button type="button" class="sp-onb-tab" data-vprop-tab="technical">${__("Technical")}</button>
						</div>
						<div class="sp-onb-body">
							<div id="sp-vprop-pane-commercial">
								${
									doc.can_edit
										? `<div class="sp-onb-grid" id="sp-vprop-comm-fields" style="margin-bottom:10px;"></div>`
										: readOnlyMetaHtml
								}
								<div class="sp-rfq-items-wrap">
									<table class="sp-table" style="margin:0;">
										<thead><tr><th>${__("Item")}</th><th>${__("Qty")}</th><th>${__(
					"UOM"
				)}</th><th style="text-align:right;">${__(
					"Rate"
				)}</th><th style="text-align:right;">${__("Amount")}</th></tr></thead>
										<tbody>
											${(doc.items || [])
												.map(
													(it) => `<tr>
														<td><strong>${frappe.utils.escape_html(
															it.item_code
														)}</strong><div class="sp-card-sub">${frappe.utils.escape_html(
														it.item_name || ""
													)}</div></td>
														<td>${it.qty}</td>
														<td>${frappe.utils.escape_html(it.uom || "")}</td>
														<td style="text-align:right;">${
															doc.can_edit
																? `<input type="number" min="0" step="0.01" class="sp-rate-input sp-prop-rate" data-item-row="${frappe.utils.escape_html(
																		it.name
																  )}" value="${flt(it.rate)}">`
																: `${frappe.utils.escape_html(
																		doc.currency
																  )} ${flt(it.rate).toFixed(2)}`
														}</td>
														<td style="text-align:right;"><strong>${frappe.utils.escape_html(doc.currency)} ${flt(
														it.amount
													).toFixed(2)}</strong></td>
													</tr>`
												)
												.join("")}
										</tbody>
									</table>
								</div>
								<div style="text-align:right;font-size:14px;font-weight:700;margin-top:8px;">
									${__("Grand Total")}: ${frappe.utils.escape_html(doc.currency)} ${flt(doc.grand_total).toFixed(2)}
								</div>
								${
									doc.can_edit
										? `<div id="sp-vprop-comm-terms" style="margin-top:10px;"></div>`
										: doc.terms
										? `<div style="margin-top:10px;"><div class="sp-kpi-label">${__(
												"Terms & Conditions"
										  )}</div><div style="padding:8px 10px;border:1px solid #e5e7eb;border-radius:8px;background:#f9fafb;font-size:12.5px;max-height:240px;overflow:auto;">${
												frappe.dom?.sanitize_html
													? frappe.dom.sanitize_html(doc.terms)
													: doc.terms
										  }</div></div>`
										: ""
								}
							</div>
							<div id="sp-vprop-pane-technical" style="display:none;">
								${
									doc.can_edit_technical
										? `<div class="sp-onb-grid" id="sp-vprop-tech-fields"></div>`
										: techReadOnlyHtml
								}
							</div>
						</div>
						<div class="sp-onb-footer">
							<button type="button" class="sp-btn" id="sp-vprop-close">${__("Close")}</button>
							<button type="button" class="sp-btn" id="sp-vprop-switch">${__("Next: Technical")}</button>
							${
								doc.can_edit
									? `<button type="button" class="sp-btn sp-btn-primary" id="sp-vprop-save">${__(
											"Update Proposal"
									  )}</button>`
									: ""
							}
						</div>
					</div>
				`;
				document.body.appendChild(backdrop);

				const makeCtrl = (parent, df) => {
					const cell = document.createElement("div");
					parent.appendChild(cell);
					const ctrl = frappe.ui.form.make_control({
						df,
						parent: cell,
						render_input: true,
					});
					if (df.default !== undefined) ctrl.set_value(df.default);
					ctrl.refresh();
					return ctrl;
				};

				const ctrls = {};
				if (doc.can_edit) {
					const commFieldsEl = backdrop.querySelector("#sp-vprop-comm-fields");
					const commTermsEl = backdrop.querySelector("#sp-vprop-comm-terms");
					ctrls.quotation_number = makeCtrl(commFieldsEl, {
						fieldname: "quotation_number",
						fieldtype: "Data",
						label: __("Quotation Number"),
						default: doc.quotation_number || "",
					});
					ctrls.valid_till = makeCtrl(commFieldsEl, {
						fieldname: "valid_till",
						fieldtype: "Date",
						label: __("Valid Till"),
						default: doc.valid_till || "",
					});
					ctrls.terms = makeCtrl(commTermsEl, {
						fieldname: "terms",
						fieldtype: "Small Text",
						label: __("Commercial Terms / Notes"),
						default: doc.terms || "",
					});
				}
				if (doc.can_edit_technical) {
					const techFieldsEl = backdrop.querySelector("#sp-vprop-tech-fields");
					ctrls.technical_proposal = makePortalAttachControl(
						techFieldsEl,
						__("Technical Proposal Attachment"),
						doc.technical_proposal || ""
					);
					ctrls.technical_notes = makeCtrl(techFieldsEl, {
						fieldname: "technical_notes",
						fieldtype: "Small Text",
						label: __("Technical Notes"),
						default: doc.technical_notes || "",
					});
				}

				let activeTab = "commercial";
				const switchTab = (tab) => {
					activeTab = tab;
					backdrop.querySelectorAll("[data-vprop-tab]").forEach((btn) => {
						btn.classList.toggle("is-current", btn.dataset.vpropTab === tab);
					});
					backdrop.querySelector("#sp-vprop-pane-commercial").style.display =
						tab === "commercial" ? "block" : "none";
					backdrop.querySelector("#sp-vprop-pane-technical").style.display =
						tab === "technical" ? "block" : "none";
					backdrop.querySelector("#sp-vprop-switch").textContent =
						tab === "commercial" ? __("Next: Technical") : __("Back: Commercial");
				};

				backdrop.querySelectorAll("[data-vprop-tab]").forEach((btn) => {
					btn.onclick = () => switchTab(btn.dataset.vpropTab);
				});
				backdrop.querySelector("#sp-vprop-switch").onclick = () => {
					switchTab(activeTab === "commercial" ? "technical" : "commercial");
				};

				const close = () => backdrop.remove();
				backdrop.querySelector("#sp-view-prop-x").onclick = close;
				backdrop.querySelector("#sp-vprop-close").onclick = close;
				backdrop.onclick = (e) => {
					if (e.target === backdrop) close();
				};

				const saveBtn = backdrop.querySelector("#sp-vprop-save");
				if (saveBtn) {
					saveBtn.onclick = () => {
						const items = Array.from(backdrop.querySelectorAll(".sp-prop-rate")).map(
							(inp) => ({
								item_name_row: inp.dataset.itemRow,
								rate: flt(inp.value),
							})
						);
						frappe.call({
							method: "jabeen.api.supplier_portal.update_commercial_proposal",
							args: {
								name: doc.name,
								items,
								quotation_number: ctrls.quotation_number?.get_value() || "",
								valid_till: ctrls.valid_till?.get_value() || null,
								terms: ctrls.terms?.get_value() || "",
								technical_proposal: doc.can_edit_technical
									? ctrls.technical_proposal?.get_value() || ""
									: null,
								technical_notes: doc.can_edit_technical
									? ctrls.technical_notes?.get_value() || ""
									: null,
							},
							freeze: true,
							callback(res) {
								if (res.exc) return;
								close();
								frappe.show_alert({
									message: __("Proposal updated."),
									indicator: "green",
								});
								loadPortal();
							},
						});
					};
				}
			},
		});
	}

	function openOrderDetailModal(name) {
		frappe.call({
			method: "jabeen.api.supplier_portal.get_purchase_order_details",
			args: { name },
			callback(r) {
				if (r.exc || !r.message) return;
				const doc = r.message;
				const html = `
					<div style="display:flex;justify-content:flex-start;flex-wrap:wrap;gap:16px;margin-bottom:12px;">
						<div><strong>${__("Date")}:</strong> ${frappe.utils.escape_html(doc.transaction_date || "")}</div>
						<div><strong>${__("Required By")}:</strong> ${frappe.utils.escape_html(
					doc.schedule_date || "-"
				)}</div>
					</div>
					<div class="sp-rfq-items-wrap">
						<table class="sp-table" style="margin:0;">
							<thead><tr><th>${__("Item")}</th><th>${__("Qty")}</th><th>${__("UOM")}</th><th>${__(
					"Rate"
				)}</th><th>${__("Amount")}</th></tr></thead>
							<tbody>
								${(doc.items || [])
									.map(
										(it) => `<tr>
											<td><strong>${frappe.utils.escape_html(
												it.item_code
											)}</strong><div class="sp-card-sub">${frappe.utils.escape_html(
											it.item_name || ""
										)}</div></td>
											<td>${it.qty}</td>
											<td>${frappe.utils.escape_html(it.uom || "")}</td>
											<td>${frappe.utils.escape_html(doc.currency)} ${flt(it.rate).toFixed(2)}</td>
											<td><strong>${frappe.utils.escape_html(doc.currency)} ${flt(it.amount).toFixed(2)}</strong></td>
										</tr>`
									)
									.join("")}
							</tbody>
						</table>
					</div>
					<div style="text-align:right;font-size:14px;font-weight:700;margin-top:8px;">
						${__("Grand Total")}: ${frappe.utils.escape_html(doc.currency)} ${flt(doc.grand_total).toFixed(2)}
					</div>
				`;
				const d = new frappe.ui.Dialog({
					title: __("Purchase Order — {0}", [doc.name]),
					size: "large",
					fields: [{ fieldname: "details_html", fieldtype: "HTML", options: html }],
					primary_action_label: __("Close"),
					primary_action: () => d.hide(),
				});
				if (
					flt(doc.per_billed) < 100 &&
					!["Closed", "Cancelled", "Completed"].includes(doc.status)
				) {
					d.set_secondary_action_label(__("Create Invoice"));
					d.set_secondary_action(() => {
						d.hide();
						openCreatePoInvoiceModal(doc.name);
					});
				}
				d.show();
			},
		});
	}

	function openCreatePoInvoiceModal(poName, editInvName = null) {
		const isEdit = Boolean(editInvName);
		const invObj = isEdit
			? ((state.data && state.data.purchase_invoices) || []).find(
					(x) => x.name === editInvName
			  )
			: null;
		const poObj = !isEdit
			? ((state.data && state.data.purchase_orders) || []).find((p) => p.name === poName)
			: null;
		const currency = (invObj && invObj.currency) || (poObj && poObj.currency) || "SAR";
		let invItems = ((invObj && invObj.items) || (poObj && poObj.items) || []).map((r) => ({
			...r,
		}));

		const d = new frappe.ui.Dialog({
			title: isEdit
				? __("Edit Purchase Invoice — {0}", [editInvName])
				: __("Create Purchase Invoice — {0}", [poName]),
			size: "large",
			fields: [
				{
					fieldname: "bill_no",
					fieldtype: "Data",
					label: __("Supplier Invoice No"),
					default: (invObj && invObj.bill_no) || "",
					reqd: 1,
				},
				{ fieldname: "cb_inv_1", fieldtype: "Column Break" },
				{
					fieldname: "bill_date",
					fieldtype: "Date",
					label: __("Supplier Invoice Date"),
					default: (invObj && invObj.bill_date) || frappe.datetime.get_today(),
					reqd: 1,
				},
				{ fieldname: "sb_inv_items", fieldtype: "Section Break" },
				{
					fieldname: "items_html",
					fieldtype: "HTML",
				},
				{ fieldname: "sb_inv_att", fieldtype: "Section Break" },
				{
					fieldname: "invoice_pdf_html",
					fieldtype: "HTML",
				},
			],
			primary_action_label: isEdit
				? __("Save Purchase Invoice")
				: __("Create Purchase Invoice"),
			primary_action(values) {
				const pdfUrl = pdfCtrl ? pdfCtrl.get_value() : "";
				if (!invItems.length) {
					frappe.msgprint(__("Please keep at least one item to invoice."));
					return;
				}
				if (invItems.some((r) => !(Number(r.qty) > 0))) {
					frappe.msgprint(__("All item quantities must be greater than 0."));
					return;
				}
				if (!pdfUrl) {
					frappe.msgprint(__("Please attach the Purchase Invoice PDF."));
					return;
				}
				const method = isEdit
					? "jabeen.api.supplier_portal.update_purchase_invoice_from_portal"
					: "jabeen.api.supplier_portal.create_purchase_invoice_from_po";
				const args = isEdit
					? {
							purchase_invoice: editInvName,
							bill_no: values.bill_no,
							bill_date: values.bill_date,
							items: JSON.stringify(
								invItems.map((r) => ({
									pi_detail: r.pi_detail,
									po_detail: r.po_detail,
									qty: Number(r.qty),
								}))
							),
							attachments: [pdfUrl],
					  }
					: {
							purchase_order: poName,
							bill_no: values.bill_no,
							bill_date: values.bill_date,
							items: JSON.stringify(
								invItems.map((r) => ({
									po_detail: r.po_detail,
									qty: Number(r.qty),
								}))
							),
							attachments: [pdfUrl],
					  };
				frappe.call({
					method,
					args,
					freeze: true,
					callback(res) {
						if (res.exc || !res.message) return;
						d.hide();
						frappe.show_alert({
							message: isEdit
								? __("Purchase Invoice {0} updated.", [res.message.name])
								: __("Purchase Invoice {0} created.", [res.message.name]),
							indicator: "green",
						});
						frappe.call({
							method: "jabeen.api.supplier_portal.get_supplier_portal_data",
							callback(refreshed) {
								if (refreshed.message) {
									state.data = refreshed.message;
									render();
								}
							},
						});
					},
				});
			},
		});
		let pdfCtrl = null;
		d.show();

		const $attWrap = d.get_field("invoice_pdf_html").$wrapper;
		$attWrap.empty();
		pdfCtrl = makePortalAttachControl(
			$attWrap[0],
			__("Purchase Invoice PDF"),
			(invObj && invObj.custom_attach) || "",
			true
		);
		const pdfInput = $attWrap[0].querySelector(".sp-attach-input");
		if (pdfInput) pdfInput.setAttribute("accept", ".pdf,application/pdf");

		const $itemsWrap = d.get_field("items_html").$wrapper;
		const calcGrandTotal = () =>
			invItems.reduce((sum, r) => sum + Number(r.qty || 0) * Number(r.rate || 0), 0);

		const renderItemsTable = () => {
			if (!invItems.length) {
				$itemsWrap.html(
					`<div class="text-muted small" style="padding:8px 0;">${__(
						"No remaining unbilled items."
					)}</div>`
				);
				return;
			}
			const rowsHtml = invItems
				.map(
					(r, idx) => `
				<tr data-idx="${idx}" style="border-bottom:1px solid #e5e7eb;">
					<td style="padding:8px 10px;">${frappe.utils.escape_html(r.item_name || r.item_code)}</td>
					<td style="padding:8px 10px;color:var(--text-muted);">${frappe.utils.escape_html(
						r.uom || "-"
					)}</td>
					<td style="padding:6px 10px;width:100px;">
						<input type="number" class="form-control input-xs sp-inv-qty" data-idx="${idx}" min="0.01" max="${
						r.remaining_qty || r.qty
					}" step="any" value="${r.qty}" />
					</td>
					<td class="text-right" style="padding:8px 10px;color:var(--text-muted);">${frappe.utils.escape_html(
						currency
					)} ${Number(r.rate || 0).toFixed(2)}</td>
					<td class="text-right sp-inv-amt" style="padding:8px 10px;font-weight:500;">${frappe.utils.escape_html(
						currency
					)} ${(Number(r.qty || 0) * Number(r.rate || 0)).toFixed(2)}</td>
					<td class="text-center" style="padding:6px 8px;width:44px;">
						<button type="button" class="btn btn-xs btn-default sp-inv-del" data-idx="${idx}" title="${__(
						"Remove"
					)}">✕</button>
					</td>
				</tr>`
				)
				.join("");
			$itemsWrap.html(`
				<div class="frappe-control">
					<label class="control-label">${__("Items")}</label>
					<div style="border:1px solid #e5e7eb;border-radius:8px;overflow:hidden;margin-top:4px;">
						<table style="width:100%;border-collapse:collapse;font-size:12.5px;">
							<thead>
								<tr style="background:#f8fafc;border-bottom:1px solid #e5e7eb;color:#475569;">
									<th style="padding:8px 10px;font-weight:600;">${__("Item")}</th>
									<th style="padding:8px 10px;font-weight:600;">${__("UOM")}</th>
									<th style="padding:8px 10px;font-weight:600;">${__("Qty")}</th>
									<th class="text-right" style="padding:8px 10px;font-weight:600;">${__("Rate")}</th>
									<th class="text-right" style="padding:8px 10px;font-weight:600;">${__("Amount")}</th>
									<th style="padding:8px 10px;"></th>
								</tr>
							</thead>
							<tbody>${rowsHtml}</tbody>
						</table>
					</div>
					<div style="display:flex;justify-content:flex-end;align-items:center;gap:12px;margin-top:10px;font-size:13px;">
						<span class="text-muted">${__("Total (Excl. Tax)")}:</span>
						<strong class="sp-inv-grand-total">${frappe.utils.escape_html(
							currency
						)} ${calcGrandTotal().toFixed(2)}</strong>
					</div>
				</div>
			`);
			$itemsWrap.find(".sp-inv-qty").on("input", (e) => {
				const idx = Number(e.currentTarget.dataset.idx);
				let val = Number(e.currentTarget.value);
				const maxQ = Number(invItems[idx].remaining_qty || invItems[idx].qty);
				if (val > maxQ) {
					val = maxQ;
					e.currentTarget.value = maxQ;
				}
				invItems[idx].qty = val;
				$(e.currentTarget)
					.closest("tr")
					.find(".sp-inv-amt")
					.text(
						`${currency} ${(
							Number(val || 0) * Number(invItems[idx].rate || 0)
						).toFixed(2)}`
					);
				$itemsWrap
					.find(".sp-inv-grand-total")
					.text(`${currency} ${calcGrandTotal().toFixed(2)}`);
			});
			$itemsWrap.find(".sp-inv-del").on("click", (e) => {
				const idx = Number(e.currentTarget.dataset.idx);
				invItems.splice(idx, 1);
				renderItemsTable();
			});
		};
		renderItemsTable();
	}

	function openRfqModal(rfqName) {
		frappe.call({
			method: "jabeen.api.supplier_portal.get_rfq_details",
			args: { rfq_name: rfqName },
			callback(r) {
				if (r.exc || !r.message) return;
				const rfq = r.message;
				const itemsTableHtml = `
					<div class="sp-rfq-items-wrap">
						<table class="sp-table" style="margin:0;">
							<thead>
								<tr>
									<th>${__("Item")}</th>
									<th>${__("Qty")}</th>
									<th>${__("UOM")}</th>
									<th style="text-align:right;">${__("Unit Rate")}</th>
								</tr>
							</thead>
							<tbody>
								${rfq.items
									.map(
										(it) => `
									<tr>
										<td><strong>${frappe.utils.escape_html(
											it.item_code
										)}</strong><div class="sp-card-sub">${frappe.utils.escape_html(
											it.item_name || ""
										)}</div></td>
										<td>${it.qty}</td>
										<td>${frappe.utils.escape_html(it.uom || "")}</td>
										<td style="text-align:right;">
											<input type="number" min="0" step="0.01" class="sp-rate-input" data-rfq-item="${frappe.utils.escape_html(
												it.name
											)}" data-qty="${it.qty}" value="0">
										</td>
									</tr>`
									)
									.join("")}
							</tbody>
						</table>
					</div>
				`;

				const rfqTermsBlock =
					rfq.payment_terms_template || rfq.incoterm || rfq.tc_name || rfq.terms
						? `
					<div style="margin-top:12px;padding:10px 12px;border:1px solid #e5e7eb;border-radius:8px;background:#f9fafb;">
						<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px;font-size:12px;">
							${
								rfq.payment_terms_template
									? `<div><span class="sp-muted">${__(
											"Payment Terms"
									  )}:</span> <strong>${frappe.utils.escape_html(
											rfq.payment_terms_template
									  )}</strong></div>`
									: ""
							}
							${
								rfq.incoterm
									? `<div><span class="sp-muted">${__(
											"Incoterm"
									  )}:</span> <strong>${frappe.utils.escape_html(
											rfq.incoterm
									  )}</strong></div>`
									: ""
							}
							${
								rfq.tc_name
									? `<div><span class="sp-muted">${__(
											"Terms"
									  )}:</span> <strong>${frappe.utils.escape_html(
											rfq.tc_name
									  )}</strong></div>`
									: ""
							}
						</div>
						${
							rfq.terms
								? `<div style="margin-top:8px;padding-top:8px;border-top:1px solid #e5e7eb;font-size:12px;max-height:240px;overflow:auto;">${rfq.terms}</div>`
								: ""
						}
					</div>`
						: "";

				const backdrop = document.createElement("div");
				backdrop.className = "sp-onb-backdrop";
				backdrop.innerHTML = `
					<div class="sp-onb-modal">
						<div class="sp-onb-header">
							<strong style="font-size:15px;">${__("Submit Proposal — {0}", [
								frappe.utils.escape_html(rfq.name),
							])}</strong>
							<button type="button" class="sp-btn" id="sp-prop-x">✕</button>
						</div>
						<div class="sp-onb-tabs">
							<button type="button" class="sp-onb-tab is-current" data-prop-tab="commercial">${__(
								"Commercial"
							)}</button>
							<button type="button" class="sp-onb-tab" data-prop-tab="technical">${__("Technical")}</button>
						</div>
						<div class="sp-onb-body">
							<div id="sp-prop-pane-commercial">
								<div class="sp-onb-grid" id="sp-prop-comm-fields"></div>
								<div style="margin-top:12px;">
									<div style="font-size:12.5px;font-weight:600;margin-bottom:6px;">${__("Item Rates")}</div>
									${itemsTableHtml}
								</div>
								${rfqTermsBlock}
							</div>
							<div id="sp-prop-pane-technical" style="display:none;">
								<div class="sp-onb-grid" id="sp-prop-tech-fields"></div>
								<div id="sp-prop-tech-notes" style="margin-top:12px;"></div>
							</div>
						</div>
						<div class="sp-onb-footer">
							<button type="button" class="sp-btn" id="sp-prop-cancel">${__("Cancel")}</button>
							<button type="button" class="sp-btn" id="sp-prop-switch">${__("Next: Technical")}</button>
							<button type="button" class="sp-btn sp-btn-primary" id="sp-prop-submit">${__(
								"Submit Proposal"
							)}</button>
						</div>
					</div>
				`;
				document.body.appendChild(backdrop);

				const makeCtrl = (parent, df) => {
					const cell = document.createElement("div");
					parent.appendChild(cell);
					const ctrl = frappe.ui.form.make_control({
						df,
						parent: cell,
						render_input: true,
					});
					ctrl.refresh();
					return ctrl;
				};

				const commFieldsEl = backdrop.querySelector("#sp-prop-comm-fields");
				const techFieldsEl = backdrop.querySelector("#sp-prop-tech-fields");
				const techNotesEl = backdrop.querySelector("#sp-prop-tech-notes");

				const ctrls = {
					quotation_number: makeCtrl(commFieldsEl, {
						fieldname: "quotation_number",
						fieldtype: "Data",
						label: __("Quotation Number"),
					}),
					valid_till: makeCtrl(commFieldsEl, {
						fieldname: "valid_till",
						fieldtype: "Date",
						label: __("Valid Till"),
					}),
					commercial_proposal: makePortalAttachControl(
						commFieldsEl,
						__("Commercial Proposal (PDF) *"),
						""
					),
					technical_proposal: makePortalAttachControl(
						techFieldsEl,
						__("Technical Proposal (PDF) *"),
						""
					),
					technical_notes: makeCtrl(techNotesEl, {
						fieldname: "technical_notes",
						fieldtype: "Small Text",
						label: __("Technical Notes"),
					}),
				};

				let activeTab = "commercial";
				const switchTab = (tab) => {
					activeTab = tab;
					backdrop.querySelectorAll("[data-prop-tab]").forEach((btn) => {
						btn.classList.toggle("is-current", btn.dataset.propTab === tab);
					});
					backdrop.querySelector("#sp-prop-pane-commercial").style.display =
						tab === "commercial" ? "block" : "none";
					backdrop.querySelector("#sp-prop-pane-technical").style.display =
						tab === "technical" ? "block" : "none";
					backdrop.querySelector("#sp-prop-switch").textContent =
						tab === "commercial" ? __("Next: Technical") : __("Back: Commercial");
				};

				backdrop.querySelectorAll("[data-prop-tab]").forEach((btn) => {
					btn.onclick = () => switchTab(btn.dataset.propTab);
				});
				backdrop.querySelector("#sp-prop-switch").onclick = () => {
					switchTab(activeTab === "commercial" ? "technical" : "commercial");
				};

				const close = () => backdrop.remove();
				backdrop.querySelector("#sp-prop-x").onclick = close;
				backdrop.querySelector("#sp-prop-cancel").onclick = close;
				backdrop.onclick = (e) => {
					if (e.target === backdrop) close();
				};

				backdrop.querySelector("#sp-prop-submit").onclick = () => {
					const commPdf = (ctrls.commercial_proposal.get_value() || "").trim();
					const techPdf = (ctrls.technical_proposal.get_value() || "").trim();
					const isPdf = (u) => u && u.split("?")[0].toLowerCase().endsWith(".pdf");
					if (!isPdf(commPdf)) {
						frappe.msgprint(__("Commercial Proposal (PDF) attachment is required."));
						switchTab("commercial");
						return;
					}
					if (!isPdf(techPdf)) {
						frappe.msgprint(__("Technical Proposal (PDF) attachment is required."));
						switchTab("technical");
						return;
					}
					const items = Array.from(backdrop.querySelectorAll(".sp-rate-input")).map(
						(inp) => ({
							rfq_item_name: inp.dataset.rfqItem,
							qty: flt(inp.dataset.qty),
							rate: flt(inp.value),
						})
					);
					frappe.call({
						method: "jabeen.api.supplier_portal.submit_rfq_quotation",
						args: {
							rfq_name: rfq.name,
							items,
							quotation_number: ctrls.quotation_number.get_value() || "",
							valid_till: ctrls.valid_till.get_value() || null,
							technical_proposal: techPdf,
							commercial_proposal: commPdf,
							technical_notes: ctrls.technical_notes.get_value() || "",
						},
						freeze: true,
						callback(res) {
							if (res.exc) return;
							close();
							frappe.show_alert({
								message: __("Commercial Proposal {0} submitted.", [
									res.message.commercial_proposal,
								]),
								indicator: "green",
							});
							loadPortal();
						},
					});
				};
			},
		});
	}

	function openOnboardingModal(stepNum = 1) {
		const d = state.data;
		const sup = d.supplier || {};
		const addr = d.address || {};
		const ba = d.bank_account || {};
		const stepStates = getStepStates(
			(d.onboarding || {}).checklist,
			(d.onboarding || {}).template_steps
		);
		const stepIdx = Math.max(
			0,
			stepStates.findIndex((s) => s.step === stepNum)
		);
		const activeStep = stepStates[stepIdx]
			? stepStates[stepIdx].step
			: stepStates[0]?.step || 1;
		const prevStep = stepIdx > 0 ? stepStates[stepIdx - 1].step : null;
		const nextWizStep = stepIdx < stepStates.length - 1 ? stepStates[stepIdx + 1].step : null;

		const supCountryInit = (sup.country || addr.country || "").trim();
		const isVatMandatory =
			supCountryInit === "Saudi Arabia" || sup.supplier_type === "Company";

		const stepFieldsMap = {
			1: [
				{
					fieldname: "tax_id",
					fieldtype: "Data",
					label: isVatMandatory ? __("VAT No (Tax ID) *") : __("VAT No (Tax ID)"),
					default: sup.tax_id || "",
				},
				{
					fieldname: "cr_no",
					fieldtype: "Data",
					label: __("CR No"),
					default: sup.cr_no || "",
				},
				{
					fieldname: "custom_supplier_name_ar",
					fieldtype: "Data",
					label: __("Supplier Name (Arabic)"),
					default: sup.custom_supplier_name_ar || "",
				},
				{
					fieldname: "website",
					fieldtype: "Data",
					label: __("Website"),
					default: sup.website || "",
				},
				{
					fieldname: "tax_withholding_category",
					fieldtype: "Select",
					label: __("Tax Withholding Category *"),
					options: [
						{ label: "", value: "" },
						...(d.tax_withholding_categories || []).map((c) => ({
							label: c.category_name ? `${c.name} — ${c.category_name}` : c.name,
							value: c.name,
						})),
					],
					default: sup.tax_withholding_category || "",
				},
			],
			2: [
				{
					fieldname: "address_line1",
					fieldtype: "Data",
					label: __("Street Name"),
					default: addr.address_line1 || "",
				},
				{
					fieldname: "address_line2",
					fieldtype: "Data",
					label: __("Building Number"),
					default: addr.address_line2 || "",
				},
				{
					fieldname: "city",
					fieldtype: "Data",
					label: __("District / Sub-Division"),
					default: addr.city || "",
				},
				{
					fieldname: "county",
					fieldtype: "Data",
					label: __("City Name"),
					default: addr.county || "",
				},
				{
					fieldname: "country",
					fieldtype: "Select",
					label: __("Country"),
					options: (d.countries || []).join("\n"),
					default: addr.country || sup.country || "Saudi Arabia",
				},
				{
					fieldname: "pincode",
					fieldtype: "Data",
					label: __("Postal Code"),
					default: addr.pincode || "",
				},
				{
					fieldname: "phone",
					fieldtype: "Data",
					label: __("Phone"),
					default: addr.phone || "",
				},
			],
			3: [
				{
					fieldname: "bank_name",
					fieldtype: "Autocomplete",
					label: __("Bank Name"),
					options: d.banks || [],
					default: ba.bank || "",
				},
				{
					fieldname: "bank_account_no",
					fieldtype: "Data",
					label: __("Account Number"),
					default: ba.bank_account_no || "",
				},
				{
					fieldname: "iban",
					fieldtype: "Data",
					label: __("IBAN"),
					default: ba.iban || "",
				},
			],
		};

		const backdrop = document.createElement("div");
		backdrop.className = "sp-onb-backdrop";
		backdrop.innerHTML = `
			<div class="sp-onb-modal">
				<div class="sp-onb-header">
					<strong style="font-size:15px;">${__("Supplier Onboarding")}</strong>
					<button class="sp-btn" id="sp-onb-x">✕</button>
				</div>
				<div class="sp-onb-tabs">
					${stepStates
						.map(
							(s, i) => `
						<button type="button" class="sp-onb-tab ${
							s.step === activeStep ? "is-current" : s.done ? "is-done" : ""
						}" data-wiz-jump="${s.step}" title="${frappe.utils.escape_html(s.desc)}">
							${i + 1}. ${frappe.utils.escape_html(s.title)} ${s.done ? "✓" : ""}
						</button>`
						)
						.join("")}
				</div>
				<div class="sp-onb-body">
					<div class="sp-onb-grid" id="sp-onb-fields"></div>
				</div>
				<div class="sp-onb-footer">
					<button type="button" class="sp-btn" id="sp-onb-back">${
						prevStep ? __("Back") : __("Close")
					}</button>
					<button type="button" class="sp-btn sp-btn-primary" id="sp-onb-next">${
						nextWizStep ? __("Save & Next") : __("Finish Onboarding")
					}</button>
				</div>
			</div>
		`;
		document.body.appendChild(backdrop);

		const fieldsContainer = backdrop.querySelector("#sp-onb-fields");
		const controls = {};
		const docControls = [];
		if (activeStep === 4) {
			const onbDocs = d.onboarding_documents || [];
			if (!onbDocs.length) {
				const note = document.createElement("div");
				note.className = "sp-muted";
				note.textContent = __("No additional onboarding documents are required.");
				fieldsContainer.appendChild(note);
			} else {
				onbDocs.forEach((docRow) => {
					const cell = document.createElement("div");
					fieldsContainer.appendChild(cell);
					const lbl = `${docRow.document_name}${docRow.mandatory ? " *" : ""}`;
					const ctrl = makePortalAttachControl(cell, lbl, docRow.attachment || "");
					docControls.push({ document_name: docRow.document_name, ctrl });
				});
			}
		} else {
			(stepFieldsMap[activeStep] || []).forEach((df) => {
				const cell = document.createElement("div");
				fieldsContainer.appendChild(cell);
				const ctrl = frappe.ui.form.make_control({
					df,
					parent: cell,
					render_input: true,
				});
				if (df.default !== undefined) {
					ctrl.set_value(df.default);
				}
				ctrl.refresh();
				controls[df.fieldname] = ctrl;
			});
			if (activeStep === 1 && controls.tax_withholding_category) {
				const cVal = (sup.country || addr.country || "").trim();
				const hasOpts = (d.tax_withholding_categories || []).length > 0;
				const wrap = controls.tax_withholding_category.$wrapper.parent();
				wrap.toggle(Boolean(cVal && cVal !== "Saudi Arabia" && hasOpts));
			}
		}

		const close = () => backdrop.remove();
		backdrop.querySelector("#sp-onb-x").onclick = close;
		backdrop.querySelector("#sp-onb-back").onclick = () => {
			close();
			if (prevStep) openOnboardingModal(prevStep);
		};
		backdrop.querySelectorAll("[data-wiz-jump]").forEach((btn) => {
			btn.onclick = () => {
				const target = Number(btn.dataset.wizJump || 1);
				close();
				openOnboardingModal(target);
			};
		});
		backdrop.querySelector("#sp-onb-next").onclick = () => {
			const values = {};
			Object.entries(controls).forEach(([k, ctrl]) => {
				values[k] = ctrl.get_value();
			});
			const supCountry = (sup.country || addr.country || "").trim();
			const vatRequired = supCountry === "Saudi Arabia" || sup.supplier_type === "Company";
			if (activeStep === 1 && vatRequired && !(values.tax_id || "").trim()) {
				frappe.msgprint(__("VAT No (Tax ID) is mandatory."));
				return;
			}
			if (
				activeStep === 1 &&
				supCountry &&
				supCountry !== "Saudi Arabia" &&
				(d.tax_withholding_categories || []).length > 0 &&
				!values.tax_withholding_category
			) {
				frappe.msgprint(
					__("Please select a Tax Withholding Category (or Withholding Not Applicable).")
				);
				return;
			}
			if (docControls.length) {
				values.documents = docControls.map((dc) => ({
					document_name: dc.document_name,
					attachment: dc.ctrl.get_value() || "",
				}));
			}
			frappe.call({
				method: "jabeen.api.supplier_portal.update_supplier_onboarding",
				args: values,
				freeze: true,
				error(err) {
					console.error("Onboarding save error:", err);
					frappe.msgprint(
						__(
							"Could not save onboarding details. Please check your inputs and try again."
						)
					);
				},
				callback(res) {
					if (res.exc) return;
					close();
					frappe.call({
						method: "jabeen.api.supplier_portal.get_supplier_portal_data",
						callback(refreshed) {
							if (refreshed.message) {
								state.data = refreshed.message;
								try {
									render();
								} catch (err) {
									console.error("Supplier Portal render error:", err);
									root.innerHTML = `<div class="sp-panel">${__(
										"Unable to render Supplier Portal. Check browser console."
									)}</div>`;
								}
							}
							if (nextWizStep) {
								openOnboardingModal(nextWizStep);
							} else {
								frappe.show_alert({
									message: __("Onboarding updated."),
									indicator: "green",
								});
							}
						},
					});
				},
			});
		};
	}

	loadPortal();
});
