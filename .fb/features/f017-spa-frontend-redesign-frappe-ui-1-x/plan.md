# SPA Frontend Redesign (frappe-ui 1.x)

Review: yes - a new whitelisted method (error guide), and a patch that sets the run naming counter

## Brief

The Cashew SPA (`/cashew`) moves from frappe-ui 0.1.278 to 1.x. Every failed call shows
its real Frappe message, no picker or filter fails without a sign, and the row fix dialog
says in plain words what is wrong and what to do. Riz is the only user, on desktop and
phone.

Revision 2026-12-03 (Riz): the first plan kept the look of the other screens, and Riz saw
almost no change. Riz now wants every screen built from frappe-ui components: the app frame,
the controls, the tables and the dashboard charts (`frappe-ui/charts`, in place of the app's
own ECharts wrapper). Items 13 to 17 and components c005 to c007 add this.

Depends on f015 (Import Row as Standalone DocType, stage plan): f015 changes how Run Detail
loads its rows. Build f017 after f015 is built. (Riz, 2026-12-03.)

1. The SPA runs on frappe-ui 1.x. The Imports list, Run Detail, Finance Dashboard and
   Settings open with no console error, on desktop and on a phone-width window.
2. Menus, dropdowns and dialogs show above the page and are not see-through, on every page.
   A menu or a picker opened inside a dialog shows above the dialog. Cards, inputs and
   buttons keep rounded corners.
3. The Finance Dashboard charts render and resize in the browser (the check f012 skipped).
4. A failed call shows a toast with the Frappe message, for each error class: a duplicate
   name (409), a `frappe.throw` (417), a missing document (404), no permission (403), a
   server error (5xx) and no network.
5. A new import run on a site where the run naming counter is behind the existing runs
   saves with the next free name, not `DuplicateEntryError`.
6. A link picker (customer, supplier, account) shows "Loading", then the results, or
   "No match for ..." when the search finds nothing, or "Could not load" with a Retry
   button when the call fails. It never shows a blank list.
7. On the Imports list, each Period choice (This month, Last month, Last 3 months, Custom)
   filters the list, and the chip shows the choice.
8. The row fix dialog shows the Cashew title, note, date, category, amount and account at
   the top.
9. The row fix dialog shows a plain "What is wrong" and "What to do" text for each row
   error code the importer sets (20 today, from the parser, mapping, validation, resync,
   posting and the worker). The code itself shows in small print only.
10. The row fix dialog shows only the control that fixes the code of the row. For a code
    that the dialog cannot fix, it says where to fix it and shows no picker.
11. For a mapping error, the dialog says how many rows of the run wait on the same mapping,
    and a button closes the dialog and scrolls to the Unmapped panel.
12. The workbench row table has a Title column.
13. The app frame is frappe-ui: `DesktopShell` with a frappe-ui `Sidebar` on desktop, and
    `MobileShell` with `MobileNav` on a phone. Each page has a frappe-ui `PageHeader`. The
    nav items, the Back to Desk link, the user menu and the live-update dot still work.
14. Every button, select, checkbox, date field, file pick, segment control, status pill,
    bottom sheet, progress bar and loading block is a frappe-ui component. A search of
    `frontend/src` finds no native `<button>`, `<select>` or `<input>` tag.
15. The Imports list, the Rows workbench and the CSV preview tables use the frappe-ui list
    (`frappe-ui/list`). The workbench keeps row select, select all, the inline party edit,
    the row drawer and the row click to the fix dialog.
16. Every Finance Dashboard chart is a `frappe-ui/charts` chart (Bar, Line, Area, Sankey,
    Calendar heatmap). The expense treemap, which frappe-ui does not have, is drawn with
    `useChart` inside the frappe-ui `ChartContainer`, so it looks like the others. Each
    chart shows the frappe-ui loading, empty and error states, resizes, and follows the
    Company and Period filters.
17. `vue-echarts`, `CsChart.vue` and the app's chart theme files are gone from the SPA.

## Data

No DocType change. No new field.

- **Error guide** (new, static text, no DocType): one Python table in
  `importer/error_guide.py`, keyed by validation code. Each entry: `title`, `what`
  (what is wrong), `todo` (what to do), `control` (`account`, `external`, `party`,
  `mapping` or `none`). The importer modules that set a code stay its owner; the guide owns
  the text. A test fails when the importer sets a row code that has no guide entry, and an
  unknown code shows a general fallback text.
