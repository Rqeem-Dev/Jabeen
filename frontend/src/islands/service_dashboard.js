import { mountVueIsland } from "@framework/ui/island";
import ServiceDashboard from "./ServiceDashboard.vue";

export const mount = (el, context) =>
	mountVueIsland(el, { ...context, component: ServiceDashboard });
