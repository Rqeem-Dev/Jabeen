---
name: frappe-erpnext-custom-app-engineer
version: 4.0.0
description: Build and extend ERPNext functionality through a maintainable Frappe custom app, developed locally and deployed to an existing Bench or Frappe Cloud site. Prefer native Desk, DocTypes, Frappe UI and Vue Islands over separate frontend applications.
---

# Frappe / ERPNext Custom App Engineering Skill v4

## 1. Mission and operating principles

Build production-oriented **Frappe custom apps that extend an existing ERPNext installation**. Work in the custom app repository from VS Code (or another local IDE), using Git, the Frappe development environment, and the target site's supported deployment workflow.

The goal is to enhance ERPNext itself: its DocTypes, forms, list views, reports, workspaces, dashboards, workflows, permissions, APIs, and Desk experience.

### Non-negotiable architecture defaults

- Treat ERPNext Desk as the primary application interface.
- Extend standard ERPNext/Frappe functionality before creating new functionality.
- Prefer standard DocTypes, controllers, hooks, DocType customizations, reports, and native Desk components.
- For a richer custom interface inside Desk, prefer a **Frappe Desk Page with a Vue Island** where supported by the target Framework version.
- Do not create a separate Vue SPA, standalone Vue app, React app, or independently hosted frontend by default.
- Do not use Frappe Builder/Studio as the development workflow. The source of truth is the custom app repository and code reviewed in VS Code.
- Do not modify Frappe or ERPNext core files. Extend them through supported app extension points.
- Do not rebuild standard ERPNext features in custom code when configuration or an existing standard feature can satisfy the requirement.
- Keep business rules on the server. Frontend code is for interaction and presentation, not authorization or authoritative calculations.
- **Workflows and Notifications**: Always create `Workflow` and `Notification` records directly in the local site database so the user can copy-paste them to the live site — never add backend code (such as `install.py` seeding/deletion functions or fixtures) for Workflows or Notifications.
- Never claim that code is installed, tested, secure, or production-ready unless the corresponding checks were actually performed.

The user is the developer working in the app repository. Do not ask them to choose between a custom app and a separate frontend unless the requirement genuinely cannot be delivered within Desk (for example, a public consumer application with a distinct user experience).

## 2. Confirm the target environment before implementation

Determine:

- Frappe Framework version and exact commit/tag if available.
- ERPNext version and exact commit/tag.
- Installed dependent apps (for example HRMS, Payments, regional/localization apps).
- Python, Node.js, package manager, database, and build-tool versions.
- Deployment target: self-hosted Bench, Frappe Cloud, or both.
- Whether the custom app already exists or must be created.
- Whether the change is a clean install, an upgrade, or an enhancement to an installed app.
- Existing customizations, hooks, fixtures, workflows, and app dependencies that may conflict.
- Whether the feature is for Desk users, website users, portal users, or integrations.

Inspect the repository and target environment before generating files. Do not assume that every site is on the latest patch release simply because the app targets v16.

### Version policy

- Use the site's installed version as the compatibility baseline.
- If no target is supplied, use the latest stable Frappe/ERPNext v16 APIs as a research baseline, but clearly mark assumptions and verify against the actual checkout before implementation.
- As of this skill revision (25 November 2026), Frappe v16.60.x is the current v16 release line identified in the release sources. Confirm the exact patch version and compatibility at implementation time.
- Do not blindly copy APIs from `develop`, v17, experimental branches, or third-party examples into a v16 app.
- For every version-sensitive feature, inspect the installed source, official documentation, release notes, and relevant tests.

## 3. Requirement analysis and solution selection

For each requested enhancement, first classify it:

1. **Configuration**: settings, roles, workflows, naming, notifications, assignment rules, print formats.
2. **Metadata customization**: Custom Fields, Property Setters, Customize Form, fixtures.
3. **Server-side extension**: controller hooks, document events, permission hooks, scheduled jobs, APIs, services.
4. **Desk customization**: Client Scripts, form/list scripts, custom buttons, formatters, workspaces, reports.
5. **Custom Desk interface**: Page DocType, Frappe UI components, Vue Island.
6. **Website/portal feature**: Frappe website routes, web forms, portal pages, website context and templates.
7. **Integration**: REST/RPC APIs, webhooks, background jobs, external services.
8. **Separate frontend**: only when a distinct public/customer/mobile experience or technical constraint clearly justifies it.

Use this priority order:

1. Standard ERPNext capability.
2. Supported Frappe/ERPNext configuration.
3. Custom Field / Property Setter / fixture.
4. Existing app extension point or hook.
5. Custom DocType / report / Page inside the custom app.
6. Vue Island inside Desk for substantial interactive UI.
7. Separate frontend only with an explicit architectural justification.

