frappe.pages["ess-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("ESS"),
		single_column: true,
	});

	page.main.html(
		'<div class="ess-page"><div class="text-muted p-4">' + __("Loading...") + "</div></div>"
	);
	page._ess_container = page.main.find(".ess-page");
	page._ess_req_tab = "my";

	page.set_secondary_action(__("Refresh"), () => load_ess_dashboard(page));
	page.add_inner_button(__("Enable Alerts"), () => handle_ess_push_opt_in());
	load_ess_dashboard(page);
};

frappe.pages["ess-dashboard"].on_page_show = function (wrapper) {
	const page = wrapper.page;
	if (page && page._ess_loaded) {
		load_ess_dashboard(page);
	}
};

function load_ess_dashboard(page) {
	page._ess_loaded = true;
	frappe.call({
		method: "jabeen.api.ess.get_ess_dashboard_data",
		callback(r) {
			render_ess_dashboard(page, r.message || {});
		},
	});
}

function get_card_definitions(data, page) {
	const emp = data.employee;
	const counts = data.counts || {};
	const empFilter = emp ? { employee: emp.name } : {};

	return {
		employee: {
			id: "employee",
			title: __("My Profile"),
			subtitle: emp ? emp.name : __("Employee"),
			icon: "user",
			badge: "",
			primary_label: __("Open"),
			primary_icon: "arrow-up-right",
			primary_action: () =>
				emp
					? frappe.set_route("Form", "Employee", emp.name)
					: frappe.set_route("List", "Employee"),
			secondary_label: null,
		},
		employee_checkin: {
			id: "employee_checkin",
			title: __("Checkin"),
			subtitle: __("Today: {0}", [counts.employee_checkin || 0]),
			icon: "map-pin",
			badge: counts.employee_checkin ? `${counts.employee_checkin}` : "",
			primary_label: data.next_log_type === "OUT" ? __("Out") : __("In"),
			primary_icon: data.next_log_type === "OUT" ? "log-out" : "log-in",
			primary_action: () => handle_ess_checkin(data, page),
			secondary_label: __("Logs"),
			secondary_action: () => frappe.set_route("List", "Employee Checkin", empFilter),
		},
		leave_application: {
			id: "leave_application",
			title: __("Leave"),
			subtitle: __("Applications"),
			icon: "calendar",
			badge: counts.leave_application ? `${counts.leave_application}` : "",
			primary_label: __("New"),
			primary_icon: "plus",
			primary_action: () => frappe.new_doc("Leave Application", empFilter),
			secondary_label: __("View"),
			secondary_action: () => frappe.set_route("List", "Leave Application", empFilter),
		},
		attendance_request: {
			id: "attendance_request",
			title: __("Attendance"),
			subtitle: __("Requests"),
			icon: "clock",
			badge: counts.attendance_request ? `${counts.attendance_request}` : "",
			primary_label: __("New"),
			primary_icon: "plus",
			primary_action: () => frappe.new_doc("Attendance Request", empFilter),
			secondary_label: __("View"),
			secondary_action: () => frappe.set_route("List", "Attendance Request", empFilter),
		},
		overtime_request: {
			id: "overtime_request",
			title: __("Overtime"),
			subtitle: __("Requests"),
			icon: "watch",
			badge: counts.overtime_request ? `${counts.overtime_request}` : "",
			primary_label: __("New"),
			primary_icon: "plus",
			primary_action: () => frappe.new_doc("Overtime Request", empFilter),
			secondary_label: __("View"),
			secondary_action: () => frappe.set_route("List", "Overtime Request", empFilter),
		},
		sport_club_subscription: {
			id: "sport_club_subscription",
			title: __("Sport Club"),
			subtitle: __("Subscriptions"),
			icon: "award",
			badge: counts.sport_club_subscription ? `${counts.sport_club_subscription}` : "",
			primary_label: __("New"),
			primary_icon: "plus",
			primary_action: () => frappe.new_doc("Sport Club Subscription", empFilter),
			secondary_label: __("View"),
			secondary_action: () => frappe.set_route("List", "Sport Club Subscription", empFilter),
		},
		education_expense: {
			id: "education_expense",
			title: __("Education"),
			subtitle: __("Expense"),
			icon: "book",
			badge: counts.education_expense ? `${counts.education_expense}` : "",
			primary_label: __("New"),
			primary_icon: "plus",
			primary_action: () => frappe.new_doc("Education Expense", empFilter),
			secondary_label: __("View"),
			secondary_action: () => frappe.set_route("List", "Education Expense", empFilter),
		},
		business_trip: {
			id: "business_trip",
			title: __("Business Trip"),
			subtitle: __("Travel"),
			icon: "send",
			badge: counts.business_trip ? `${counts.business_trip}` : "",
			primary_label: __("New"),
			primary_icon: "plus",
			primary_action: () => frappe.new_doc("Business Trip", empFilter),
			secondary_label: __("View"),
			secondary_action: () => frappe.set_route("List", "Business Trip", empFilter),
		},
		employee_advance: {
			id: "employee_advance",
			title: __("Advance"),
			subtitle: __("Employee Advance"),
			icon: "credit-card",
			badge: counts.employee_advance ? `${counts.employee_advance}` : "",
			primary_label: __("New"),
			primary_icon: "plus",
			primary_action: () => frappe.new_doc("Employee Advance", empFilter),
			secondary_label: __("View"),
			secondary_action: () => frappe.set_route("List", "Employee Advance", empFilter),
		},
	};
}

