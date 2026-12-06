// Service Request client script

frappe.ui.form.on("Service Request", {
	setup(frm) {
		frm.set_query("service_type", () => {
			if (!frm.doc.requesting_company) {
				return { filters: { name: ["in", []] } };
			}
			return {
				query: "jabeen.api.internal_service.get_allowed_service_types",
				filters: {
					company: frm.doc.requesting_company,
				},
			};
		});

		frm.set_query("item_code", "items", (doc) => {
			if (!doc.service_type) {
				return { filters: { name: ["in", []] } };
			}
			return {
				query: "jabeen.api.internal_service.get_service_items",
				filters: {
					service_type: doc.service_type,
				},
			};
		});
	},

	refresh(frm) {
		if (frm.is_new() && !frm.doc.requesting_company) {
			const default_company = frappe.defaults.get_user_default("Company");
			if (default_company) {
				frm.set_value("requesting_company", default_company);
			}
		}
		set_status_indicator(frm);
		render_service_request_tasks(frm);
	},

	requesting_company(frm) {
		frm.set_value("service_type", null);
		frm.set_value("providing_company", null);
	},

	service_type(frm) {
		if ((frm.doc.items || []).length && frm.doc.items[0].item_code) {
			frm.clear_table("items");
			frm.refresh_field("items");
			recalculate_header_total(frm);
		}
		fetch_providing_company(frm);
	},

	schedule_date(frm) {
		(frm.doc.items || []).forEach((row) => {
			if (!row.__manual_schedule_date) {
				frappe.model.set_value(row.doctype, row.name, "schedule_date", frm.doc.schedule_date);
			}
		});
	},
});

frappe.ui.form.on("Service Request Item", {
	items_add(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (frm.doc.schedule_date && !row.schedule_date) {
			frappe.model.set_value(cdt, cdn, "schedule_date", frm.doc.schedule_date);
		}
	},

	items_remove(frm) {
		recalculate_header_total(frm);
	},

	schedule_date(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.schedule_date && row.schedule_date !== frm.doc.schedule_date) {
			row.__manual_schedule_date = true;
		}
	},

	qty(frm, cdt, cdn) {
		recalculate_row_amount(frm, cdt, cdn);
	},

	rate(frm, cdt, cdn) {
		recalculate_row_amount(frm, cdt, cdn);
	},

	item_code(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (frm.doc.schedule_date && !row.schedule_date) {
			frappe.model.set_value(cdt, cdn, "schedule_date", frm.doc.schedule_date);
		}
		if (!row.item_code || !frm.doc.service_type) {
			return;
		}
		frappe.call({
			method: "jabeen.api.internal_service.get_service_item_details",
			args: {
				service_type: frm.doc.service_type,
				item_code: row.item_code,
			},
			callback(r) {
				if (!r.message) return;
				frappe.model.set_value(cdt, cdn, "department", r.message.department || null);
				frappe.model.set_value(cdt, cdn, "assigned_to", r.message.assignee || null);
				frappe.model.set_value(cdt, cdn, "sla_duration", r.message.sla_duration || 0);
				frappe.model.set_value(
					cdt,
					cdn,
					"sla_calculation_type",
					r.message.sla_calculation_type || "Working Days"
				);
				frappe.model.set_value(cdt, cdn, "rate", r.message.rate || 0).then(() => {
					recalculate_row_amount(frm, cdt, cdn);
				});
				frappe.model.set_value(cdt, cdn, "margin_percentage", r.message.margin_percentage || 0);
			},
		});
	},
});

function set_status_indicator(frm) {
	if (frm.doc.status === "Completed" || frm.doc.completed_on) {
		frm.page.set_indicator(__("Completed"), "green");
	} else if (frm.doc.status === "Overdue") {
		frm.page.set_indicator(__("Overdue"), "red");
	} else if (frm.doc.status === "Pending") {
		frm.page.set_indicator(__("Pending"), "orange");
	} else if (frm.doc.status === "Cancelled" || frm.doc.docstatus === 2) {
		frm.page.set_indicator(__("Cancelled"), "red");
	}
}