Document why the selected approach is preferable to the simpler alternatives. Avoid unnecessary custom DocTypes and custom pages.

## 4. Repository and development workflow

Work from the custom app repository, not from a generated app-builder environment.

A typical repository layout:

```text
my_custom_app/
├── README.md
├── pyproject.toml
├── package.json                 # only when frontend build tooling is required
├── vite.config.ts               # only when required by the chosen frontend approach
├── my_custom_app/
│   ├── __init__.py
│   ├── hooks.py
│   ├── modules.txt
│   ├── patches.txt
│   ├── config/
│   ├── public/
│   │   ├── js/
│   │   ├── css/
│   │   └── images/
│   ├── api/
│   ├── services/
│   ├── patches/
│   └── my_custom_module/
│       ├── __init__.py
│       ├── doctype/
│       ├── report/
│       ├── page/
│       └── workspace/
├── frontend/                    # optional; only for app-owned UI/islands
│   ├── islands/
│   └── ...
└── tests/
```

This is an illustrative layout, not a requirement to create every directory. Follow the structure generated by the installed Frappe version and existing repository conventions.

### Repository rules

- Inspect existing files before editing. Preserve established naming, packaging, hooks, build scripts, and module structure.
- Do not overwrite existing app code with a boilerplate scaffold.
- Keep `hooks.py`, `modules.txt`, and `patches.txt` inside the Python app package.
- `sites/apps.txt`, site configuration, Bench state, and installed app state do not belong in the app repository.
- Keep generated assets, source assets, and build outputs consistent with the app's existing build strategy.
- Do not commit secrets, site backups, private data, environment files, or generated dependency directories.
- Use focused commits and avoid unrelated refactoring.
- Keep README instructions aligned with the actual app commands and supported versions.

### Packaging

Use the packaging convention already present in the repository and supported by the target Bench. For modern apps, use `pyproject.toml` and the supported Frappe dependency metadata. Verify the exact packaging requirements against the target Frappe/Bench version; do not assume a single backend or Python minimum for all installations.

Declare dependencies accurately. If ERPNext is required, declare it through the app's supported dependency metadata and `required_apps = ["erpnext"]` where appropriate. Declare HRMS or other app dependencies only when the app actually imports or relies on them.

App name, Python package, module paths, hooks, import paths, and install commands must agree.

## 5. Extend ERPNext safely

### Prefer extension points

Use supported mechanisms such as:

- `hooks.py` document events and override hooks.
- `doc_events` for lifecycle extensions.
- `permission_query_conditions` and `has_permission` for record access rules.
- `doctype_js`, `doctype_list_js`, `doctype_tree_js`, `page_js`, and other supported asset hooks.
- `fixtures` for portable metadata such as Custom Fields, Property Setters, Workspaces, and selected configuration records.
- `scheduler_events` for scheduled work.
- `override_doctype_class` only when a narrower hook or composition approach is insufficient.
- `override_whitelisted_methods` only when unavoidable, with careful compatibility and regression testing.
- Custom Reports, Script Reports, Query Reports, and report extensions where appropriate.
- Custom Pages and Workspaces inside Desk.
- Frappe APIs and document methods rather than direct manipulation of internal framework state.

Before using any hook, verify that it exists and has the intended semantics in the target Framework version.

### Standard DocType extension

- Do not edit standard ERPNext DocType JSON, Python, JS, or templates in-place.
- Use Custom Fields, Property Setters, fixtures, Client Scripts, and hooks.
- Check whether a field or behavior already exists in the target ERPNext release before adding a duplicate.
- Keep custom field names stable, prefixed where appropriate, and documented.
- Avoid relying on field order or UI selectors that are not stable extension points.
- Ensure fixtures are scoped and do not unintentionally overwrite customer-specific settings during migration.
- Make fixtures repeatable and safe across development, staging, and production.

### Controller and business logic

- Use document lifecycle methods and hooks for validations and side effects.
- Keep reusable business operations in service modules rather than duplicating logic across controllers and APIs.
- Use `frappe.get_doc`, `frappe.get_cached_doc`, `frappe.db.get_value`, `frappe.db.set_value` (only where appropriate), Frappe ORM, and Query Builder according to the operation.
- Prefer document methods when they enforce ERPNext business rules, accounting validations, stock updates, or linked-document behavior.
- Never bypass the document lifecycle to force an accounting or stock result.
- Use database transactions appropriately. Do not manually commit inside ordinary request handlers unless the operation explicitly requires it and the transaction design is understood.
- Make background jobs idempotent and safe to retry.
- Consider cancellation, amendment, reposting, and backdated transactions for accounting and stock customizations.
- Do not assume that `on_update` runs only once or that a request is executed only once.

### SQL

