# c002 frappe-ui-1x-upgrade

Covers: 1, 2, 3, 4
Change: refactor
After: none

## Outcome
The SPA builds and runs on frappe-ui 1.2.0 with the same look and behaviour: every removed
or changed frappe-ui API is moved to its 1.x form, dialogs render their content, menus show
above dialogs, and corners stay rounded. One fetch interceptor shows a toast with the real
Frappe message for every failed call. The design philosophy doc and its CLAUDE.md summary
describe the 1.x layers and radius tokens.

## Files
- frontend/package.json, frontend/yarn.lock: `frappe-ui` `^1.2.0` (refactor)
- frontend/src/main.js, frontend/src/App.vue: mount `ToastProvider` (or `FrappeUIProvider`) once (refactor)
- frontend/src/errors.js: the one interceptor (refactor)
- frontend/src/index.css: remove the `.dropdown-content`, `.dialog-overlay`, `.PopoverContent` z rules and rewrite the z comment (refactor)
- frontend/tailwind.config.js: content glob from the preset's `content` export if the old path is gone (refactor)
- Dialog `#body` to default slot, `:options` to top-level props: `shared/ConfirmDialog.vue`, `workbench/BulkPartyModal.vue`, `workbench/ValidationFixModal.vue`, `finance-dashboard/BalanceDetailModal.vue`, `finance-dashboard/PeriodSelector.vue`, `imports-list/FilterBar.vue`, `imports-list/PeriodFilter.vue` (refactor)
- `Input` to `TextInput`: `sections/UploadSection.vue`, `settings/CustomHexInput.vue`, `workbench/WorkbenchToolbar.vue`, `upload/OptionalConfigDisclosure.vue`, `imports-list/FilterBar.vue`, `imports-list/PeriodFilter.vue`, `finance-dashboard/PeriodSelector.vue` (refactor)
- `Link` from `frappe-ui/frappe` to the app's `shared/LinkField.vue`: `settings/DefaultsSection.vue`, `upload/CompanyPicker.vue`, `finance-dashboard/CompanySelector.vue`, `upload/OptionalConfigDisclosure.vue` (refactor)
- Dropdown `placement` to `side` + `align`: `Shell/UserChip.vue`, `Shell/AppSwitcher.vue`, `shared/KebabMenu.vue`, `workbench/RowKebabMenu.vue`, `workbench/WorkbenchToolbar.vue`, `finance-dashboard/GranularitySelector.vue`, `finance-dashboard/PeriodSelector.vue` (refactor)
- Radius classes in every `frontend/src/**/*.vue` (codemod output, refactor)
- `Autocomplete` to `Combobox`, same behaviour: `shared/LinkField.vue` (`:filterable="false"`, `@update:query`, `@focus` replaces the `focusin` wrapper), `imports-list/CompanyFilter.vue` (client filter kept) (refactor)
- `workbench/InlinePartyEdit.vue`: `Spinner` size class (refactor)
- .fb/system-arch/design-philosophy.md: sections 2 (z-layers) and 3 (rounding), every "z > 50" stop line, and the control names (`TextInput`, `Combobox`) (refactor)
- CLAUDE.md: the "SPA Design Philosophy" items 2, 3 and 5, the "If a fix seems to need ... `z > 50`" line, and SPA API rule 2 (`Autocomplete` becomes `Combobox`) (refactor)

All paths under `frontend/src/components/` unless they start with `frontend/` or `.fb/`.
The `LinkField` port here is a straight port so the build passes; c003 adds its loading,
empty and error states.

## Functions
- `installErrorInterceptors()` in `errors.js`: wraps `window.fetch` once (frappe-ui 1.x
  uses the global `fetch` at call time and has no global error hook). For a request whose
  URL contains `/api/`:
  - Non-2xx: `body = await resp.clone().json()` inside try; `detail =
    extractDetail(body)`; `toastFor(resp.status, detail)`; return `resp` unchanged.
  - 2xx with a `text/html` content type on an `/api/method/` URL: the session expired;
    `toastFor(401)`.
  - A thrown fetch error that is not an `AbortError`: `toastFor(0)`; rethrow.
- `extractDetail(body) -> string | null`: the first `message` of the JSON-parsed
  `_server_messages` items (HTML tags stripped), else `body.exception` without its
  `module.ExcType: ` prefix, else `body.exc_type`, else null.
- `toastFor(status, detail)`: one toast per failed call, a title by class and the detail as
  text, else the default text:
  - 0: "Network error" / "Could not reach the server. Check your connection."
  - 401: "Session expired" / "Please sign in again."
  - 403: "Not allowed" / detail or "You don't have permission for that action."
  - 404: "Not found" / detail or "The record no longer exists."
  - 409: "Already exists" / detail
  - 417 and other 4xx: "Could not save" / detail or "The server refused the request."
  - 5xx: "Server error" / detail or "Something went wrong on the server."
  The toast call shape (title and text) follows the 1.2.0 `toast` signature; check it in
  `node_modules/frappe-ui/src/components/Toast/toast.ts` at build and use the option that
  shows both lines.
- `setConfig('fallbackErrorHandler', () => {})` in `main.js`: the interceptor already
  toasted, so a resource with no `onError` adds no second toast.

