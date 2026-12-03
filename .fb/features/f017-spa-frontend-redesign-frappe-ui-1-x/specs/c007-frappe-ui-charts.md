# c007 frappe-ui-charts

Covers: 3, 16, 17
Change: modify
After: c002

## Outcome
Every Finance Dashboard chart is a `frappe-ui/charts` chart in a frappe-ui chart card, with
the frappe-ui tooltip, legend, and loading, empty and error states. The expense treemap uses
the library's custom-chart parts. `vue-echarts`, `CsChart.vue` and the app chart theme go
away. The data, the chart order and the dashboard grid stay.

## Files
- frontend/src/components/finance-dashboard/IncomeExpenseChart.vue: `BarChart`, with the net
  line through `seriesConfig.net.type = 'line'` (modify)
- frontend/src/components/finance-dashboard/NetWorthChart.vue: `AreaChart` (modify)
- frontend/src/components/finance-dashboard/AccountBalanceChart.vue: `LineChart`, one series
  per account (modify)
- frontend/src/components/finance-dashboard/BudgetVsActualCard.vue: horizontal `BarChart`,
  budget and actual (modify)
- frontend/src/components/finance-dashboard/SavingsGoalCard.vue: one cycle: frappe-ui
  `Progress` with the saved and target amounts as text (no gauge in frappe-ui); more cycles:
  `BarChart` (modify)
- frontend/src/components/finance-dashboard/SpendHeatmapChart.vue: `CalendarHeatmapChart`
  (modify)
- frontend/src/components/finance-dashboard/MoneyFlowSankey.vue: `SankeyChart` (modify)
- frontend/src/components/finance-dashboard/ExpenseTreemapChart.vue: `useChart`,
  `registerChartModules([TreemapChart])`, `ChartCard`, `ChartContainer`, `ChartTooltip`,
  `useChartTokens` (modify)
- frontend/src/components/finance-dashboard/BalanceTile.vue: no change. No tile has a
  sparkline, so `NumberCard` adds nothing over the tile.
- frontend/src/charts/format.js: the shared money formats and series colours (new)
- frontend/src/components/shared/CsChart.vue, frontend/src/charts/echarts.js,
  frontend/src/charts/theme.js, frontend/src/charts/palette.js: delete (delete)
- frontend/src/main.js: remove the ECharts registration (modify)
- frontend/package.json: remove `vue-echarts`; `echarts` set to `^6.1.0`, the version
  frappe-ui uses, for the treemap import (modify)
- frontend/vite.config.js: the `vendor-charts` chunk rule names `echarts`, `zrender` and
  `frappe-ui/src/charts`; the vue and frappe-ui groups come first, because a group takes
  the modules its members import and `vendor-charts` must not load at first paint. The
  size warning goes to 760 kB: the `frappe-ui/charts` entry registers all eleven chart
  types (modify)

## Functions
- Each chart builds flat props from the endpoint data (`:data`, `x`, `y`, `splitBy`,
  `category`, `value`) in a `computed`, and passes `:loading` and `:error` from its resource.
- `moneyFormat(currency)`: one value formatter for every chart axis and tooltip, from the
  existing `moneyFormatters` helper. Charts pass it as their value formatter prop.
- The accent colour: a series colour is `var(--cs-accent)`, so a change of `accent_color`
  recolours it (the library resolves CSS variables on theme change).
- A budget or savings cycle that is still running is its own gray series ("Still running")
  stacked with the finished cycles, because frappe-ui has no per-bar opacity.
- The Sankey node colours: the palette is built in the order frappe-ui meets the nodes,
  so each node keeps its column colour. Folded nodes list their members under the chart.

## Data
None. Same endpoints and params.

## Hooks
None.

## Permissions
No change.

## Errors
A failed series call shows the chart `#error` state with a Retry button that reloads the
resource, plus the c002 toast.

## Platform premises
- Eleven charts in `frappe-ui/charts`, flat props, `palette` prop, states as `#loading`,
  `#error`, `#empty` slots; custom charts through `useChart`, `registerChartModules`,
  `ChartContainer`, `ChartCard`, `useChartTokens`:
  `node_modules/frappe-ui/src/charts/docs/Overview.md`.
- No treemap and no gauge in `frappe-ui/charts`: `node_modules/frappe-ui/src/charts/index.ts`.
- frappe-ui 1.2.0 depends on `echarts ^6.1.0`: `node_modules/frappe-ui/package.json`.

## Screens
No wireframe. Each chart keeps its card place in the dashboard grid.

## Impact

### Touch points
| Consumer | Where | Breaks if |
|---|---|---|
| Dashboard page | `pages/FinanceDashboard.vue` | a chart prop name changes |
| Balance detail | `BalanceDetailModal.vue` | it imports `CsChart` |
| Accent theme | `ThemeController`, `--cs-accent*` | charts stop following the accent |
| Bundle | `vite.config.js` manual chunks | echarts lands in the entry chunk |

### Frappe blast radius
- **Server:** none.
- **Client:** the SPA only.
- **Metadata:** none.
- **Data:** none.
- **Tests:** no SPA tests exist.

### Migration
None.

### Reversibility
reversible.

### Not changing
- `dashboard_summary` and the series endpoints, the period and granularity controls, the
  dashboard grid.

## Tests
- `grep -rn "vue-echarts\|CsChart" frontend/src` prints nothing (item 17).
- Manual: open the Finance Dashboard on desktop and at phone width. Each chart renders,
  shows a tooltip, resizes with the window, and changes with Company, Period and
  granularity. A period with no data shows the empty state (items 3, 16).

## Tasks
- [x] Bar, Area, Line and Sankey charts
- [x] Calendar heatmap; savings Progress and bar
- [x] Treemap with `useChart` and `ChartContainer`
- [x] Balance tiles; remove CsChart, the theme files, the main.js registration, `vue-echarts`
- [ ] `yarn install`; `bench build --app cashew_integration`; run the manual checks
