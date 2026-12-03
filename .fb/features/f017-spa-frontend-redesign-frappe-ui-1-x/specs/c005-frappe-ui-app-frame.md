# c005 frappe-ui-app-frame

Covers: 13
Change: modify
After: c002

## Outcome
The SPA frame is the frappe-ui frame. On desktop, `DesktopShell` holds a frappe-ui `Sidebar`
with the nav items, the app switcher (Back to Desk) and the user menu. On a phone,
`MobileShell` holds a `MobileNav` bottom bar. Each page declares a frappe-ui `PageHeader`
with its title and its page actions, which the shell pins above the scroll area.

## Files
- frontend/src/App.vue: `DesktopShell` on desktop, `MobileShell` on a phone (modify)
- frontend/src/components/Shell/Sidebar.vue: frappe-ui `Sidebar`, `SidebarHeader`,
  `SidebarItem` (modify)
- frontend/src/components/Shell/NavItems.vue: one nav item list, shared by the sidebar and
  the mobile nav (modify)
- frontend/src/components/Shell/MobileBottomNav.vue: frappe-ui `MobileNav` (modify)
- frontend/src/components/Shell/MobileTopBar.vue: removed; the `PageHeader` of each page
  gives the mobile title (delete)
- frontend/src/components/Shell/AppSwitcher.vue, UserChip.vue: the trigger becomes a frappe-ui
  `Button` or `SidebarItem`; the `Dropdown` stays (modify)
- frontend/src/components/shared/PageHeader.vue: a thin wrapper over the frappe-ui
  `PageHeader`, so the pages keep their `title`, `subtitle` and actions slot (modify)
- frontend/src/pages/ImportsList.vue, RunWorkspace.vue, FinanceDashboard.vue, Settings.vue:
  use the wrapper; `RunHeader.vue` puts its title and actions in the `PageHeader` (modify)

## Functions
- `useIsMobile()` in App.vue: `window.matchMedia('(max-width: 767px)')`, reactive. The shell
  choice uses it, because frappe-ui has no single responsive shell (DesktopShell.md).
- `NAV_ITEMS` (NavItems.vue): `[{ label, icon, to }]` for Imports, Dashboard, Settings, in
  today's order. The sidebar maps them to `SidebarItem` with `:active` from the route; the
  mobile nav maps them to `MobileNav` items.
- `RealtimeStatusIndicator` moves into the sidebar footer and the mobile page header.

## Data
None.

## Hooks
None.

## Permissions
No change. The route guard and `cashew.py` stay.

## Errors
No new error path. The c002 error toast and `onErrorCaptured` stay in App.vue.

## Platform premises
- `DesktopShell` slots `#rail`, `#sidebar`, default; a page `PageHeader` teleports to the
  shell's `PageHeaderTarget`: `node_modules/frappe-ui/src/components/DesktopShell/DesktopShell.md`.
- `Sidebar` props `collapsible`, `width`, `collapsed`; default slot holds header and items:
  `node_modules/frappe-ui/src/components/Sidebar/Sidebar.api.md`.
- `MobileShell` and `MobileNav` exist in frappe-ui 1.2.0:
  `node_modules/frappe-ui/src/components/MobileShell/`, `MobileNav/`.

## Screens
No wireframe: the frappe-ui frame is the layout. The nav items, their order and their icons
stay.

## Impact

### Touch points
| Consumer | Where | Breaks if |
|---|---|---|
| Every page | `pages/*.vue` | the page loses its scroll, or its header actions |
| Run Detail scroll to Unmapped (c004) | `RowsWorkbench.scrollToUnmapped` | the shell scroll area does not scroll the panel into view |
| Mobile bottom padding | `App.vue` `.cashew-main` style | content hides under the nav bar |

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
- The routes, the route guard, the theme controller.

## Tests
Manual on `http://rahmed.100.64.86.37.nip.io:8001/cashew`: open each page on desktop and at
phone width. The nav works, the active item shows, Back to Desk opens `/app`, the user menu
opens, the page header shows the title and actions, and the page scrolls (item 13).

## Tasks
- [x] App.vue shell switch
- [x] Sidebar, NavItems, MobileBottomNav, AppSwitcher, UserChip on frappe-ui
- [x] PageHeader wrapper and the four pages; RunHeader in the page header
- [x] Remove MobileTopBar
- [ ] `bench build --app cashew_integration`; run the manual checks
