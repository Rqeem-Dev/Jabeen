<script setup>
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from "vue";
import { Button, Badge } from "frappe-ui";
import * as echarts from "echarts";

const props = defineProps({
	route: Array,
	query: Object,
});
const emit = defineEmits(["title", "actions"]);

const loading = ref(true);
const error = ref(null);
const data = ref(null);

// activeTab: 'overview' | 'approval_centre' | 'service' | 'type:<ServiceType>'
const activeTab = ref("overview");

const filters = ref({
	period: "this_year",
	company: "",
	providing_company: "",
});

const periodOptions = [
	{ label: "This Year", value: "this_year" },
	{ label: "This Month", value: "this_month" },
	{ label: "Last 3 Months", value: "last_3_months" },
	{ label: "All Time", value: "all_time" },
];

const trendChartEl = ref(null);
const slaChartEl = ref(null);
const flowChartEl = ref(null);
const typeChartEl = ref(null);

let trendChart = null;
let slaChart = null;
let flowChart = null;
let typeChart = null;

const selectedServiceType = computed(() => {
	if (activeTab.value.startsWith("type:")) {
		return activeTab.value.slice(5);
	}
	return null;
});

const activeCompanyTitle = computed(() => {
	if (filters.value.company) return filters.value.company.split(" ")[0];
	if (filters.value.providing_company) return filters.value.providing_company.split(" ")[0];
	return "Jabeen & Rqeem";
});

const activeTabLabel = computed(() => {
	if (activeTab.value === "overview") return "Service Overview";
	if (activeTab.value === "approval_centre") return "Approval Centre";
	if (activeTab.value === "service") return "Service Catalog & SLA";
	if (selectedServiceType.value) return `${selectedServiceType.value} Services`;
	return "Service Overview";
});

const approvalCount = computed(() => (data.value?.approval_items || []).length);

const showAnalytics = computed(
	() => activeTab.value === "overview" || Boolean(selectedServiceType.value)
);

function selectTab(tab) {
	activeTab.value = tab;
	if (tab === "overview" || tab.startsWith("type:")) {
		fetchDashboardData();
	}
}