- **Run naming counter**: the standard `tabSeries` row `CASHEW-IMPORT-YYYY-` that Frappe
  keeps for the naming series `CASHEW-IMPORT-.YYYY.-.######`. On `rahmed.dev` the row does
  not exist while 16 runs exist up to `CASHEW-IMPORT-2026-000018`, so Frappe starts again
  at `000001` (found 2026-12-03). A patch sets the counter to the highest run number of
  each year. It only raises a counter, never lowers it.
- **Cashew Import Row** `title` and `note` (existing fields, owned by the row): read only.
- **Chart data** (c007): no change. The charts read the same `dashboard_summary` and series
  endpoints; only the drawing moves to `frappe-ui/charts`.

## Flow

Error guide, read once per Run Detail page:

```
Run Detail opens
   |
   +--> frappe.client.get_list (rows, f015)        rows with validation_error_code
   |
   +--> api.get_validation_error_guide()  -------> { codes: {CODE: {title, what, todo,
   |                                                  control}}, fallback: {...} }
                                                    (cached for the page)
click a failed row --> Fix dialog = row facts + guide[row.validation_error_code]
                                     |
               control = account / external / party --> that picker --> Save & check
               control = mapping --> "N rows wait" + [Go to Unmapped panel], no picker
               control = none    --> text only, no picker
```

Errors, every call:

```
frappeRequest / createResource --> fails --> one interceptor --> toast(title, Frappe message)
                                                    |
                         _server_messages, else exception, else HTTP status text
```

- The guide comes from its own endpoint, not on each row. Why: after f015 the rows come
  from `frappe.client.get_list` (SPA API rule 1), which cannot add text. The text is still
  kept on the server, as Riz chose; it reads once per page, like the existing
  `get_import_row_field_guide`.
- The dialog does not write a mapping. Why: the Unmapped panel (f012) is the one writer of
  mappings, with its account class check. (Riz.)
- Upgrade in place, not a new shell. Why: frappe-ui 1.x still uses Tailwind 3
  (`tailwindcss >=3.4.2 <4`), so the screens move with small changes.
- Adopt the frappe-ui 1.x layers and radius tokens, not a shim. Dialogs stay z-50; menus,
  popovers and comboboxes use frappe-ui's own z-100, so a menu opened in a dialog shows
  above it. Radius classes move to the 1.x tokens with the frappe-ui codemod. The binding
  `design-philosophy.md` and the CLAUDE.md summary change with it; the decision record is
  this line. Why: 1.x sets its own z-index, which removes the cause of the old z-50 rule,
  and a shim fights every later frappe-ui update. (Riz, 2026-12-03, option A.)
- The counter fix is a patch. Why: it runs on each site at migrate, and the production site
  can have the same gap. A patch can only raise the counter, so a second run does nothing.
- frappe-ui components everywhere, not a mix. Why: Riz saw no change with a library-only
  upgrade and asked for the frappe-ui look on every screen (2026-12-03). A native control
  stays only where frappe-ui has no component, and the spec names it.
- Charts from `frappe-ui/charts`, not the app's ECharts wrapper. Why: Riz chose it over an
  Insights v3 embed, because the app filters, theme and mobile layout keep working and the
  data stays on the app endpoints (2026-12-03). The treemap uses the library's own
  custom-chart parts, not a donut, so the chart Riz has stays.
- The savings gauge becomes a frappe-ui `Progress` bar with the amount as text. Why:
  `frappe-ui/charts` has no gauge.
- Server paging in Run Detail is dropped. Why: runs hold 67 to 97 rows. Add it when a run
  passes about 1,000 rows.

## Screens

- **Row fix dialog** (Run Detail, workbench): new layout. Wireframe:
  `wireframes/fix-dialog.html`.
- **Link pickers** (every `LinkField`): loading, no-match and could-not-load lines with
  Retry, inside the dropdown.
- **Workbench row table**: a Title column after the date.
- **Imports list**: Period chip works. No layout change.
- **Every page**: toasts on failed calls.
- **App frame** (c005): frappe-ui `DesktopShell` and `Sidebar`, `MobileShell` and
  `MobileNav`, and a frappe-ui `PageHeader` on each page. The nav items and their order stay.
- **Controls and tables** (c006): frappe-ui `Button`, `Select`, `Checkbox`, `DatePicker`,
  `FileUploader`, `TabButtons`, `Badge`, `BottomSheet`, `Progress`, `Skeleton`, and the
  frappe-ui list for the three tables. The page layout and the content of each page stay.
- **Finance Dashboard** (c007): each chart in a frappe-ui chart card, with frappe-ui
  tooltips, legend and states. The chart order and the grid stay.

Out of scope: the Desk forms, `cashew-row-explorer`, server paging, an Insights embed, and
new content on any page.
