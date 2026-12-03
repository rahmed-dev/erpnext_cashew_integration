# f017 proposal — SPA Frontend Redesign (frappe-ui 1.x)

Source: fb-explore session with Riz, 2026-12-03. Was "SPA UI/UX Pass"; Riz widened it the
same day to a refactor and redesign of the frontend on the latest frappe-ui, and chose to
fold both into this one feature so each screen changes once.

## Need

Riz wants the Cashew SPA (`/cashew`) refactored onto the latest frappe-ui and redesigned
for a better UI. The specific pain points per screen are not given yet.

## Users

Riz, as the only operator, on desktop and phone.

## What the app has

- `frontend/package.json`: `frappe-ui` `^0.1.278` (installed 0.1.278), Vue 3.5, Tailwind
  3.4, Vite 8. The latest `frappe-ui` on npm is **1.2.0** (checked 2026-12-03): a major
  version jump, so breaking changes are likely. Not read yet.
- Screens: Imports list, Run Detail (preview, workbench, bulk party, completed), Finance
  Dashboard (f012 charts), PWA shell (c014/c015 of f010).
- Binding rules: `CLAUDE.md` (SPA API discipline, SPA Design Philosophy, SPA hosting) and
  `.fb/system-arch/design-philosophy.md`. The z-layer scale and the `LinkField` wrapper
  depend on frappe-ui internals (Dialog / Dropdown z-index, `Autocomplete` behaviour) and
  must be re-checked on 1.x.

## Options

None yet. To explore: upgrade in place then redesign screen by screen, or a fresh shell on
frappe-ui 1.x with the screens moved across.

## Choice

- One feature for the upgrade and the redesign (folded from the separate request). (Riz.)
- Parked until f015 is built: f015 changes how Run Detail loads its rows. (Riz,
  2026-12-03.)

## Open

1. **Pain points.** Riz to list what is wrong today, per screen.
2. **frappe-ui 1.x changes.** Read the 0.1 to 1.x changelog: breaking changes, Tailwind
   version, the design tokens the SPA uses (`bg-surface-*`), Dialog / Dropdown stacking.
3. **Design direction.** Keep the current look and fix it, or a new visual direction
   (fx-design sources).
4. **Server paging in Run Detail.** Moved here from f015: f015 loads all rows in one call.
5. **f012 visual pass.** f012 closed without a browser check of the dashboard; do it here.
6. **Desk surfaces stay out:** the Desk forms and the `cashew-row-explorer` Page are not
   part of the SPA. Confirm with Riz.
