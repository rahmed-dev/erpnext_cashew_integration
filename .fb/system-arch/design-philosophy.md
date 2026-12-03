# Cashew SPA — Design Philosophy

Binding visual + interaction conventions for the `/cashew` Vue SPA (f010 and all
later frontend work). Codified 2026-06-02 after a run of UI bugs that all traced
back to the same few root causes. Read this before touching SPA styling.

## 1. Surfaces are opaque — never hand-force a background

frappe-ui components paint their surfaces through design tokens
(`bg-surface-modal`, `bg-surface-white`, dividers via `divide-outline-gray-*`,
text via `text-ink-gray-*`). These tokens **are** wired in this SPA — the
frappe-ui Tailwind preset is in `tailwind.config.js` and emits the `:root`
variables (`--surface-modal:#fff`, …) into the base layer. Verified in the built
`assets/index-*.css`.

- A menu/modal that looks "see-through" is **almost never** a missing background.
  Do not add `background-color:#fff` overrides to frappe-ui components — it masks
  the real cause and drifts from the theme.
- The real cause is nearly always **stacking** (§2).

## 2. Z-layer scale — the #1 recurring bug class

> **Revision f017, 2026-12-03 (frappe-ui 1.x).** frappe-ui 1.x sets its own
> layers, so the app no longer pins overlay classes. The old rule ("overlays own
> `z-50`; pin `.dropdown-content`, `.dialog-overlay` and `.PopoverContent` to 50
> in `src/index.css`") applied to frappe-ui 0.1.x, where overlays had no
> z-index. Those three rules are removed from `src/index.css`.

frappe-ui 1.x layers (from the 1.2.0 source):

| Tier | z-index | Used by |
|------|---------|---------|
| Table sticky header | `z-10` | `RowsTable` `thead` |
| In-page chrome | `z-20` – `z-30` | sticky toolbars, filter panels |
| App nav | `z-40` | sidebar / mobile bottom nav |
| Dialogs (frappe-ui) | `z-50` | Dialog overlay and panel |
| Menus and pickers (frappe-ui) | `z-[100]` | Menu, Dropdown, Popover, Combobox content |
| Toasts (frappe-ui) | its own fixed layer | ToastProvider |

A menu or a picker opened inside a dialog paints above the dialog, because its
layer is higher. The app sets none of these values.

Rules:
- Never give in-page chrome a z-index ≥ 50. If a toolbar needs to sit above the
  table, `z-20`/`z-30` is enough — `z-50` puts it level with open dialogs.
- Add no z rule for a frappe-ui overlay. If one paints behind app content, look
  for app chrome at `z ≥ 50` first.
- A custom (non-frappe-ui) overlay uses `z-50` if it acts as a dialog, and
  `z-[100]` if it acts as a menu.
- Don't add `relative z-*` to a container just to fix a child overlay — the
  overlay is teleported and won't inherit it.

## 3. Rounding scale (rounded design language)

> **Revision f017, 2026-12-03 (frappe-ui 1.x).** frappe-ui 1.x removed the
> radius aliases `rounded`, `rounded-sm/md/lg/xl/2xl` and uses a numbered
> scale. The frappe-ui codemod (`tokens-v2 --radius-only`) renamed every class:
> `rounded` → `rounded-4`, `rounded-md` → `rounded-5`, `rounded-lg` → `rounded-6`.
> The old table named `rounded-lg` and `rounded`.

| Element | Class |
|---------|-------|
| Cards, tables, modals, popovers, panels | `rounded-6` |
| Inputs, selects, buttons, **checkboxes** | `rounded-4` |
| Pills, tags, filter chips, status badges | `rounded-full` |

Native checkboxes must carry `rounded-4 border-gray-300 text-[var(--cs-accent)]
focus:ring-[var(--cs-accent)]` — square checkboxes break the language.

## 4. Icons — use the Button slots, never manual margins

frappe-ui `Button` aligns icons via the `iconLeft` / `iconRight` props (they fill
the `#prefix` / `#suffix` slots, vertically centered). Pass a lucide component:
```vue
<Button variant="outline" :icon-left="Columns" :icon-right="ChevronDown">View</Button>
```
Do **not** hand-place `<Icon :size="14" class="mr-1" />` inside the default slot —
it sits on the text baseline and looks misaligned. This was the toolbar bug.

## 5. Form controls — prefer frappe-ui over native

> **Revision f017, 2026-12-03 (frappe-ui 1.x).** frappe-ui 1.x removed
> `<Autocomplete>`, `<Input>` and the `frappe-ui/frappe` `<Link>`. The old
> text named those three.

- Link/reference selectors → the app's `<LinkField :doctype="...">`
  (`src/components/shared/LinkField.vue`). It wraps frappe-ui `<Combobox>` and
  routes through `search_link`, so it honors `get_query`. See CLAUDE.md "SPA API
  discipline".
- A picker over a fixed list → frappe-ui `<Combobox>` with `:options`.
- Buttons → frappe-ui `<Button>`. Inputs → frappe-ui `<TextInput>`.
- Native `<select>` / `<input>` are a last resort; if used, match the rounding +
  border + accent conventions above so they don't read as foreign.

## 6. Accent color

Single source: the `--cs-accent*` CSS variables on `:root` (set by the c004
ThemeController from `Cashew Settings.accent_color`). Reference them as
`var(--cs-accent)` or the `cs.accent` Tailwind color. Never hardcode the indigo
hex in a component.

**Charts amendment (f012 Decision 4, 2026-08-07).** Multi-series and categorical
charts need 8–10 distinct hues, which cannot be derived from a single accent
without producing muddy or low-contrast adjacent categories. Charts may
therefore use the curated
categorical ramp and the semantic income/expense/transfer colours defined in
`frontend/src/charts/palette.js`. That module is the *only* sanctioned
non-accent colour source in the SPA: the ramp lives in exactly one file, and no
chart or component may hardcode a hex outside it. The accent still governs
single-series charts, emphasis, selection and hover — and the ramp does **not**
retint when the user picks a non-indigo accent. Two traps: zrender does not
understand CSS `color-mix()`, so build every translucent chart fill with the
module's `alpha()` / `alphaToken()` helpers or it renders black silently; and
the ramp's dark column recorded in the f012 decisions is a forward asset, not a
deliverable — the SPA has no dark mode.

## 7. Density & spacing

- Section gaps: `space-y-3` / `space-y-4`. Card padding: `p-3` (compact rows) to
  `p-5` (modals).
- Tables are compact: `px-2 py-1.5` cells, `text-sm`, `text-xs` for secondary
  lines. Keep it scannable; don't inflate row height.

## 8. Affordance placement

Primary row actions are **visible at the row**, not hidden in a kebab. The kebab
holds only secondary/rare actions. (The "Fix" action on error rows is a
first-class red button on the row; the kebab keeps Re-validate / View JSON /
Open posted.)

---
*When a styling fix feels like it needs `!important`, a forced background, or a
z-index rule for a frappe-ui overlay — stop. It's almost certainly §2 (app chrome
at `z ≥ 50`) or §1 (mis-blamed transparency). Re-diagnose against this doc first.*
*(Revision f017, 2026-12-03: the old line said "a z-index above 50".)*