function render_ess_dashboard(page, data) {
	const $container = page._ess_container;
	if (page._ess_clock_timer) {
		clearInterval(page._ess_clock_timer);
	}

	const emp = data.employee;
	const firstName = emp ? emp.first_name || emp.employee_name : frappe.session.user_fullname;
	const nextLog = data.next_log_type || "IN";
	const isOut = nextLog === "OUT";
	const lastLog = data.last_checkin;
	const lastText = lastLog
		? __("Last {0}: {1}", [
				lastLog.log_type === "IN" ? __("In") : __("Out"),
				frappe.datetime.str_to_user(lastLog.time),
		  ])
		: __("No check-in recorded yet");

	const empMeta = [emp?.designation, emp?.department].filter(Boolean).join(" · ");

	const heroHtml = `
		<div class="ess-hero-card">
			<div class="ess-hero-left">
				<h2 class="ess-greeting">${__("Hey, {0}", [frappe.utils.escape_html(firstName)])}</h2>
				<div class="ess-submeta">${lastText}${
		empMeta ? ` &middot; ${frappe.utils.escape_html(empMeta)}` : ""
	}</div>
			</div>
			<div class="ess-hero-right">
				<div class="ess-clock-box">
					<div class="ess-live-clock" id="ess-live-clock">--:--:--</div>
					<div class="ess-live-date" id="ess-live-date"></div>
				</div>
				<button type="button" class="btn ${
					isOut ? "btn-danger" : "btn-primary"
				} ess-checkin-btn" id="ess-hero-checkin-btn">
					${frappe.utils.icon(isOut ? "log-out" : "log-in", "sm")}
					<span>${isOut ? __("Check Out") : __("Check In")}</span>
				</button>
			</div>
		</div>
	`;

	const defs = get_card_definitions(data, page);
	const order = data.card_order || Object.keys(defs);
	let cardsHtml = "";
	order.forEach((key) => {
		const card = defs[key];
		if (!card) return;
		const badgeHtml = card.badge
			? `<span class="indicator-pill blue" style="margin-left: 4px;">${frappe.utils.escape_html(
					card.badge
			  )}</span>`
			: "";
		const secondaryBtn = card.secondary_label
			? `<button type="button" class="btn btn-xs btn-default ess-btn-secondary" data-card="${card.id}">${card.secondary_label}</button>`
			: "";

		cardsHtml += `
			<div class="ess-module-card" data-card-id="${card.id}">
				<div class="ess-card-head">
					<div class="ess-card-title-wrap" data-card="${card.id}">
						<div class="ess-card-icon ess-icon-${card.id}">${frappe.utils.icon(card.icon, "md")}</div>
						<div>
							<div class="ess-card-title">${card.title}${badgeHtml}</div>
							<div class="ess-card-desc">${card.subtitle}</div>
						</div>
					</div>
					<span class="ess-drag-handle" title="${__("Drag to reorder")}">⋮⋮</span>
				</div>
				<div class="ess-card-actions">
					<button type="button" class="btn btn-xs btn-default ess-btn-primary" data-card="${card.id}">
						${frappe.utils.icon(card.primary_icon, "xs")}
						<span>${card.primary_label}</span>
					</button>
					${secondaryBtn}
				</div>
			</div>
		`;
	});

	const teamCount = (data.team_approvals || []).length;
	if (!page._ess_req_tab) page._ess_req_tab = teamCount ? "team" : "my";

	const detailsHtml = `
		<div class="ess-details-grid">
			<div class="ess-panel">
				<div class="ess-panel-head">
					<h3 class="ess-panel-title">${__("Recent Check-Ins")}</h3>
					<button type="button" class="btn btn-xs btn-default" id="ess-view-all-checkins">${__(
						"View All"
					)}</button>
				</div>
				<div id="ess-checkins-list">${build_checkins_html(data.recent_checkins || [])}</div>
			</div>
			<div class="ess-panel">
				<div class="ess-panel-head">
					<h3 class="ess-panel-title">${__("Requests")}</h3>
					<div class="ess-segmented">
						<button type="button" class="ess-seg-btn ${
							page._ess_req_tab === "my" ? "active" : ""
						}" data-tab="my">${__("My Requests")}</button>
						<button type="button" class="ess-seg-btn ${
							page._ess_req_tab === "team" ? "active" : ""
						}" data-tab="team">
							${__("Team Requests")}${teamCount ? ` (${teamCount})` : ""}
						</button>
					</div>
				</div>
				<div id="ess-requests-list">${build_requests_html(page._ess_req_tab, data)}</div>
			</div>
		</div>
	`;

	$container.html(`
		${heroHtml}
		<div class="ess-section-header">
			<h3 class="ess-section-title">${__("Quick Access")}</h3>
			<button type="button" class="btn btn-xs btn-default" id="ess-reset-order-btn">${__(
				"Reset Order"
			)}</button>
		</div>
		<div class="ess-cards-grid" id="ess-cards-grid">${cardsHtml}</div>
		${detailsHtml}
	`);

	start_live_clock($container, page);

	$container.find("#ess-hero-checkin-btn").on("click", () => handle_ess_checkin(data, page));
	$container.find("#ess-view-all-checkins").on("click", () => {
		frappe.set_route("List", "Employee Checkin", emp ? { employee: emp.name } : {});
	});
	$container.find("#ess-reset-order-btn").on("click", () => {
		frappe.call({
			method: "jabeen.api.ess.save_ess_card_order",
			args: { order: Object.keys(defs) },
			callback: () => load_ess_dashboard(page),
		});
	});

	$container.find(".ess-btn-primary").on("click", function () {
		const card = defs[$(this).data("card")];
		if (card && card.primary_action) card.primary_action();
	});

	$container.find(".ess-btn-secondary, .ess-card-title-wrap").on("click", function () {
		const card = defs[$(this).data("card")];
		if (card && card.secondary_action) card.secondary_action();
		else if (card && card.primary_action) card.primary_action();
	});

	$container.find(".ess-seg-btn").on("click", function () {
		page._ess_req_tab = $(this).data("tab");
		$container.find(".ess-seg-btn").removeClass("active");
		$(this).addClass("active");
		$container.find("#ess-requests-list").html(build_requests_html(page._ess_req_tab, data));
		bind_request_rows($container, page);
	});

	$container.find("#ess-checkins-list .ess-feed-row").on("click", function () {
		frappe.set_route("Form", "Employee Checkin", $(this).data("name"));
	});

	bind_request_rows($container, page);
	init_ess_sortable($container);
}