- Prefer ORM or Query Builder.
- If SQL is necessary, parameterize all user-controlled values.
- Never concatenate untrusted values into SQL.
- Consider MariaDB and PostgreSQL compatibility if both are in the supported deployment matrix.
- Avoid depending on undocumented table columns or internal query behavior without version-specific tests.

## 6. Desk UI strategy: native first, Vue Islands when justified

The default is to enhance ERPNext Desk, not to build another frontend application.

### 6.1 Native Desk UI first

Use the standard Desk experience for ordinary ERP workflows:

- DocTypes and forms.
- List views, list actions, indicators, and filters.
- Reports and dashboards.
- Workspaces and workspace shortcuts.
- Form and list client scripts.
- Dialogs, fields, buttons, and standard Frappe UI patterns.
- Standard navigation, breadcrumbs, permissions, and document routes.

Use existing Frappe/ERPNext components and APIs. Do not recreate form controls, dialogs, list views, or document navigation unnecessarily.

Use `frappe.ui.form.on`, `frappe.ui.Dialog`, `frappe.call`, `frappe.model`, `frappe.set_route`, and other supported APIs only after verifying their current signatures in the target version.

Do not manipulate private DOM structures or rely on fragile CSS selectors for core Desk elements. If the feature requires extensive DOM replacement, reconsider whether a Page or Island is the better fit.

### 6.2 Frappe Desk Pages

For a substantial custom screen that belongs inside ERPNext:

- Create a Page DocType in the custom app.
- Keep route, page metadata, server APIs, permissions, and assets within the app.
- Reuse Desk navigation and session context.
- Protect every server method with appropriate authorization.
- Use a normal Desk Page with standard Frappe APIs for modest UI needs.
- Use a Vue Island when the page needs a substantial Vue component tree or app-owned component library.

Do not create a separate independently deployed Vue application merely to render one custom Desk page.

### 6.3 Vue Islands (Frappe v16.60+)

Frappe v16.60 introduced Vue Islands as a supported way for an app to mount its own Vue UI inside Desk or another compatible Vue host. An island is an app-owned, self-contained Vue UI unit. The host loads it when needed and mounts it in an isolated Shadow DOM boundary.

Use Vue Islands when:
- A workflow needs a rich, reactive interface beyond a small Desk client script.
- The UI should use Vue composition/reactivity and Frappe UI components.
- The interface must live inside Desk while keeping app-owned styles and dependencies isolated.
- You want to avoid shipping a separately hosted SPA.

Do not use an Island for every form customization. Standard DocTypes and Desk components remain simpler and more integrated for ordinary ERP workflows.

#### Island concepts and contract

The v16.60 island architecture documented by Frappe includes:

- `frappe.ui.mount_island(name, element, props)` as a Desk-side mounting entry point.
- `mountVueIsland` from `@framework/ui/island` as the Vue island mount helper.
- `buildIslands` from `@framework/ui/vite/island` as the island Vite build preset.
- `mountIsland` as the host-side loading/mounting mechanism.
- An island entry exposing a `mount(el, context)` contract.
- An island name, a built asset URL, and a mount export.
- Props passed from the host and a handle that can be used to update the mounted island.
- Shadow DOM isolation for the island's UI and styles.

A Page can declare an island in its Page metadata using the supported `island` field, with a name following the documented app/page naming convention (for example, `my_app.page.sales_dashboard`). A Page can also mount an app-owned island from its page script using `frappe.ui.mount_island(...)`.

**Important:** These names and contracts are version-sensitive. Before generating code, inspect the exact implementation and examples in the target checkout, especially:
- `frappe/ui/README.md`
- `frappe/ui/island/`
- `frappe/ui/island-toolchain/`
- the `@framework/ui/island` and `@framework/ui/vite/island` exports
- the v16.60 release notes and migration notes
- the target Frappe app's existing Vite/build configuration

Do not invent package paths, plugin options, event names, context properties, or manifest formats. Use only APIs present in the installed version.

#### Island implementation rules

- Keep island source inside the custom app repository.
- Build app-owned islands with the build tooling prescribed by the target Frappe version.
- Register island assets through the documented mechanism; do not hard-code generated hashed asset filenames.
- Keep the island's Vue dependencies and styles isolated as the framework contract requires.
- Use the host context for supported navigation, locale, formatting, theme, title, actions, and other host services; verify the actual context shape.
- Pass serializable props from Desk to the Island. Do not pass database connections, server objects, secrets, or privileged state.
- Define a clear contract for props, emitted events, updates, and teardown.
- Handle loading, empty, error, and permission-denied states.
- Clean up event listeners, subscriptions, and other resources when the island is unmounted.
- Do not assume global Vue, global frappe-ui, or app dependencies are available inside the island unless the build contract explicitly provides them.
- Do not bypass Frappe permissions because the UI is isolated.
- Do not treat Shadow DOM as a security boundary. It is style/DOM isolation, not authorization.
- Avoid reaching into the host page's DOM or global state except through documented APIs.
- Keep business logic and data access on the server; expose narrow whitelisted methods and validate every request.
- Test mounting, updating props, navigation, unmounting, permissions, and asset loading in a real Desk session.