function render_service_request_tasks(frm) {
	const wrapper = frm.fields_dict.tasks_html && frm.fields_dict.tasks_html.$wrapper;
	if (!wrapper) return;

	if (frm.is_new() || frm.doc.docstatus !== 1) {
		wrapper.html(`<p class="text-muted">${__("Submit the Service Request to generate Tasks.")}</p>`);
		return;
	}

	frappe.call({
		method: "jabeen.api.internal_service.get_service_request_tasks",
		args: { service_request: frm.doc.name },
		callback(r) {
			const tasks = r.message || [];
			if (!tasks.length) {
				wrapper.html(`<p class="text-muted">${__("No Tasks found for this Service Request.")}</p>`);
				return;
			}

			const statusOptions = ["Open", "Working", "Pending Review", "Overdue", "Completed"];
			const badgeClass = (status) => {
				if (status === "Completed") return "green";
				if (status === "Overdue") return "red";
				if (status === "Working" || status === "Pending Review") return "blue";
				return "orange";
			};

			const rowsHtml = tasks
				.map((t) => {
					const dueDate = t.exp_end_date
						? frappe.datetime.str_to_user(String(t.exp_end_date).split(" ")[0])
						: "";
					const purchaseBtn =
						t.jabeen_is_vendor_dependent && t.status !== "Completed"
							? `<button class="btn btn-xs btn-default jabeen-pr-btn mr-1" data-task="${frappe.utils.escape_html(t.name)}">${__("Purchase Request")}</button>`
							: "";
					const updateLabel = __("Update");
					const statusMenuItems = statusOptions
						.map(
							(opt) =>
								`<a class="dropdown-item jabeen-status-opt" href="#" data-task="${frappe.utils.escape_html(t.name)}" data-status="${opt}">${__(opt)}</a>`
						)
						.join("");
					const avatarsHtml = (t.assignees || [])
						.map((u) => frappe.avatar(u, "avatar-small"))
						.join("");
					return `
						<tr>
							<td style="white-space: nowrap;"><a href="/desk/task/${encodeURIComponent(t.name)}">${frappe.utils.escape_html(t.name)}</a></td>
							<td>${frappe.utils.escape_html(t.service_name || t.jabeen_service_item || "")}</td>
							<td>${frappe.utils.escape_html(t.jabeen_service_type || "")}</td>
							<td style="white-space: nowrap;">${dueDate}</td>
							<td>
								<div class="dropdown d-inline-block">
									<span class="indicator-pill ${badgeClass(t.status)} dropdown-toggle" data-toggle="dropdown" style="cursor: pointer;" title="${__("Click to change status")}">
										<span>${frappe.utils.escape_html(t.status)}</span>
									</span>
									<div class="dropdown-menu">${statusMenuItems}</div>
								</div>
							</td>
							<td>
								<div class="d-flex align-items-center" style="gap: 4px;">
									<div class="avatar-group overlap">${avatarsHtml}</div>
									<button class="btn btn-xs btn-default jabeen-assign-btn" data-task="${frappe.utils.escape_html(t.name)}" title="${__("Assign User")}" style="border-radius: 50%; width: 24px; height: 24px; padding: 0; line-height: 22px;">+</button>
								</div>
							</td>
							<td class="text-right" style="white-space: nowrap;">
								${purchaseBtn}
								<button class="btn btn-xs btn-primary jabeen-task-btn" data-task="${frappe.utils.escape_html(t.name)}">${updateLabel}</button>
							</td>
						</tr>
					`;
				})
				.join("");

			wrapper.html(`
				<div class="table-responsive" style="overflow: visible; margin-top: -12px;">
					<table class="table table-bordered table-hover mb-0">
						<thead>
							<tr>
								<th>${__("ID")}</th>
								<th>${__("Service")}</th>
								<th>${__("Service Type")}</th>
								<th>${__("Due Date")}</th>
								<th>${__("Status")}</th>
								<th>${__("Assignee")}</th>
								<th class="text-right">${__("Action")}</th>
							</tr>
						</thead>
						<tbody>${rowsHtml}</tbody>
					</table>
				</div>
			`);

			const taskByName = {};
			tasks.forEach((t) => {
				taskByName[t.name] = t;
			});

			wrapper.find(".jabeen-assign-btn").on("click", function () {
				const taskName = $(this).data("task");
				open_assign_task_dialog(frm, taskName);
			});

			wrapper.find(".jabeen-status-opt").on("click", function (e) {
				e.preventDefault();
				const taskName = $(this).data("task");
				const newStatus = $(this).data("status");
				const task = taskByName[taskName];
				if (!task || task.status === newStatus) return;
				frappe.call({
					method: "jabeen.api.internal_service.update_service_request_task",
					args: {
						task_name: taskName,
						status: newStatus,
					},
					freeze: true,
					callback(res) {
						if (res.message) {
							frappe.show_alert({
								message: __("Task {0} updated to {1}", [res.message.name, res.message.status]),
								indicator: "green",
							});
							frm.reload_doc();
						}
					},
				});
			});

			wrapper.find(".jabeen-task-btn").on("click", function () {
				const taskName = $(this).data("task");
				open_task_update_dialog(frm, taskByName[taskName]);
			});

			wrapper.find(".jabeen-pr-btn").on("click", function () {
				const taskName = $(this).data("task");
				frappe.model.open_mapped_doc({
					method: "jabeen.api.internal_service.create_purchase_material_request",
					args: { task_name: taskName },
					source_name: taskName,
				});
			});
		},
	});
}