function formatCurrency(val) {
	const num = Number(val || 0);
	const cur = data.value?.currency || "SAR";
	return `${cur} ${num.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function formatNumber(val) {
	return Number(val || 0).toLocaleString();
}

function statusTheme(status) {
	if (status === "Completed") return "green";
	if (status === "Overdue") return "red";
	if (status === "Pending") return "orange";
	return "gray";
}

function slaTheme(slaStatus) {
	if (slaStatus === "Met") return "green";
	if (slaStatus === "Within SLA") return "blue";
	if (slaStatus === "Overdue" || slaStatus === "Breached") return "red";
	return "gray";
}

function openServiceRequest(name) {
	window.frappe?.set_route("Form", "Service Request", name);
}

function openTask(name) {
	window.frappe?.set_route("Form", "Task", name);
}

function openReport(reportName) {
	window.frappe?.set_route("query-report", reportName);
}

function createNewServiceRequest() {
	window.frappe?.new_doc("Service Request");
}

async function markTaskComplete(task) {
	try {
		await window.frappe.call({
			method: "jabeen.api.internal_service.update_service_request_task",
			args: {
				task_name: task.name,
				status: "Completed",
			},
			freeze: true,
		});
		window.frappe?.show_alert({
			message: `Task ${task.name} marked Completed`,
			indicator: "green",
		});
		await fetchDashboardData();
	} catch (err) {
		window.frappe?.msgprint({
			title: "Cannot Complete Task",
			message: err?.message || "Failed to complete task.",
			indicator: "red",
		});
	}
}

async function fetchDashboardData() {
	loading.value = true;
	error.value = null;
	try {
		const res = await window.frappe.call({
			method: "jabeen.api.dashboard.get_service_dashboard_data",
			args: {
				company: filters.value.company || null,
				providing_company: filters.value.providing_company || null,
				service_type: selectedServiceType.value || null,
				period: filters.value.period,
			},
		});
		data.value = res.message;
		await nextTick();
		if (showAnalytics.value) {
			renderCharts();
		}
	} catch (err) {
		error.value = err?.message || "Failed to load Service Dashboard data.";
	} finally {
		loading.value = false;
	}
}

function initOrResize(instance, el) {
	if (!el) return null;
	if (!instance || instance.getDom() !== el) {
		instance?.dispose();
		return echarts.init(el);
	}
	instance.resize();
	return instance;
}

function renderCharts() {
	if (!data.value) return;
	const charts = data.value.charts || {};

	// 1. Monthly Trend (Bar + Line)
	trendChart = initOrResize(trendChart, trendChartEl.value);
	if (trendChart) {
		const trend = charts.monthly_trend || [];
		trendChart.setOption({
			tooltip: { trigger: "axis" },
			legend: { data: ["Requests", "Amount"], bottom: 0 },
			grid: { left: 45, right: 55, top: 20, bottom: 40 },
			xAxis: { type: "category", data: trend.map((d) => d.month) },
			yAxis: [
				{ type: "value", name: "Requests", minInterval: 1 },
				{ type: "value", name: data.value.currency || "Amount" },
			],
			series: [
				{
					name: "Requests",
					type: "bar",
					data: trend.map((d) => d.count),
					itemStyle: { color: "#111827", borderRadius: [4, 4, 0, 0] },
					barMaxWidth: 28,
				},
				{
					name: "Amount",
					type: "line",
					yAxisIndex: 1,
					smooth: true,
					data: trend.map((d) => d.amount),
					itemStyle: { color: "#10b981" },
					lineStyle: { width: 3 },
				},
			],
		});
	}

	// 2. SLA Compliance Donut
	slaChart = initOrResize(slaChart, slaChartEl.value);
	if (slaChart) {
		const slaColors = {
			Met: "#10b981",
			"Within SLA": "#3b82f6",
			Overdue: "#f59e0b",
			Breached: "#ef4444",
		};
		const slaData = (charts.sla_breakdown || []).filter((d) => d.value > 0);
		slaChart.setOption({
			tooltip: { trigger: "item", formatter: "{b}: {c} ({d}%)" },
			legend: { bottom: 0 },
			series: [
				{
					name: "SLA Status",
					type: "pie",
					radius: ["48%", "74%"],
					center: ["50%", "44%"],
					avoidLabelOverlap: true,
					itemStyle: { borderRadius: 6, borderColor: "#fff", borderWidth: 2 },
					label: { show: false },
					data: (slaData.length ? slaData : [{ name: "No Data", value: 0 }]).map((d) => ({
						...d,
						itemStyle: { color: slaColors[d.name] || "#cbd5e1" },
					})),
				},
			],
		});
	}

	// 3. Company-to-Company Service Amount
	flowChart = initOrResize(flowChart, flowChartEl.value);
	if (flowChart) {
		const flows = charts.company_flows || [];
		flowChart.setOption({
			tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
			grid: { left: 55, right: 20, top: 20, bottom: 45 },
			xAxis: { type: "category", data: flows.map((f) => f.label) },
			yAxis: { type: "value" },
			series: [
				{
					name: "Amount",
					type: "bar",
					data: flows.map((f) => f.amount),
					itemStyle: { color: "#4f46e5", borderRadius: [6, 6, 0, 0] },
					barMaxWidth: 40,
				},
			],
		});
	}

	// 4. By Service Type
	typeChart = initOrResize(typeChart, typeChartEl.value);
	if (typeChart) {
		const types = charts.by_service_type || [];
		typeChart.setOption({
			tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
			grid: { left: 100, right: 25, top: 15, bottom: 25 },
			xAxis: { type: "value" },
			yAxis: { type: "category", data: types.map((t) => t.service_type) },
			series: [
				{
					name: "Amount",
					type: "bar",
					data: types.map((t) => t.amount),
					itemStyle: { color: "#0ea5e9", borderRadius: [0, 6, 6, 0] },
					barMaxWidth: 22,
				},
			],
		});
	}
}

function handleResize() {
	trendChart?.resize();
	slaChart?.resize();
	flowChart?.resize();
	typeChart?.resize();
}

onMounted(() => {
	emit("title", "Service Dashboard");
	emit("actions", [
		{ label: "New Service Request", onClick: createNewServiceRequest },
		{ label: "Refresh", onClick: fetchDashboardData },
	]);
	window.addEventListener("resize", handleResize);
	fetchDashboardData();
});

onBeforeUnmount(() => {
	window.removeEventListener("resize", handleResize);
	trendChart?.dispose();
	slaChart?.dispose();
	flowChart?.dispose();
	typeChart?.dispose();
});
</script>

<template>
	<div class="jabeen-dashboard-wrapper">
		<!-- GITCO-Style Header + Pill Tab Bar -->
		<div class="jabeen-header-panel">
			<div class="jabeen-header-top">
				<div>
					<div class="jabeen-breadcrumb-path">
						Service Dashboard
					</div>
					<h1 class="jabeen-dashboard-title">
						{{ activeCompanyTitle }} — {{ activeTabLabel }}
					</h1>
				</div>
				<div class="flex items-center gap-2">
					<button type="button" class="jabeen-btn" @click="fetchDashboardData" :disabled="loading">
						{{ loading ? "Refreshing..." : "Refresh" }}
					</button>
					<button type="button" class="jabeen-btn jabeen-btn-primary" @click="createNewServiceRequest">
						+ New Service Request
					</button>
				</div>
			</div>

			<!-- Pill Tabs + Inline Filters -->
			<div class="flex flex-wrap items-center justify-between gap-3">
				<div class="flex flex-wrap items-center gap-2">
					<button
						type="button"
						@click="selectTab('overview')"
						class="jabeen-tab-item"
						:class="{ active: activeTab === 'overview' }"
					>
						Overview
					</button>

					<button
						v-for="st in data?.filters?.service_types || []"
						:key="st"
						type="button"
						@click="selectTab(`type:${st}`)"
						class="jabeen-tab-item inline-flex items-center gap-1.5"
						:class="{ active: activeTab === `type:${st}` }"
					>
						<span>{{ st }}</span>
						<span
							v-if="(data?.service_type_counts?.[st] || 0) > 0"
							class="text-[11px] px-1.5 rounded-full"
							:class="
								activeTab === `type:${st}`
									? 'bg-white/20 text-white'
									: 'bg-slate-200/70 text-slate-700'
							"
						>
							{{ data.service_type_counts[st] }}
						</span>
					</button>

					<button
						type="button"
						@click="selectTab('approval_centre')"
						class="jabeen-tab-item inline-flex items-center gap-1.5"
						:class="{ active: activeTab === 'approval_centre' }"
					>
						<span>Approval Centre</span>
						<span
							v-if="approvalCount > 0"
							class="inline-flex items-center justify-center min-w-[18px] h-[18px] px-1 rounded-full text-[11px] font-semibold bg-red-500 text-white"
						>
							{{ approvalCount }}
						</span>
					</button>

					<button
						type="button"
						@click="selectTab('service')"
						class="jabeen-tab-item"
						:class="{ active: activeTab === 'service' }"
					>
						Service
					</button>
				</div>

				<div class="flex flex-wrap items-center gap-2">
					<select
						v-model="filters.company"
						@change="fetchDashboardData"
						class="jabeen-select"
					>
						<option value="">Company: All</option>
						<option v-for="c in data?.filters?.companies || []" :key="c" :value="c">
							{{ c }}
						</option>
					</select>
					<select
						v-model="filters.providing_company"
						@change="fetchDashboardData"
						class="jabeen-select"
					>
						<option value="">Request To: All</option>
						<option v-for="c in data?.filters?.companies || []" :key="c" :value="c">
							{{ c }}
						</option>
					</select>
					<select
						v-model="filters.period"
						@change="fetchDashboardData"
						class="jabeen-select"
					>
						<option v-for="opt in periodOptions" :key="opt.value" :value="opt.value">
							{{ opt.label }}
						</option>
					</select>
				</div>
			</div>
		</div>

		<!-- Error State -->
		<div v-if="error" class="bg-red-50 border border-red-200 text-red-700 rounded-[10px] p-4 text-sm mb-5">
			{{ error }}
		</div>

		<!-- Alert Banner (Overview) -->
		<div
			v-if="activeTab === 'overview' && approvalCount > 0"
			class="jabeen-alert-banner mb-5"
		>
			<div class="text-xs sm:text-sm text-amber-900">
				You have <span class="font-semibold">{{ approvalCount }} service request(s)</span> pending or overdue action.
			</div>
			<button
				type="button"
				@click="selectTab('approval_centre')"
				class="jabeen-btn"
			>
				Open Approval Centre →
			</button>
		</div>

		<!-- Highlighted Open Tasks Section (Service Type Tabs) -->
		<div
			v-if="selectedServiceType"
			class="jabeen-highlight-section mb-5"
		>
			<div class="flex flex-wrap items-center justify-between gap-2 mb-3">
				<div>
					<h3 class="text-sm font-semibold text-amber-950">
						Open Tasks — {{ selectedServiceType }}
					</h3>
					<p class="text-xs text-amber-800">
						Tasks awaiting completion for {{ selectedServiceType }} Service Requests
					</p>
				</div>
				<Badge theme="orange" variant="subtle">
					{{ (data?.open_tasks || []).length }} Open
				</Badge>
			</div>

			<div v-if="(data?.open_tasks || []).length" class="bg-white rounded-[8px] border border-amber-200 overflow-x-auto">
				<table class="min-w-full divide-y divide-gray-200 text-sm">
					<thead class="bg-amber-50/60 text-xs uppercase text-gray-600">
						<tr>
							<th class="px-3.5 py-2.5 text-left font-medium">Task</th>
							<th class="px-3.5 py-2.5 text-left font-medium">Service Request</th>
							<th class="px-3.5 py-2.5 text-left font-medium">Service</th>
							<th class="px-3.5 py-2.5 text-left font-medium">Due Date</th>
							<th class="px-3.5 py-2.5 text-left font-medium">Status</th>
							<th class="px-3.5 py-2.5 text-right font-medium">Action</th>
						</tr>
					</thead>
					<tbody class="divide-y divide-gray-100 bg-white">
						<tr v-for="t in data.open_tasks" :key="t.name" class="hover:bg-amber-50/40">
							<td class="px-3.5 py-2.5 font-medium text-blue-600 whitespace-nowrap cursor-pointer" @click="openTask(t.name)">
								{{ t.name }}
							</td>
							<td class="px-3.5 py-2.5 font-medium text-blue-600 whitespace-nowrap cursor-pointer" @click="openServiceRequest(t.jabeen_service_request)">
								{{ t.jabeen_service_request }}
							</td>
							<td class="px-3.5 py-2.5 text-gray-700">{{ t.jabeen_service_item || t.subject }}</td>
							<td class="px-3.5 py-2.5 text-gray-600 whitespace-nowrap">{{ t.exp_end_date || "—" }}</td>
							<td class="px-3.5 py-2.5 whitespace-nowrap">
								<Badge theme="orange" variant="subtle">{{ t.status }}</Badge>
							</td>
							<td class="px-3.5 py-2.5 text-right whitespace-nowrap space-x-2">
								<button type="button" class="jabeen-btn" @click="openServiceRequest(t.jabeen_service_request)">
									View Request
								</button>
								<button type="button" class="jabeen-btn jabeen-btn-primary" @click="markTaskComplete(t)">
									Mark Complete
								</button>
							</td>
						</tr>
					</tbody>
				</table>
			</div>
			<div v-else class="text-xs text-amber-800 bg-white/70 rounded-[8px] border border-amber-200 px-4 py-3">
				No open tasks for {{ selectedServiceType }}.
			</div>
		</div>

		<!-- TAB 1 & DYNAMIC SERVICE TYPE TABS: Overview / Service Type Analytics -->
		<template v-if="showAnalytics">
			<!-- 5-Column KPI Grid (GITCO style) -->
			<div class="jabeen-kpi-grid">
				<div class="jabeen-kpi-card" @click="selectTab('approval_centre')">
					<div>
						<div class="jabeen-kpi-title">Total Requests</div>
						<div class="jabeen-kpi-value">
							{{ formatNumber(data?.kpis?.total_requests) }}
						</div>
						<div class="jabeen-kpi-subtext status-success">
							{{ formatNumber(data?.kpis?.completed_count) }} Completed • {{ formatNumber(data?.kpis?.pending_count) }} Pending
						</div>
					</div>
					<div class="jabeen-kpi-footer">Submitted Service Requests</div>
				</div>

				<div class="jabeen-kpi-card" @click="selectTab('service')">
					<div>
						<div class="jabeen-kpi-title">Total Service Amount</div>
						<div class="jabeen-kpi-value">
							{{ formatCurrency(data?.kpis?.total_amount) }}
						</div>
						<div class="jabeen-kpi-subtext status-info">
							Fixed: {{ formatCurrency(data?.kpis?.fixed_total) }}
						</div>
					</div>
					<div class="jabeen-kpi-footer">
						Vendor: {{ formatCurrency(data?.kpis?.vendor_cost) }}
					</div>
				</div>

				<div class="jabeen-kpi-card" @click="selectTab('service')">
					<div>
						<div class="jabeen-kpi-title">Margin Earned</div>
						<div class="jabeen-kpi-value">
							{{ formatCurrency(data?.kpis?.margin_amount) }}
						</div>
						<div class="jabeen-kpi-subtext status-primary">
							Vendor Service Margin
						</div>
					</div>
					<div class="jabeen-kpi-footer">From Vendor-Dependent Items</div>
				</div>

				<div class="jabeen-kpi-card" @click="selectTab('approval_centre')">
					<div>
						<div class="jabeen-kpi-title">Overdue Requests</div>
						<div
							class="jabeen-kpi-value"
							:style="(data?.kpis?.overdue_count || 0) > 0 ? 'color: #dc2626;' : ''"
						>
							{{ formatNumber(data?.kpis?.overdue_count) }}
						</div>
						<div
							class="jabeen-kpi-subtext"
							:class="(data?.kpis?.overdue_count || 0) > 0 ? 'status-danger' : 'status-success'"
						>
							{{ (data?.kpis?.overdue_count || 0) > 0 ? 'Past SLA Due Date' : 'All Requests On Track' }}
						</div>
					</div>
					<div class="jabeen-kpi-footer">Open Past SLA Date</div>
				</div>

				<div class="jabeen-kpi-card" @click="selectTab('service')">
					<div>
						<div class="jabeen-kpi-title">SLA Compliance</div>
						<div class="jabeen-kpi-value" style="color: #15803d;">
							{{ data?.kpis?.sla_compliance_pct ?? 0 }}%
						</div>
						<div class="jabeen-kpi-subtext status-info">
							Avg: {{ data?.kpis?.avg_resolution_days ?? 0 }} working days
						</div>
					</div>
					<div class="jabeen-kpi-footer">Met vs Evaluated SLAs</div>
				</div>
			</div>

			<!-- Charts Row 1 -->
			<div class="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-5">
				<div class="lg:col-span-2 jabeen-card p-5">
					<div class="mb-2">
						<h3 class="text-sm font-semibold text-gray-900">Monthly Service Volume &amp; Amount</h3>
						<p class="text-xs text-gray-400">Submitted requests vs total service value</p>
					</div>
					<div ref="trendChartEl" class="w-full h-72"></div>
				</div>
				<div class="jabeen-card p-5">
					<div class="mb-2">
						<h3 class="text-sm font-semibold text-gray-900">SLA Compliance Breakdown</h3>
						<p class="text-xs text-gray-400">Met, Within SLA, Overdue &amp; Breached</p>
					</div>
					<div ref="slaChartEl" class="w-full h-72"></div>
				</div>
			</div>

			<!-- Charts Row 2 -->
			<div class="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-5">
				<div class="jabeen-card p-5">
					<div class="mb-2">
						<h3 class="text-sm font-semibold text-gray-900">Intercompany Service Flow</h3>
						<p class="text-xs text-gray-400">Amount by Company → Request To</p>
					</div>
					<div ref="flowChartEl" class="w-full h-64"></div>
				</div>
				<div class="jabeen-card p-5">
					<div class="mb-2">
						<h3 class="text-sm font-semibold text-gray-900">Service Types by Amount</h3>
						<p class="text-xs text-gray-400">Distribution across Service Types</p>
					</div>
					<div ref="typeChartEl" class="w-full h-64"></div>
				</div>
			</div>

			<!-- Recent Requests Table -->
			<div class="jabeen-card overflow-hidden">
				<div class="px-5 py-3.5 border-b border-gray-200 flex items-center justify-between">
					<h3 class="text-sm font-semibold text-gray-900">Recent Service Requests</h3>
					<span class="text-xs text-gray-400">Click any row to open</span>
				</div>
				<div class="overflow-x-auto">
					<table class="min-w-full divide-y divide-gray-200 text-sm">
						<thead class="bg-gray-50 text-xs uppercase text-gray-500">
							<tr>
								<th class="px-4 py-2.5 text-left font-medium">ID</th>
								<th class="px-4 py-2.5 text-left font-medium">Company</th>
								<th class="px-4 py-2.5 text-left font-medium">Request To</th>
								<th class="px-4 py-2.5 text-left font-medium">Service Type</th>
								<th class="px-4 py-2.5 text-left font-medium">SLA Due Date</th>
								<th class="px-4 py-2.5 text-left font-medium">Status</th>
								<th class="px-4 py-2.5 text-left font-medium">SLA</th>
								<th class="px-4 py-2.5 text-right font-medium">Amount</th>
							</tr>
						</thead>
						<tbody class="divide-y divide-gray-100 bg-white">
							<tr
								v-for="row in data?.recent_requests || []"
								:key="row.name"
								@click="openServiceRequest(row.name)"
								class="hover:bg-gray-50 cursor-pointer transition-colors"
							>
								<td class="px-4 py-2.5 font-medium text-blue-600 whitespace-nowrap">{{ row.name }}</td>
								<td class="px-4 py-2.5 text-gray-700">{{ row.requesting_company }}</td>
								<td class="px-4 py-2.5 text-gray-700">{{ row.providing_company }}</td>
								<td class="px-4 py-2.5 text-gray-700">{{ row.service_type }}</td>
								<td class="px-4 py-2.5 text-gray-600 whitespace-nowrap">{{ row.sla_due_date || "—" }}</td>
								<td class="px-4 py-2.5 whitespace-nowrap">
									<Badge :theme="statusTheme(row.status)" variant="subtle">{{ row.status || "Submitted" }}</Badge>
								</td>
								<td class="px-4 py-2.5 whitespace-nowrap">
									<Badge v-if="row.sla_status" :theme="slaTheme(row.sla_status)" variant="subtle">{{ row.sla_status }}</Badge>
									<span v-else class="text-gray-400">—</span>
								</td>
								<td class="px-4 py-2.5 text-right font-medium text-gray-900 whitespace-nowrap">
									{{ formatCurrency(row.total_service_amount) }}
								</td>
							</tr>
							<tr v-if="!loading && !(data?.recent_requests || []).length">
								<td colspan="8" class="px-4 py-8 text-center text-gray-400">
									No submitted Service Requests found for the selected filters.
								</td>
							</tr>
						</tbody>
					</table>
				</div>
			</div>
		</template>

		<!-- TAB 2: Approval Centre -->
		<div v-else-if="activeTab === 'approval_centre'" class="jabeen-card overflow-hidden">
			<div class="px-5 py-4 border-b border-gray-200 flex items-center justify-between">
				<div>
					<h3 class="text-sm font-semibold text-gray-900">Approval &amp; Action Centre</h3>
					<p class="text-xs text-gray-400">Pending and Overdue Service Requests requiring completion or action</p>
				</div>
				<Badge theme="red" variant="subtle">{{ approvalCount }} Open</Badge>
			</div>
			<div class="overflow-x-auto">
				<table class="min-w-full divide-y divide-gray-200 text-sm">
					<thead class="bg-gray-50 text-xs uppercase text-gray-500">
						<tr>
							<th class="px-4 py-3 text-left font-medium">ID</th>
							<th class="px-4 py-3 text-left font-medium">Company</th>
							<th class="px-4 py-3 text-left font-medium">Request To</th>
							<th class="px-4 py-3 text-left font-medium">Service Type</th>
							<th class="px-4 py-3 text-left font-medium">Request Date</th>
							<th class="px-4 py-3 text-left font-medium">SLA Due Date</th>
							<th class="px-4 py-3 text-left font-medium">Status</th>
							<th class="px-4 py-3 text-right font-medium">Amount</th>
							<th class="px-4 py-3 text-right font-medium">Action</th>
						</tr>
					</thead>
					<tbody class="divide-y divide-gray-100 bg-white">
						<tr
							v-for="row in data?.approval_items || []"
							:key="row.name"
							class="hover:bg-gray-50 transition-colors"
						>
							<td class="px-4 py-3 font-medium text-blue-600 whitespace-nowrap">{{ row.name }}</td>
							<td class="px-4 py-3 text-gray-700">{{ row.requesting_company }}</td>
							<td class="px-4 py-3 text-gray-700">{{ row.providing_company }}</td>
							<td class="px-4 py-3 text-gray-700">{{ row.service_type }}</td>
							<td class="px-4 py-3 text-gray-600 whitespace-nowrap">{{ row.transaction_date }}</td>
							<td class="px-4 py-3 text-gray-600 whitespace-nowrap">{{ row.sla_due_date || "—" }}</td>
							<td class="px-4 py-3 whitespace-nowrap">
								<Badge :theme="statusTheme(row.status)" variant="subtle">{{ row.status }}</Badge>
							</td>
							<td class="px-4 py-3 text-right font-medium text-gray-900 whitespace-nowrap">
								{{ formatCurrency(row.total_service_amount) }}
							</td>
							<td class="px-4 py-3 text-right whitespace-nowrap">
								<Button variant="subtle" size="sm" @click="openServiceRequest(row.name)">
									Open →
								</Button>
							</td>
						</tr>
						<tr v-if="!loading && !approvalCount">
							<td colspan="9" class="px-4 py-10 text-center text-gray-400">
								No pending or overdue Service Requests. Everything is up to date!
							</td>
						</tr>
					</tbody>
				</table>
			</div>
		</div>

		<!-- TAB 3: Service Catalog & Reports -->
		<div v-else-if="activeTab === 'service'" class="space-y-5">
			<!-- Reports Section -->
			<div class="grid grid-cols-1 md:grid-cols-2 gap-4">
				<div class="jabeen-card p-5 flex items-center justify-between gap-4">
					<div>
						<div class="text-xs font-semibold uppercase tracking-wider text-gray-400">Report</div>
						<h3 class="text-base font-bold text-gray-900 mt-0.5">Service Summary</h3>
						<p class="text-xs text-gray-500 mt-1">
							Detailed breakdown of Company, Request To, Service Type, Fixed/Vendor amounts, and SLA status.
						</p>
					</div>
					<button type="button" class="jabeen-btn jabeen-btn-primary shrink-0" @click="openReport('Service Summary')">
						Open Report →
					</button>
				</div>

				<div class="jabeen-card p-5 flex items-center justify-between gap-4">
					<div>
						<div class="text-xs font-semibold uppercase tracking-wider text-gray-400">Report</div>
						<h3 class="text-base font-bold text-gray-900 mt-0.5">SLA Compliance Report</h3>
						<p class="text-xs text-gray-500 mt-1">
							SLA Met, Overdue, Breached counts, Compliance %, and Average Resolution Days by Company &amp; Service Type.
						</p>
					</div>
					<button type="button" class="jabeen-btn jabeen-btn-primary shrink-0" @click="openReport('SLA Compliance Report')">
						Open Report →
					</button>
				</div>
			</div>

			<div class="jabeen-card overflow-hidden">
			<div class="px-5 py-4 border-b border-gray-200 flex items-center justify-between">
				<div>
					<h3 class="text-sm font-semibold text-gray-900">Service Performance Breakdown</h3>
					<p class="text-xs text-gray-400">Item-level volume, fixed vs vendor cost, margin, and SLA compliance</p>
				</div>
			</div>
			<div class="overflow-x-auto">
				<table class="min-w-full divide-y divide-gray-200 text-sm">
					<thead class="bg-gray-50 text-xs uppercase text-gray-500">
						<tr>
							<th class="px-4 py-3 text-left font-medium">Service Item</th>
							<th class="px-4 py-3 text-left font-medium">Service Type</th>
							<th class="px-4 py-3 text-right font-medium">Requests</th>
							<th class="px-4 py-3 text-right font-medium">Qty</th>
							<th class="px-4 py-3 text-right font-medium">Fixed Amount</th>
							<th class="px-4 py-3 text-right font-medium">Vendor Cost</th>
							<th class="px-4 py-3 text-right font-medium">Margin</th>
							<th class="px-4 py-3 text-right font-medium">Total Amount</th>
							<th class="px-4 py-3 text-center font-medium">SLA (Met / Breached)</th>
						</tr>
					</thead>
					<tbody class="divide-y divide-gray-100 bg-white">
						<tr
							v-for="item in data?.service_items_breakdown || []"
							:key="`${item.service_type}-${item.item_code}`"
							class="hover:bg-gray-50 transition-colors"
						>
							<td class="px-4 py-3 font-medium text-gray-900">{{ item.item_name }}</td>
							<td class="px-4 py-3 text-gray-600">{{ item.service_type }}</td>
							<td class="px-4 py-3 text-right text-gray-700">{{ formatNumber(item.request_count) }}</td>
							<td class="px-4 py-3 text-right text-gray-700">{{ formatNumber(item.total_qty) }}</td>
							<td class="px-4 py-3 text-right text-gray-700 whitespace-nowrap">{{ formatCurrency(item.fixed_amount) }}</td>
							<td class="px-4 py-3 text-right text-gray-700 whitespace-nowrap">{{ formatCurrency(item.vendor_cost) }}</td>
							<td class="px-4 py-3 text-right text-gray-700 whitespace-nowrap">{{ formatCurrency(item.margin_amount) }}</td>
							<td class="px-4 py-3 text-right font-semibold text-gray-900 whitespace-nowrap">{{ formatCurrency(item.total_amount) }}</td>
							<td class="px-4 py-3 text-center whitespace-nowrap">
								<span class="text-emerald-600 font-medium">{{ item.met_count }}</span>
								<span class="text-gray-400 mx-1">/</span>
								<span :class="item.breached_count > 0 ? 'text-red-600 font-medium' : 'text-gray-500'">{{ item.breached_count }}</span>
							</td>
						</tr>
						<tr v-if="!loading && !(data?.service_items_breakdown || []).length">
							<td colspan="9" class="px-4 py-10 text-center text-gray-400">
								No Service Item activity found for the selected period.
							</td>
						</tr>
					</tbody>
				</table>
			</div>
			</div>
		</div>
	</div>
</template>

<style scoped>
.jabeen-dashboard-wrapper {
	padding: 16px 24px 40px 24px;
	color: var(--text-color, #1f2937);
	background-color: var(--bg-color, #f8fafc);
	height: 100%;
	overflow-y: auto;
	box-sizing: border-box;
}

.jabeen-header-panel {
	background: var(--card-bg, #ffffff);
	border: 1px solid var(--border-color, #e2e8f0);
	border-radius: 10px;
	padding: 16px 20px;
	margin-bottom: 20px;
	box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
}

.jabeen-header-top {
	display: flex;
	justify-content: space-between;
	align-items: center;
	flex-wrap: wrap;
	gap: 12px;
	margin-bottom: 14px;
	border-bottom: 1px solid var(--border-color, #edf2f7);
	padding-bottom: 12px;
}

.jabeen-breadcrumb-path {
	font-size: 11px;
	text-transform: uppercase;
	letter-spacing: 0.05em;
	color: var(--text-muted, #64748b);
	font-weight: 600;
}

.jabeen-dashboard-title {
	font-size: 20px;
	font-weight: 700;
	color: var(--text-color, #0f172a);
	margin: 2px 0 0 0;
}

.jabeen-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	font-size: 12px;
	font-weight: 600;
	padding: 6px 14px;
	border-radius: 6px;
	border: 1px solid var(--border-color, #cbd5e1);
	background: var(--card-bg, #ffffff);
	color: var(--text-color, #334155);
	cursor: pointer;
	transition: all 0.15s ease;
}

.jabeen-btn:hover {
	background: var(--bg-color, #f1f5f9);
	border-color: #94a3b8;
}

.jabeen-btn-primary {
	background: var(--primary, #171717);
	color: #ffffff;
	border-color: var(--primary, #171717);
}

.jabeen-btn-primary:hover {
	opacity: 0.92;
	background: var(--primary, #171717);
	border-color: var(--primary, #171717);
	color: #ffffff;
}

.jabeen-select {
	padding: 6px 10px;
	font-size: 12px;
	border-radius: 6px;
	border: 1px solid var(--border-color, #cbd5e1);
	background-color: var(--card-bg, #ffffff);
	color: var(--text-color, #1e293b);
	font-weight: 500;
	outline: none;
	cursor: pointer;
	transition: all 0.15s ease;
}

.jabeen-select:focus {
	border-color: var(--primary, #171717);
	box-shadow: 0 0 0 2px rgba(23, 23, 23, 0.12);
}

.jabeen-tab-item {
	padding: 7px 16px;
	font-size: 13px;
	font-weight: 600;
	border-radius: 6px;
	background: var(--bg-color, #f1f5f9);
	color: var(--text-muted, #475569);
	cursor: pointer;
	border: 1px solid transparent;
	transition: all 0.2s ease;
	user-select: none;
}

.jabeen-tab-item:hover {
	color: var(--text-color, #0f172a);
	background: #e2e8f0;
}

.jabeen-tab-item.active {
	background: var(--primary, #171717);
	color: #ffffff;
	border-color: var(--primary, #171717);
	box-shadow: 0 1px 3px rgba(0, 0, 0, 0.18);
}

.jabeen-alert-banner {
	background: #fefce8;
	border: 1px solid #fde68a;
	border-radius: 10px;
	padding: 12px 16px;
	display: flex;
	flex-wrap: wrap;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
}

.jabeen-highlight-section {
	background: #fffbeb;
	border: 1px solid #fde68a;
	border-radius: 10px;
	padding: 16px 18px;
	box-shadow: 0 1px 3px rgba(0, 0, 0, 0.03);
}

.jabeen-kpi-grid {
	display: grid;
	grid-template-columns: repeat(5, 1fr);
	gap: 14px;
	margin-bottom: 20px;
}

@media (max-width: 1280px) {
	.jabeen-kpi-grid {
		grid-template-columns: repeat(3, 1fr);
	}
}

@media (max-width: 860px) {
	.jabeen-kpi-grid {
		grid-template-columns: repeat(2, 1fr);
	}
}

@media (max-width: 560px) {
	.jabeen-kpi-grid {
		grid-template-columns: 1fr;
	}
}

.jabeen-kpi-card {
	background: var(--card-bg, #ffffff);
	border: 1px solid var(--border-color, #e2e8f0);
	border-radius: 10px;
	padding: 16px 14px;
	box-shadow: 0 1px 3px rgba(0, 0, 0, 0.03);
	display: flex;
	flex-direction: column;
	justify-content: space-between;
	min-height: 126px;
	transition: transform 0.15s ease, box-shadow 0.15s ease, border-color 0.15s ease;
	cursor: pointer;
}

.jabeen-kpi-card:hover {
	transform: translateY(-2px);
	box-shadow: 0 6px 12px rgba(0, 0, 0, 0.06);
	border-color: #cbd5e1;
}

.jabeen-kpi-title {
	font-size: 13px;
	font-weight: 600;
	color: var(--text-color, #334155);
	margin-bottom: 6px;
}

.jabeen-kpi-value {
	font-size: 22px;
	font-weight: 700;
	color: var(--text-color, #0f172a);
	letter-spacing: -0.02em;
	line-height: 1.2;
	margin-bottom: 6px;
}

.jabeen-kpi-subtext {
	font-size: 11.5px;
	font-weight: 600;
	margin-bottom: 8px;
}

.jabeen-kpi-subtext.status-success { color: #15803d; }
.jabeen-kpi-subtext.status-warning { color: #b45309; }
.jabeen-kpi-subtext.status-danger  { color: #b91c1c; }
.jabeen-kpi-subtext.status-info    { color: #0369a1; }
.jabeen-kpi-subtext.status-primary { color: #4338ca; }

.jabeen-kpi-footer {
	border-top: 1px solid var(--border-color, #f1f5f9);
	padding-top: 6px;
	font-size: 10px;
	color: var(--text-muted, #94a3b8);
	line-height: 1.3;
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}

.jabeen-card {
	background: var(--card-bg, #ffffff);
	border: 1px solid var(--border-color, #e2e8f0);
	border-radius: 10px;
	box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
}
</style>