function build_checkins_html(checkins) {
	if (!checkins.length) {
		return `<div class="ess-empty">${__("No check-ins recorded yet.")}</div>`;
	}
	return checkins
		.map((c) => {
			const pill = c.log_type === "IN" ? "green" : "orange";
			return `
				<div class="ess-feed-row" data-name="${frappe.utils.escape_html(c.name)}">
					<div>
						<div class="font-weight-bold" style="font-size: 0.88rem;">${frappe.datetime.str_to_user(
							c.time
						)}</div>
						<div class="text-muted small">${frappe.utils.escape_html(c.shift || __("Standard"))}</div>
					</div>
					<span class="indicator-pill ${pill}">${frappe.utils.escape_html(c.log_type)}</span>
				</div>
			`;
		})
		.join("");
}

function build_requests_html(tab, data) {
	const items = tab === "team" ? data.team_approvals || [] : data.my_requests || [];
	if (!items.length) {
		return `<div class="ess-empty">${
			tab === "team" ? __("No pending team approvals.") : __("No recent requests.")
		}</div>`;
	}
	return items
		.map((req) => {
			const sub =
				tab === "team"
					? `${frappe.utils.escape_html(
							req.employee_name || ""
					  )} &middot; ${frappe.utils.escape_html(req.name)}`
					: `${frappe.utils.escape_html(req.name)}${
							req.ref_date
								? ` &middot; ${frappe.datetime.str_to_user(req.ref_date)}`
								: ""
					  }`;
			const pillColor = /approve|cleared|submitted/i.test(req.status)
				? "green"
				: /reject|cancel/i.test(req.status)
				? "red"
				: "orange";
			const actionBtn =
				tab === "team"
					? `<button type="button" class="btn btn-xs btn-default ess-team-actions-btn" data-doctype="${frappe.utils.escape_html(
							req.doctype
					  )}" data-name="${frappe.utils.escape_html(req.name)}">${__(
							"Actions"
					  )}</button>`
					: "";
			return `
				<div class="ess-feed-row" data-tab="${tab}" data-doctype="${frappe.utils.escape_html(
				req.doctype
			)}" data-name="${frappe.utils.escape_html(req.name)}">
					<div>
						<div class="font-weight-bold" style="font-size: 0.88rem;">${__(req.doctype)}</div>
						<div class="text-muted small">${sub}</div>
					</div>
					<div class="d-flex align-items-center" style="gap: 6px;">
						${actionBtn}
						<span class="indicator-pill ${pillColor}">${frappe.utils.escape_html(req.status)}</span>
					</div>
				</div>
			`;
		})
		.join("");
}

