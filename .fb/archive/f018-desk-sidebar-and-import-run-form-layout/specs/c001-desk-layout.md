# c001 desk-layout

Covers: 1, 2, 3, 4, 5, 6
Change: extend
After: none

## Outcome
The app ships a curated `Sidebar` for module Cashew Integration, with groups and a link to the
SPA, in place of the sidebar Frappe generates. The Cashew Import Run form uses two and three
columns in grouped sections, with the row count on its own Connections tab.

## Files
- cashew_integration/cashew_integration/sidebar/cashew_integration/cashew_integration.json: the module Sidebar (new)
- cashew_integration/cashew_integration/doctype/cashew_import_run/cashew_import_run.json: layout fields and field order (extend)
- cashew_integration/workspace_sidebar/cashew_integration.json: deprecated sidebar file (delete)

## Functions
none

## Data
Sidebar `Cashew Integration`: `doctype: Sidebar`, `name` = `title` = `module` =
"Cashew Integration", `app: cashew_integration`, `standard: 1`, `header_icon: chart-pie`.
Item field shape copied from `frappe/contacts/sidebar/contacts/contacts.json`. Items in order:

| type | label | link_type | link_to / url | child | icon |
| --- | --- | --- | --- | --- | --- |
| Link | Home | Workspace | Cashew Integration | 0 | house |
| Link | Open Cashew App | URL | url `/cashew`, open_in_new_tab 1 | 0 | external-link |
| Section Break | Imports | | | 0 | |
| Link | Import Runs | DocType | Cashew Import Run | 1 | file-text |
| Link | Import Rows | DocType | Cashew Import Row | 1 | list |
| Section Break | Planning | | | 0 | |
| Link | Budgets | DocType | Cashew Budget | 1 | wallet |
| Section Break | Setup | | | 0 | |
| Link | Settings | DocType | Cashew Settings | 1 | settings |

Cashew Import Run `field_order` (new fields marked *; data fields unchanged):

- `tab_details`* Tab Break "Details"
- `section_break_1` Section Break, label "Source": `company`, `source_type`, `source_file`,
  `column_break_source`*, `status`, `import_from_date`, `import_to_date`
- `section_break_9` Section Break "Results": `rows_total`, `rows_valid`, `rows_posted`,
  `column_break_results_1`*, `rows_failed`, `rows_skipped`, `rows_resynced`,
  `column_break_results_2`*, `period_start`, `period_end`
- `section_break_3` Section Break, label "Posting": `default_customer`, `default_supplier`
  (both stay hidden), `balance_adjustment_account`, `column_break_posting`*,
  `je_rounding_tolerance`
- `section_job`* Section Break "Job", collapsible: `queued_job_id`, `started_on`,
  `column_break_17`, `finished_on`, `diagnostics_file`
- `notes_section` (unchanged, collapsible): `notes`
- `tab_connections`* Tab Break "Connections", `show_dashboard: 1`

Descriptions of `import_from_date` / `import_to_date` shorten to "SQLite only. Inclusive,
site-local date. Blank = no lower bound." (and "upper"), same meaning.

## Hooks
none

## Permissions
none. Sidebar links follow the DocPerm of each target; the Sidebar adds no access.

## Errors
none. A Sidebar validation error fails `bench migrate`, so the build migrates on the dev site.

## Platform premises
- Sidebar Item `link_type` accepts URL with `url`:
  `frappe/desk/doctype/sidebar_item/sidebar_item.json`; used by
  `frappe/studio/sidebar/studio/studio.json` ("Editor", url `/studio`). The desk always
  opens a URL item in a new tab (`frappe/public/js/frappe/ui/sidebar/sidebar_item.html:23`),
  so `open_in_new_tab: 1` only matches what it does.
- Section rows: `type: "Section Break"` with `child: 1` links after it:
  `frappe/contacts/sidebar/contacts/contacts.json`.
- Export path is `{app}/{module}/sidebar/{scrub(name)}/{scrub(name)}.json`:
  `frappe/desk/doctype/sidebar/sidebar.py:483-491` (`export_to_files` with `record_module`).
- Name and title must equal the module name: `sidebar.py:218` `validate_title_is_its_own`.
- With tabs, the form dashboard goes to the first tab with `show_dashboard`, else the first
  tab: `frappe/public/js/frappe/form/form.js:297-307`.

## Impact
- Touch points: Desk sidebar of module Cashew Integration; Cashew Import Run form layout.
  `cashew_import_run.js` names no layout field (checked), so its buttons are untouched.
- Frappe blast radius: one standard Sidebar record; DocType JSON layout fields only. No DB
  column change except new layout fields, which hold no data.
- Migration: none. `bench migrate` imports the Sidebar and reloads the DocType.
- Reversibility: revert the files and migrate. The standard Sidebar row stays on the site
  until deleted by name; Frappe then generates the sidebar again.
- Not changing: `desktop_icon/`, `add_to_apps_screen`, workspace JSON, SPA, any data field,
  `cashew_import_run_dashboard.py`.

## Tests
No automated test: layout JSON only (Review: no). Manual check of items 1 to 6 on
`rahmed.dev`. Existing suites of the module must still pass (field order change only).

## Tasks
- [x] Sidebar JSON file with the items in the table
- [x] Delete `cashew_integration/workspace_sidebar/cashew_integration.json`
- [x] Cashew Import Run JSON: new layout fields, labels and field order; shorter date descriptions
- [x] bench migrate; check the Sidebar row (standard 1, app set) in the DB
- [x] Check the sidebar and the run form in the browser