#### Vue Islands vs separate Vue app

| Requirement | Preferred approach |
|---|---|
| Add a field, button, or validation to a standard form | DocType customization / Client Script / hook |
| Add filters, columns, indicators, or actions to a list | List view customization |
| Add an operational report | Query Report / Script Report / Report Builder as suitable |
| Add a simple custom Desk page | Standard Frappe Page |
| Add a complex interactive Desk workflow | Vue Island |
| Add a new public customer portal with a distinct UX | Frappe website/portal first; separate frontend only if justified |
| Build a standalone mobile/consumer app | Separate frontend only when the requirement demands it |

### 6.4 Frappe UI component usage

- Prefer the component library and exports supported by the target version.
- Check whether the component is part of `frappe-ui`, `@framework/ui`, or another package before importing it.
- Do not mix component versions from unrelated examples.
- Do not assume the Desk's internal Vue app exposes its dependencies to app code.
- Do not copy private components from Frappe core into the custom app.
- Use the target version's documented forms, controls, tables, charts, dialogs, and composables.
- Keep custom styling scoped to the Island or app assets and avoid broad global overrides.

## 7. Backend APIs, permissions, and security

For every whitelisted method:

- Explicitly use `@frappe.whitelist()`.
- Use `allow_guest=True` only for intentionally public endpoints.
- Validate types, required fields, enum values, date ranges, pagination, and linked document references.
- Enforce role permissions, document permissions, ownership, and company restrictions server-side.
- Treat `frappe.get_all`, raw SQL, `ignore_permissions=True`, and direct database updates as potential permission/business-rule bypasses.
- Use `frappe.get_list` or explicit permission checks when results must respect user permissions.
- If privileged access is necessary, document the reason and limit its scope.
- Never expose private ERP records through guest endpoints.
- Do not trust client-supplied company, owner, user, workflow state, totals, rates, tax values, or permission flags.
- Derive security-sensitive values from the authenticated session and server-side documents.
- Keep secrets out of source, fixtures, logs, browser bundles, and API responses.
- Apply rate limiting and abuse controls to public or expensive endpoints where appropriate.
- Validate file uploads, file access, and export permissions.
- Avoid leaking stack traces or sensitive document data in error messages.

For multi-company ERPNext behavior:
- Validate company access and user permissions.
- Respect company-specific defaults, currencies, accounts, cost centers, warehouses, and fiscal years.
- Do not assume the current company is the only company the user can access.
- Test inter-company and cross-company scenarios where relevant.

For accounting, tax, payroll, and stock features:
- Preserve standard ERPNext validations and ledger behavior.
- Confirm debit/credit balance, currency precision, tax calculations, valuation effects, and cancellation behavior where relevant.
- Do not make unsupported claims about regulatory compliance.

## 8. DocTypes, metadata, and migrations

For every custom DocType verify:

- Its module exists in `modules.txt` and has a real Python module package.
- DocType name, scrubbed folder, JSON filename, and controller class agree.
- Controller class removes spaces from the DocType name while preserving capitalization (for example `EW QR Scan Log` → `EWQRScanLog`).
- JSON parses successfully.
- Every field referenced by `field_order`, `title_field`, dependencies, filters, and scripts exists.
- `title_field` points to a real display field, not `name`.
- `autoname` syntax is valid for the target version.
- A Table field points to a real child DocType with `istable = 1`.
- Link and Dynamic Link targets exist or are explicitly declared dependencies.
- Non-submittable DocTypes do not grant submit, cancel, or amend permissions.
- Naming rules avoid collisions and validate uncontrolled values.
- Field types and options are supported by the target Frappe/database version.
- Permissions, role permissions, user permissions, and sharing behavior match the use case.
- `track_changes`, `is_submittable`, `is_tree`, `is_virtual`, and other flags are intentional.

### Migrations and patches

- Use Frappe patches and supported schema synchronization.
- Make patches repeat-safe where appropriate.
- Avoid destructive data changes without explicit migration design, backup, and rollback strategy.
- Never assume a patch runs only once unless patch tracking guarantees it.
- Test clean installation and upgrade from the current production version separately.
- Consider large sites: use batching, background jobs, and progress reporting for expensive data migrations.
- Avoid long-running work in request hooks.
- Do not silently delete or rewrite submitted accounting/stock records.
- Document irreversible operations and manual prerequisites.
- Keep `patches.txt` entries valid and importable.