## Data
None.

## Hooks
None.

## Permissions
No change. The SPA reads and writes through the same endpoints.

## Errors
This component is the error surface. Callers keep their `catch` blocks; each failed call
gives one toast. A component that shows its own inline error (UnmappedResolverPanel, c003
LinkField) still gets the toast; that is accepted.

## Platform premises
From the 1.2.0 package source (`npm i frappe-ui@1.2.0`), paths in the package:
- `Autocomplete`, `Input` and the `./frappe` export are gone; `TextInput` and `Combobox`
  exist: `src/index.ts:64`, `package.json` `exports`.
- Dialog slots are `default`, `title`, `actions`; props `title`, `size`, `bare`,
  `v-model` or `v-model:open`: `src/components/Dialog/Dialog.api.md:10-130`. An unknown
  `#body` slot renders nothing, with no warning.
- Dialog overlay is `z-50` with class `dialog-overlay`: `src/components/Dialog/Dialog.vue:5,21`.
- Menu, Popover and Combobox content is `z-[100]`; class `dropdown-content` is not on the
  DOM: `src/components/Menu/utils.ts:19`, `Popover.vue:24`, `Combobox.vue:712`,
  `Dropdown.vue:125-157`.
- Dropdown `placement` is ignored; `side` and `align` replace it: `Dropdown.vue:119-121`,
  `Dropdown.api.md:20-40`.
- Requests use the global `fetch`: `src/utils/request.ts:54`. Errors carry `status` and
  `messages`: `src/utils/frappeRequest.ts:199-224`. `fallbackErrorHandler` fires only for
  a resource with no `onError`: `src/resources/resources.js:171-181`.
- Radius aliases `rounded`, `rounded-sm/md/lg/xl/2xl` are removed; the codemod is
  `tailwind/migrate-tokens-v2.js` (`npx -p frappe-ui@1 tokens-v2 --radius-only src`).
- Peer deps: tailwindcss `>=3.4.2 <4`, vite `>=5`, vue `>=3.5`, node `>=20.19`:
  `package.json:240-249`.
Not proven, check at build: the `toast` title option, how `ToastProvider` mounts, and the
vite 8 build with the `barrelImports` plugin.

## Screens
No layout change. Every page must look as before, apart from the 1.x token values.

## Impact

### Touch points
| Consumer | Where | Breaks if |
|---|---|---|
| Every dialog | the 7 files above | `#body` is left: the dialog opens empty |
| Every company or account picker | the 4 `Link` files, `LinkField` users (`BulkPartyModal`, `InlinePartyEdit`, `ValidationFixModal`), `CompanyFilter` | the import fails the build, or the picked value is an object, not a name |
| Every menu | the 7 Dropdown files | the menu opens on the wrong side |
| Every failed call | all `frappeRequest` and `createResource` callers | no toast, or two toasts |
| PWA | `vite.config.js` VitePWA, `pwa.py` | the build output path changes |
| Desk | none | the SPA is a separate bundle |

### Frappe blast radius
- **Server:** none.
- **Client:** the SPA bundle only; `cashew-row-explorer` has its own bundle and does not
  use frappe-ui.
- **Metadata:** none.
- **Data:** none.
- **Tests:** no SPA tests exist.

### Migration
None.

### Reversibility
reversible (revert `package.json`, the lockfile and the files above).

### Not changing
- Page layouts, colours (`cs-accent`), routes, the PWA manifest and service worker.
- `createResource`, `frappeRequest`, `resourcesPlugin` calls (kept in 1.x).
- The `LinkField` states (c003), the fix dialog layout (c004).

## Tests
Manual, because the SPA has no test runner. On the dev site (`~/benches/v16`, site
`rahmed.dev`) after
`bench build --app cashew_integration`:
- Open `/cashew` Imports, a run, Dashboard and Settings on desktop and at 375 px width: no
  console error (item 1).
- Open each of the 7 dialogs: content shows. Open a picker inside the fix dialog and a
  kebab menu inside a page: the list shows above, not behind (item 2).
- Cards, inputs and buttons have rounded corners (item 2).
- Dashboard: every chart renders and resizes with the window (item 3).
- Trigger each error class and read the toast (item 4): insert a run with a duplicate name
  (409), a row fix on a posted run (417), open `/cashew/runs/NOPE` (404), a call as a user
  without the role (403), stop the bench web worker (network).

## Tasks
- [ ] bump `frappe-ui` to 1.2.0; `yarn install`; note each build error
- [ ] mount the toast provider; rewrite `errors.js`; set `fallbackErrorHandler`
- [ ] Dialog slots and props in the 7 files
- [ ] `LinkField` and `CompanyFilter` on `Combobox`; check whether `modelValue` is a plain value or an option object in 1.2.0
- [ ] `Input` to `TextInput`; `Link` to `LinkField`; Dropdown `side`/`align`; `Spinner`
- [ ] radius codemod on a copy, review the diff, apply; remove the z rules in `index.css`
- [ ] update `design-philosophy.md` and the CLAUDE.md summary; grep both for `z-50`, `z > 50`, `Autocomplete`, `<Input`, `rounded-lg` and fix each stale line
- [ ] `bench build --app cashew_integration`; run the manual checks above