function bind_request_rows($container, page) {
	$container.find("#ess-requests-list .ess-team-actions-btn").on("click", function (e) {
		e.stopPropagation();
		open_team_approval_modal($(this).data("doctype"), $(this).data("name"), page);
	});

	$container.find("#ess-requests-list .ess-feed-row").on("click", function () {
		open_ess_doc_preview($(this).data("doctype"), $(this).data("name"));
	});
}

function open_ess_doc_preview(doctype, name) {
	if (frappe.ui && typeof frappe.ui.get_side_panel === "function") {
		frappe.ui.get_side_panel().open(doctype, name);
	} else {
		frappe.set_route("Form", doctype, name);
	}
}

function open_team_approval_modal(doctype, name, page) {
	frappe.call({
		method: "jabeen.api.ess.get_ess_request_details",
		args: { doctype, name },
		callback(r) {
			const info = r.message;
			if (!info) return;

			const rowsHtml = (info.summary || [])
				.map(
					(row) => `
					<div class="d-flex justify-content-between py-2" style="border-bottom: 1px solid var(--border-color, #f1f5f9);">
						<span class="text-muted small">${frappe.utils.escape_html(row.label)}</span>
						<strong style="font-size: 0.88rem; text-align: right;">${frappe.utils.escape_html(
							row.value
						)}</strong>
					</div>`
				)
				.join("");

			const actionsHtml = (info.actions || [])
				.map((a) => {
					const isReject = /reject/i.test(a.action);
					const cls = isReject ? "btn-danger" : "btn-primary";
					return `<button type="button" class="btn btn-sm ${cls} ess-wf-action-btn" data-action="${frappe.utils.escape_html(
						a.action
					)}">${__(a.action)}</button>`;
				})
				.join("");

			const bodyHtml = `
				<div>
					<div class="mb-2"><span class="indicator-pill orange">${frappe.utils.escape_html(
						info.status
					)}</span></div>
					${rowsHtml}
					<div class="d-flex flex-wrap justify-content-between align-items-center mt-3" style="gap: 8px;">
						<button type="button" class="btn btn-sm btn-default" id="ess-open-full-form">${__(
							"Open Full Form"
						)}</button>
						<div class="d-flex" style="gap: 8px;">${actionsHtml}</div>
					</div>
				</div>
			`;

			const d = new frappe.ui.Dialog({
				title: `${__(doctype)} · ${name}`,
				fields: [{ fieldtype: "HTML", fieldname: "details", options: bodyHtml }],
			});
			d.show();

			d.$wrapper.find("#ess-open-full-form").on("click", () => {
				d.hide();
				frappe.set_route("Form", doctype, name);
			});

			d.$wrapper.find(".ess-wf-action-btn").on("click", function () {
				const action = $(this).data("action");
				frappe.call({
					method: "jabeen.api.ess.apply_ess_workflow_action",
					args: { doctype, name, action },
					freeze: true,
					callback(res) {
						d.hide();
						if (!res.exc) {
							frappe.show_alert({
								message: __("{0}: {1}", [name, action]),
								indicator: "green",
							});
							load_ess_dashboard(page);
						}
					},
				});
			});
		},
	});
}

