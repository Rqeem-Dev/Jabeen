import { buildIslands } from "@framework/ui/vite/island";

await buildIslands({
	app: "jabeen",
	root: import.meta.dirname,
	entries: {
		"jabeen.service_dashboard": "src/islands/service_dashboard.js",
	},
	production: process.argv.includes("--production"),
	watch: process.argv.includes("--watch"),
});