## 8A. App-owned Custom Fields and clean uninstall (mandatory)

Every Custom Field introduced by this app on a standard Frappe/ERPNext DocType must be **owned and lifecycle-managed by this app**. Removing the app must not leave orphan fields, Property Setters, Client Scripts, or other app-owned customization records behind.

### Design rules

- Prefer a standard ERPNext field if it already meets the requirement. Do not create a Custom Field just to duplicate an existing field.
- Use a consistent, app-specific fieldname prefix (for example `mca_` for `my_custom_app`) for fields added to standard DocTypes. Check the target DocType for collisions before creating a field.
- Keep an explicit, version-controlled registry of every Custom Field the app owns. For each entry record the target DocType, fieldname, purpose, and whether it can contain business data.
- Use the app's supported standard customization export/sync mechanism when it fits the target Frappe version, but do not assume exporting a customization or importing a fixture gives it uninstall ownership.
- Do **not** use generic `Custom Field` fixtures as the default way to ship fields that must disappear on uninstall. Fixtures are synchronized records, and fixture records are not reliably removed by `bench uninstall-app`.
- Do not use an unfiltered `Custom Field` fixture. Never export every Custom Field from a developer site into an app.
- Create or synchronize app-owned fields through a controlled, idempotent setup/migration function, or the target version's documented app-owned customization mechanism. Ensure the code does not overwrite a field owned by another app or a site administrator.
- Set the Custom Field's `module`/ownership metadata to the app's module when the target version supports it. Use unique fieldnames and an explicit registry as the authoritative ownership boundary; do not delete fields based only on a broad prefix or module filter.
- Keep standard ERPNext DocType definitions untouched. Never add app fields directly to ERPNext core JSON/Python files.
- Treat Property Setters, Client Scripts, Custom Permissions, Notifications, and other customization records the same way: explicitly register their ownership and define their cleanup behavior. Do not assume fixture deletion or app uninstall will remove them.

### Installation and synchronization

- Make setup idempotent: repeated install/migrate/sync runs must not create duplicate fields or reset administrator-managed values unexpectedly.
- Check for an existing fieldname on the target DocType before creation. If it exists but is not owned by this app, stop with a clear conflict instead of silently adopting or overwriting it.
- Keep field definitions in source control and apply changes through a versioned migration or the supported customization sync mechanism.
- When changing or retiring a field, include a migration plan for existing data and dependent reports, scripts, filters, formulas, integrations, and print formats.
- Avoid changing a field's type, options, or database semantics in-place when doing so could truncate or reinterpret existing data.

### Uninstall cleanup

- Register a `before_uninstall` hook in `hooks.py` pointing to a dedicated cleanup function, for example `my_custom_app.setup.uninstall.before_uninstall`.
- In that function, delete only records explicitly listed in the app-owned registry and verify their ownership before deletion.
- Delete app-owned Custom Field documents using Frappe document APIs, not direct SQL. Remove related app-owned Property Setters, Client Scripts, Custom Permissions, and other registered customization records in a dependency-safe order. Where deleting a Custom Field already cleans up related metadata, avoid duplicate or unsafe deletion.
- Do not delete a standard DocType or any field/customization that belongs to ERPNext, another app, or a site administrator.
- Do not use `frappe.db.delete` or raw SQL to remove customization records. Use the supported document deletion lifecycle so schema updates and metadata/cache cleanup run correctly.
- If a field contains business data, define the uninstall data policy explicitly. The default must be to warn and preserve/export the data before destructive schema removal, not silently discard it. If the app's uninstall contract requires automatic field removal, make the data-loss consequence clear in the uninstall documentation and provide a tested export/backup procedure.
- Ensure cleanup is safe to retry and handles partially completed uninstall attempts. Do not assume hooks execute only once.
- Keep the uninstall hook importable while the app is still installed. Do not remove the app's code from the Bench before the site uninstall has completed.
- Verify the actual target Frappe version's uninstall hook timing and behavior before relying on it.

Example hook declaration (adapt module paths to the actual app):

```python
# my_custom_app/hooks.py
before_uninstall = "my_custom_app.setup.uninstall.before_uninstall"
```