function open_assign_task_dialog(frm, taskName) {
	const dialog = new frappe.ui.Dialog({
		title: __("Assign User to {0}", [taskName]),
		fields: [
			{
				fieldname: "assign_to",
				label: __("User"),
				fieldtype: "Link",
				options: "User",
				reqd: 1,
				get_query: () => ({ filters: { enabled: 1 } }),
			},
		],
		primary_action_label: __("Assign"),
		primary_action(values) {
			frappe.call({
				method: "jabeen.api.internal_service.assign_service_request_task",
				args: {
					task_name: taskName,
					assign_to: values.assign_to,
				},
				freeze: true,
				callback(r) {
					if (r.message) {
						dialog.hide();
						frappe.show_alert({
							message: __("Assigned {0} to {1}", [r.message.assigned_to, r.message.name]),
							indicator: "green",
						});
						render_service_request_tasks(frm);
					}
				},
			});
		},
	});
	dialog.show();
}

function open_task_update_dialog(frm, task) {
	if (!task) return;
	const defaultStatus = ["Open", "Working", "Pending Review", "Overdue"].includes(task.status)
		? "Completed"
		: task.status;

	const dialog = new frappe.ui.Dialog({
		title: __("Update Task: {0}", [task.name]),
		fields: [
			{
				fieldname: "status",
				label: __("Status"),
				fieldtype: "Select",
				options: "Open\nWorking\nPending Review\nCompleted",
				default: defaultStatus,
				reqd: 1,
			},
			{
				fieldname: "exp_end_date",
				label: __("Due Date"),
				fieldtype: "Date",
				default: task.exp_end_date,
			},
			{
				fieldname: "completion_details",
				label: __("Service Completion Details"),
				fieldtype: "Text Editor",
				default: task.jabeen_completion_details || "",
			},
		],
		primary_action_label: __("Save"),
		primary_action(values) {
			frappe.call({
				method: "jabeen.api.internal_service.update_service_request_task",
				args: {
					task_name: task.name,
					status: values.status,
					completion_details: values.completion_details,
					exp_end_date: values.exp_end_date,
				},
				freeze: true,
				callback(r) {
					if (r.message) {
						dialog.hide();
						frappe.show_alert({
							message: __("Task {0} updated to {1}", [r.message.name, r.message.status]),
							indicator: "green",
						});
						frm.reload_doc();
					}
				},
			});
		},
		secondary_action_label: __("Edit Full Form"),
		secondary_action() {
			dialog.hide();
			frappe.set_route("Form", "Task", task.name);
		},
	});
	dialog.show();
}

function recalculate_row_amount(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	let amount = 0;
	if (flt(row.rate) > 0) {
		amount = flt(row.qty) * flt(row.rate);
	} else {
		amount = flt(row.vendor_cost) + flt(row.margin_amount);
	}
	frappe.model.set_value(cdt, cdn, "total_amount", flt(amount, 2)).then(() => {
		recalculate_header_total(frm);
	});
}

function recalculate_header_total(frm) {
	let total = 0;
	(frm.doc.items || []).forEach((row) => {
		total += flt(row.total_amount);
	});
	frm.set_value("total_service_amount", flt(total, 2));
}

function fetch_providing_company(frm) {
	if (!frm.doc.requesting_company || !frm.doc.service_type) {
		frm.set_value("providing_company", null);
		return;
	}
	frappe.call({
		method: "jabeen.api.internal_service.get_service_type_details",
		args: {
			company: frm.doc.requesting_company,
			service_type: frm.doc.service_type,
		},
		callback(r) {
			if (r.message && r.message.providing_company) {
				frm.set_value("providing_company", r.message.providing_company);
			} else {
				frm.set_value("providing_company", null);
				frappe.msgprint({
					title: __("Service Type Not Mapped"),
					message: __(
						"Service Type {0} is not mapped for Company {1} in SLA Settings.",
						[frm.doc.service_type, frm.doc.requesting_company]
					),
					indicator: "orange",
				});
			}
		},
	});
}
