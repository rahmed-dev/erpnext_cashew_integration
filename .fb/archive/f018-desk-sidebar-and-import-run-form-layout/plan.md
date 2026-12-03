# Desk Sidebar and Import Run Form Layout

Review: no - no risk item

## Brief

Two Desk layout fixes, no new behaviour. Riz is the only user.

The Cashew Integration sidebar is the flat list that Frappe generates when an app ships no
`Sidebar` for its module (since f015 it also lists Cashew Import Row at top level). The app
ships a curated sidebar with groups and a link that opens the Cashew SPA. The old
`workspace_sidebar/` file is not read by Frappe 16.60 any more and goes away.

The Cashew Import Run form is one narrow column with a lot of empty space. The fields move
into two and three columns, grouped by purpose, and the row count moves to a Connections tab.

1. The Cashew Integration sidebar shows, in this order: Home, Open Cashew App; section
   Imports: Import Runs, Import Rows; section Planning: Budgets; section Setup: Settings.
   Row Explorer is not in the sidebar: it needs a run name, so it opens from the
   "Open in Row Explorer" button of a run, as before (Riz, 2026-12-03).
2. A click on **Open Cashew App** opens `/cashew` in a new browser tab.
3. Each other sidebar link opens its workspace, list or settings form.
4. The Cashew Import Run form has two tabs, **Details** and **Connections**. Connections shows
   the count of Cashew Import Row for the run; a click opens the row list filtered to it.
5. On Details, Source, Results and Posting show their fields in two or three columns. Job
   details and Operator Notes are collapsible sections.
6. Every field keeps its value, its read-only state and its `depends_on` rule (the two import
   dates still show for SQLite only). Buttons and actions of the form work as before.

## Data

No data change. No new field with data, no patch.

- **Sidebar** `Cashew Integration` (new standard record, module Cashew Integration), shipped
  as `cashew_integration/cashew_integration/sidebar/cashew_integration/cashew_integration.json`.
  Name and title equal the module name exactly (Frappe validator `validate_title_is_its_own`).
- **Cashew Import Run** DocType JSON: new layout fields only (Tab Break, Section Break,
  Column Break), new labels on the existing breaks, field order changed. Data fields are
  unchanged.
- Removed: `cashew_integration/workspace_sidebar/cashew_integration.json` (deprecated, Frappe
  16.60 does not import it).
- Not changed: `desktop_icon/` (the legacy `/desk` icon grid may still read it on an upgraded
  site), `add_to_apps_screen` (the tile still opens the Desk workspace).

## Flow

```
bench migrate
  |
  +--> sync_all imports sidebar/cashew_integration/cashew_integration.json
  |      --> Sidebar "Cashew Integration" (standard 1, app cashew_integration)
  |      --> desk shows it in place of the generated sidebar
  |
  +--> Cashew Import Run DocType JSON reloads --> new form layout
```

- Curated Sidebar file over a site record: it ships with the app and reaches the live site on
  migrate, with no patch.
- SPA link as `link_type: URL`, `open_in_new_tab: 1`: Frappe 16.60 draws every URL item with
  `target="_blank"` (`sidebar_item.html:23`), the same as the Studio "Editor" item. A same-tab
  link needs custom JS over core, so Riz chose the new tab (2026-12-03).
- Connections as its own tab: with tabs, Frappe puts the dashboard on the tab that has
  `show_dashboard` (else the first tab), so the row count leaves the top of Details.
- Results before Posting: on a finished run, the counters are what Riz reads first.
- No Dock: the app has one module, so a rail adds a click and no choice.

## Screens

Sidebar:

```
+-------------------------------+
| Cashew Integration            |
|   Home              workspace |
|   Open Cashew App   /cashew   |
| IMPORTS                       |
|   Import Runs                 |
|   Import Rows                 |
| PLANNING                      |
|   Budgets                     |
| SETUP                         |
|   Settings                    |
+-------------------------------+
```

Cashew Import Run form, tab Details:

```
+-------------------------------------------------------------------+
| [Details] [Connections]                                           |
| Source                                                            |
|  Company            | Status                                      |
|  Source Type        | Import From Date   (SQLite only)            |
|  Source File        | Import To Date     (SQLite only)            |
| Results                                                           |
|  Total Rows         | Failed Rows         | Period Start          |
|  Valid Rows         | Skipped Rows        | Period End            |
|  Posted Rows        | Resynced Rows       |                       |
| Posting                                                           |
|  Balance Adjustment Account | JV Rounding Tolerance               |
| > Job (collapsed)                                                 |
|  Queued Job ID, Started On  | Finished On, Diagnostics CSV        |
| > Operator Notes (collapsed)                                      |
+-------------------------------------------------------------------+
```

Tab Connections: the Rows group with the Cashew Import Row count (from
`cashew_import_run_dashboard.py`, unchanged).