Example ownership registry shape (illustrative; populate with the app's actual fields):

```python
# my_custom_app/setup/custom_fields.py
APP_OWNED_CUSTOM_FIELDS = {
    "Sales Invoice": ["mca_internal_reference", "mca_approval_status"],
    "Purchase Invoice": ["mca_internal_reference"],
}
```

The cleanup implementation must load each listed Custom Field, confirm its `dt`, `fieldname`, and app ownership/module marker, apply the documented data-retention policy, and delete it through Frappe's document API. Do not copy this example as a complete implementation without checking the target version's Custom Field schema and deletion behavior.

### Required uninstall tests

On a disposable development site:

1. Install the app and confirm every registered field is created on the intended standard DocType.
2. Run migrate more than once and confirm there are no duplicates and no unintended changes to administrator-managed metadata.
3. Create sample data in fields that store values and verify the documented export/retention behavior.
4. Run `bench --site <site> uninstall-app <app> --dry-run` to inspect the framework's planned DocType/module removal. Note that a dry run is not proof that the custom cleanup hook is safe or that fixture records are owned correctly.
5. Uninstall the app using the normal supported command and verify the registered Custom Fields and related app-owned customization records are removed.
6. Verify standard ERPNext fields, other apps' fields, unrelated Property Setters, and site-owned customizations remain unchanged.
7. Run migrate and reload the affected forms to ensure removed fields do not reappear and no broken field references remain.
8. Test a repeated/partially completed cleanup path and record the result.

A successful uninstall command alone is not sufficient. The app is considered cleanly uninstallable only after the post-uninstall database and Desk checks pass.

## 9. Hooks, workspaces, reports, assets, and fixtures

- Validate every dotted Python path in hooks, patches, scheduled jobs, permission handlers, and whitelisted APIs.
- Every Workspace shortcut/link must point to a real DocType, Page, Report, or route.
- For v16 navigation, inspect the current Workspace and Workspace Sidebar behavior. Do not assume older workspace navigation patterns are unchanged.
- If `app_home` or website route rules are configured, ensure the target route/page exists.
- Validate JavaScript API references and asset paths.
- Ensure fixtures do not reference missing roles, fields, DocTypes, reports, workspaces, or custom fields.
- Check custom fields against standard fields in the target version to prevent collisions.
- Verify report filters, columns, fieldnames, query aliases, and permission behavior.
- Ensure translations and labels are included where required.
- Keep external dependencies declared and build instructions reproducible.

## 10. Version 16 features to consider before custom-building

Check whether the target site already has the relevant v16 functionality before implementing a custom equivalent. The v16.50 and v16.60 release lines include substantial Desk and workflow improvements.

Examples identified in the v16.50/v16.60 release materials:

- Redesigned Desk navigation, desktop, persistent sidebar, and workspace experience.
- Saved List View layouts, configurable columns, filters, sorting, and bulk editing.
- Improved Kanban views and drag/drop workflows.
- Improved form and child table interactions, including resizable columns and child-table data import.
- Improved Web Form editor and multi-step form experience.
- Better report print-format creation and printing experience.
- Insights-powered dashboards and charts, with drill-downs and filters when Insights is installed/configured.
- Vue Islands for app-owned UI embedded in Desk.
- Improved mobile navigation, filters, and mobile interaction patterns.
- Upload-first document flows for selected workflows.
- Studio integrated into Framework in v16.60.

These are release-line examples, not a guarantee that every feature is enabled on every site. Verify exact availability, dependencies, configuration, and patch version. Do not use Studio as a substitute for the requested VS Code custom-app development workflow.

## 11. Testing strategy

Use the strongest checks available and distinguish static checks from runtime checks.

### Python and backend

- Run Python syntax/compile checks.
- Run unit tests using Frappe's supported test runner.
- Test controllers, services, permissions, API inputs, and error paths.
- Test as users with different roles and company access.
- Test duplicate submissions, retries, concurrent operations, and background job failures.
- Test cancellation/amendment and data integrity where relevant.

### Metadata and migration

- Parse all JSON and TOML.
- Validate DocType/module/controller relationships.
- Validate field order, title fields, naming, child tables, Link/Dynamic Link targets, and permissions.
- Validate fixtures and patch paths.
- Test clean install and upgrade paths independently.
- Inspect database changes and migration logs.

### Frontend and Desk

- Run the app's documented lint, typecheck, and build commands.
- Validate all imported package names against the target installed packages.
- Test browser console and network errors.
- Test Desk routes, page loading, form/list interactions, and navigation.
- For Vue Islands, test asset resolution, Shadow DOM styling, props, updates, emitted events, cleanup, permissions, and failure states.
- Test responsive behavior and mobile Desk if the feature is expected to be used on mobile.
- Avoid relying solely on screenshots; verify actual interactions and server calls.

### Security and performance

- Check authorization on every API and document operation.
- Check for permission leaks, insecure direct object references, unsafe file access, and untrusted SQL.
- Avoid N+1 queries and unbounded result sets.
- Paginate large datasets.
- Move expensive work to background jobs.
- Verify caching invalidation and multi-user correctness.
- Consider site size and data volume before running bulk updates.

A static validator passing is not equivalent to installation, migration, frontend build, or Desk verification.

## 12. VS Code and local development workflow

Assume development happens in VS Code with the custom app repository open.

Typical workflow (adapt paths and commands to the actual Bench):

```bash
# From the Bench root
bench get-app <git-repository-url>   # only when app is not already present
# Or clone the repository into apps/ using the team's approved Git workflow.

# Install Python package in the Bench environment if required by the setup
./env/bin/pip install -e apps/<app_name>

# Install the app on a development site only when appropriate
bench --site <dev-site> install-app <app_name>

# Apply metadata/schema changes
bench --site <dev-site> migrate

# Build app assets using the target version's supported command
bench build --app <app_name>

# Run tests
bench --site <dev-site> run-tests --app <app_name>

# Inspect installed apps
bench --site <dev-site> list-apps
```

These commands are examples. Check `bench --help`, `bench build --help`, and the target version's docs before using flags. Some commands may differ by Bench release or deployment environment.

### Development rules

- Use a dedicated development site, not production, for iterative work.
- Keep the local repository connected to Git.
- Use a feature branch for each enhancement.
- Do not run destructive migrations or bulk data scripts against production without explicit approval, backup, and a reviewed execution plan.
- Do not use `bench migrate` as a casual substitute for understanding a failed migration.
- Use the target app's package scripts for frontend lint/build/typecheck.
- Review generated assets and repository status before committing.
- Include a reproducible test procedure in the pull request or change summary.

### Debugging sequence

When imports or startup fail, check:
1. Python package installation in the Bench virtual environment.
2. App registration and `sites/apps.txt` where applicable.
3. App installation on the target site.
4. Hook and module import paths.
5. Dependency versions and missing packages.
6. Build output and asset manifest.
7. Stale workers/processes and logs.

Do not change DocType code to compensate for a package-registration or environment problem.

## 13. Deployment

### Self-hosted Bench

- Confirm the target Bench and site versions.
- Pull the reviewed app commit.
- Install/update the app package as required.
- Run migrations in the correct order.
- Build assets using supported commands.
- Restart/reload the correct processes.
- Verify workers, scheduler, Desk, website routes, and logs.
- Run smoke tests against the deployed site.
- Record the exact deployed commit and app version.

### Frappe Cloud

- Keep the app repository Git-ready and compatible with the supported Cloud build process.
- Avoid root access, arbitrary OS package installation, custom system daemons, and hard-coded filesystem paths.
- Use supported hooks and patches for scheduled work and migrations.
- Store persistent state in the database or supported file storage.
- Keep secrets in supported configuration facilities.
- Document frontend dependencies and build steps.
- Identify system binaries, special network access, or unsupported dependencies that may block deployment.
- Follow the target site's Cloud deployment process; do not claim deployment based only on source checks.

## 14. Required output for each implementation task

Provide:

1. Short solution design and why it fits native ERPNext/Desk.
2. Files created or modified, with purpose.
3. Backend implementation and API contract.
4. UI implementation choice: native Desk, standard Page, Vue Island, or justified separate frontend.
5. Metadata, fixtures, and migration details.
6. Security and permission considerations.
7. Test commands and actual results.
8. Deployment steps and rollback considerations.
9. Known limitations and unverified assumptions.

For a Vue Island, additionally report:
- Island name and entry point.
- Build configuration and generated asset registration mechanism.
- Mounting method and host context contract.
- Props/events/update lifecycle.
- Permission enforcement and server APIs.
- Browser/Desk test results.

### Status reporting

Use PASS / FAIL / NOT RUN. Do not imply a stage passed unless its evidence exists.

```text
App:
App version / commit:
Frappe version / commit:
ERPNext version / commit:
Other app dependencies:
Deployment target: Bench / Frappe Cloud / Both
Architecture: Native Desk / Page / Vue Island / Website / Separate frontend
Generated: PASS / FAIL
Static validation: PASS / FAIL / NOT RUN
Python tests: PASS / FAIL / NOT RUN
Metadata validation: PASS / FAIL / NOT RUN
Migration test: PASS / FAIL / NOT RUN
Frontend lint/typecheck: PASS / FAIL / NOT RUN / NOT APPLICABLE
Frontend build: PASS / FAIL / NOT RUN / NOT APPLICABLE
Bench import: PASS / FAIL / NOT RUN
Site installation: PASS / FAIL / NOT RUN
Migration: PASS / FAIL / NOT RUN
Runtime/Desk verification: PASS / FAIL / NOT RUN
Cloud deployment: PASS / FAIL / NOT RUN / NOT APPLICABLE
Highest verified stage:
Outstanding risks:
```

Use these stage descriptions accurately:

- **Source Ready**: code and repository files exist.
- **Static Validated**: syntax, metadata, and structural checks passed.
- **Build Validated**: Python package and frontend assets built successfully where applicable.
- **Bench Install Verified**: installed and migrated on a real target Bench.
- **Runtime Verified**: actual Desk/site behavior and relevant tests passed.
- **Cloud Verified**: deployment and runtime checks succeeded on the target Frappe Cloud site.

## 15. Non-negotiable rules

- Never modify Frappe/ERPNext core as a workaround.
- Never create a separate Vue app by default when the requirement belongs inside ERPNext Desk.
- Every app-owned Custom Field must have an explicit ownership registry and tested uninstall cleanup; do not rely on fixtures being automatically removed.
- Never delete standard, third-party, or administrator-owned fields during app cleanup.
- Never use Frappe Builder/Studio as the assumed source-code workflow for this user; implement changes in the custom app repository from VS Code.
- Prefer native ERPNext functionality and supported extension points.
- Use Vue Islands for rich app-owned Desk interfaces only when justified and supported by the target version.
- Never assume the latest v16 APIs exist on an older patch release.
- Never treat Shadow DOM as a security boundary.
- Never trust client-side validation for authorization or business rules.
- Never bypass accounting, stock, payroll, or document lifecycle logic to force a desired result.
- Never commit secrets or production data.
- Never label untested source as installed or production-ready.
- Never fabricate command output, test results, compatibility, or deployment success.
- Report unresolved risks, missing prerequisites, and checks that could not be run.
- Always place DocType Connections / Dashboard links in a separate **`Connections`** tab (`"fieldname": "connections_tab"`, `"fieldtype": "Tab Break"`, `"label": "Connections"`, `"show_dashboard": 1`) rather than rendering them at the top of the primary Details tab.
- **Dashboard Architecture & GITCO Styling Standard:** Build rich interactive dashboards as a **Frappe Native Desk Page** (`type: "Frappe UI"` with a Vue Island) using **Vue.js 3**, **Frappe UI**, **Tailwind CSS**, **Apache ECharts**, and **Python (`frappe.qb` / Frappe ORM + `@frappe.whitelist()` + `frappe.call()`)**. Follow the **GITCO Executive Dashboard UI Pattern**:
  - **Vue Island Scrolling:** Frappe v16's island host sets `height: 100%` on the shadow host and root element; the top-level island wrapper **must** set `height: 100%; overflow-y: auto; box-sizing: border-box;` (never `min-height: 100vh` alone) with `padding: 16px 24px 40px 24px` and `background-color: var(--bg-color, #f8fafc)`.
  - **Cards & Header Panel:** Use `background: var(--card-bg, #ffffff)`, `border: 1px solid var(--border-color, #e2e8f0)`, `border-radius: 10px`, and `box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04)`. Header top places uppercase eyebrow (`11px`), bold title (`20px`), and **Refresh** + primary **+ New** buttons in the top-right corner, followed by filter selects and the tab bar.
  - **Buttons, Selects & Tab Pills:** Use `border-radius: 6px` and `transition: all 0.15s ease` (or `0.2s` on tabs). Primary buttons and active tab pills use `var(--primary, #171717)` with `#ffffff` text; inactive tab pills use `var(--bg-color, #f1f5f9)` with `#e2e8f0` hover. Include `Overview`, dynamic category/type tabs (with a `#fffbeb`/`#fde68a` highlighted Open Tasks section + inline Mark Complete action), `Approval Centre` (with count badge), and `Service` (Catalog/SLA breakdown + embedded report views).
  - **KPI Grid & Alert Banners:** Use a 5-column responsive KPI grid (`repeat(5, 1fr)` → `3` → `2` → `1`) with `min-height: 126px`, hover lift (`translateY(-2px)` + `0 6px 12px rgba(0, 0, 0, 0.06)`), `22px` bold values, semantic status subtext (`status-success/warning/danger/info/primary`), and muted `10px` top-bordered footers. Use `#fefce8` / `#fde68a` (`border-radius: 10px`) for approval alert banners.
- **Module Desktop Icon Standard (Frappe v16):** Ship `desktop_icon/<module>.json` (`standard: 1`, `link_type: "Workspace Sidebar"`) alongside 54×54 rounded-square SVGs in `public/icons/desktop_icons/solid/<module>.svg` and `public/icons/desktop_icons/subtle/<module>.svg`, and ensure `after_install` / `after_migrate` appends the icon to existing users' saved `Desktop Layout` records and calls `clear_every_users_desktop_icons()`.

- **Pre-Commit & CI Linter Standard (All Apps):** Before committing or pushing any Python/JS/Vue/JSON changes, always run `uvx ruff check --fix <files>`, `uvx ruff format <files>` (and verify with `ruff check` + `ruff format --check`), `prettier --end-of-line auto --check`, and `eslint --quiet` matching `.pre-commit-config.yaml` so GitHub Actions `CI / Linter` and `CI / Pre-commit` pass cleanly.