function start_live_clock($container, page) {
	const update = () => {
		const now = new Date();
		$container.find("#ess-live-clock").text(
			now.toLocaleTimeString([], {
				hour: "2-digit",
				minute: "2-digit",
				second: "2-digit",
			})
		);
		$container.find("#ess-live-date").text(
			now.toLocaleDateString([], {
				weekday: "short",
				day: "2-digit",
				month: "short",
				year: "numeric",
			})
		);
	};
	update();
	page._ess_clock_timer = setInterval(update, 1000);
}

function init_ess_sortable($container) {
	const grid = $container.find("#ess-cards-grid")[0];
	if (!grid || typeof Sortable === "undefined") return;

	new Sortable(grid, {
		animation: 150,
		handle: ".ess-drag-handle",
		ghostClass: "sortable-ghost",
		onEnd() {
			const newOrder = Array.from(grid.querySelectorAll(".ess-module-card")).map((el) =>
				el.getAttribute("data-card-id")
			);
			frappe.call({
				method: "jabeen.api.ess.save_ess_card_order",
				args: { order: newOrder },
			});
		},
	});
}

function handle_ess_checkin(data, page) {
	if (!data.employee) {
		frappe.msgprint(__("No active Employee record is linked to your user account."));
		return;
	}

	const logType = data.next_log_type || "IN";
	const actionLabel = logType === "OUT" ? __("Check Out") : __("Check In");

	if (!data.allow_geolocation_tracking) {
		confirm_and_submit_checkin(logType, null, null, actionLabel, page);
		return;
	}

	if (!navigator.geolocation) {
		frappe.msgprint(__("Geolocation is not supported by this browser."));
		return;
	}

	frappe.dom.freeze(__("Fetching your location..."));
	navigator.geolocation.getCurrentPosition(
		(pos) => {
			frappe.dom.unfreeze();
			confirm_and_submit_checkin(
				logType,
				pos.coords.latitude,
				pos.coords.longitude,
				actionLabel,
				page
			);
		},
		(err) => {
			frappe.dom.unfreeze();
			frappe.msgprint({
				title: __("Location Required"),
				message: __(
					"Unable to fetch your location: {0}. Please enable GPS/Location permission.",
					[err.message]
				),
				indicator: "red",
			});
		},
		{ enableHighAccuracy: true, timeout: 15000 }
	);
}

function confirm_and_submit_checkin(logType, lat, lng, actionLabel, page) {
	const mapHtml =
		lat !== null && lng !== null
			? `<div class="mb-2 text-muted small">${__("Coordinates")}: ${lat.toFixed(
					5
			  )}, ${lng.toFixed(5)}</div>
			   <iframe width="100%" height="180" style="border:0; border-radius: 8px;" src="https://maps.google.com/maps?q=${lat},${lng}&z=15&output=embed"></iframe>`
			: `<div class="text-muted">${__("Ready to record {0} now?", [actionLabel])}</div>`;

	const d = new frappe.ui.Dialog({
		title: __("Confirm {0}", [actionLabel]),
		fields: [{ fieldtype: "HTML", fieldname: "preview", options: mapHtml }],
		primary_action_label: actionLabel,
		primary_action() {
			d.disable_primary_action();
			frappe.call({
				method: "jabeen.api.ess.create_ess_checkin",
				args: { log_type: logType, latitude: lat, longitude: lng },
				callback(r) {
					d.hide();
					if (!r.exc) {
						frappe.show_alert({
							message: __("{0} recorded successfully", [actionLabel]),
							indicator: "green",
						});
						load_ess_dashboard(page);
					}
				},
			});
		},
	});
	d.show();
}

function handle_ess_push_opt_in() {
	if (!("Notification" in window)) {
		frappe.msgprint(__("Push notifications are not supported by this browser."));
		return;
	}

	const hasRelay = Boolean(frappe.boot && frappe.boot.push_relay_server_url);
	Notification.requestPermission().then((permission) => {
		if (permission !== "granted") {
			frappe.msgprint({
				title: __("Permission Denied"),
				message: __("Please allow notifications in your browser/device settings."),
				indicator: "orange",
			});
			return;
		}

		if (hasRelay) {
			frappe.confirm(
				__(
					"Browser alerts are enabled. Open HR PWA Push Settings to register this device for background lock-screen notifications?"
				),
				() => {
					window.open("/hrms/settings", "_blank");
				}
			);
		} else {
			frappe.msgprint({
				title: __("Browser Alerts Enabled"),
				message: __(
					"For background mobile push notifications, enable Push Notification Relay in Push Notification Settings on an HTTPS site."
				),
				indicator: "blue",
			});
		}
	});
}
