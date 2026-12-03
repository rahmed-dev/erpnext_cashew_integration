# c001 error-guide-and-run-counter

Covers: 5, 9
Change: extend
After: none

## Outcome
The server holds a plain-language guide for every row error code the importer sets, and a
whitelisted method returns it to the SPA. A patch raises the run naming counter to the
highest existing run number of each year, so a new run no longer fails with
`DuplicateEntryError`. `row_explorer_set_account` no longer clears a "Cashew account not
mapped" code, so a row-only account pick cannot make such a row Valid (q1, Riz 2026-12-03).

## Files
- cashew_integration/importer/error_guide.py: the guide table and its reader (new)
- cashew_integration/api.py: `get_validation_error_guide` beside `get_import_row_field_guide` (extend)
- cashew_integration/api.py: `row_explorer_set_account` keeps the two account-mapping codes (extend)
- cashew_integration/patches/v1_0/raise_import_run_series.py: the counter patch (new)
- cashew_integration/patches.txt: the patch line under `[post_model_sync]` (extend)

Layout: `cashew_integration/cashew_integration/AGENTS.md`. The app keeps every SPA endpoint in the root `api.py` and the importer helpers in
`importer/` (`field_guide.py` is the model for `error_guide.py`); this spec follows that.

## Functions
- `error_guide.ERROR_GUIDE: dict[str, dict]`: one entry per row code. Keys of an entry:
  `title` (str, 2 to 5 words), `what` (str, what is wrong, one or two plain sentences, no
  code name), `todo` (str, what the user does, imperative), `control` (one of `account`,
  `external`, `party`, `mapping`, `none`).
- `error_guide.FALLBACK: dict`: the same keys, for a code with no entry: title "Row
  error", what "The importer could not use this row. The message below gives the
  reason.", todo "Read the message, fix the cause, then Validate again.", control `none`.
- `error_guide.build_error_guide() -> dict`: `{"codes": ERROR_GUIDE, "fallback": FALLBACK}`.
- `api.get_validation_error_guide() -> dict`: `@frappe.whitelist(methods=["GET"])`. First line
  `frappe.has_permission("Cashew Import Run", "read", throw=True)`, then returns
  `build_error_guide()`. No document data.
- `api.row_explorer_set_account` (existing, guard added): new module constant
  `_MAPPING_ONLY_CODES = {"CASHEW_ACCOUNT_NOT_MAPPED", "EXTERNAL_ACCOUNT_NOT_MAPPED"}`.
  In step 2, a target row whose `validation_error_code` is in that set is not reset and
  not passed to the write-back of step 3: it keeps its status, code and message. Its
  `resolved_account` / `resolved_external_account` override is still written. Why: the
  queue check never reads `resolved_erp_account` or `resolved_external_account`, so a
  reset turned the row Valid with no ERP account, and the worker failed it mid-post
  (`importer/posting.py`). Only Validate Import, after a mapping in the Unmapped panel,
  clears these codes. The guard serves the SPA dialog and the Desk row explorer, which
  both call this method.
- `raise_import_run_series.execute()`: reads all `Cashew Import Run` names with
  `frappe.get_all(..., pluck="name")`. Keeps names that match
  `^(CASHEW-IMPORT-\d{4}-)(\d{6})$`; groups them by the prefix; takes the highest number
  per prefix. For each prefix: `series = NamingSeries(prefix + ".######")`;
  `current = series.get_current_value()`; when `current < highest`,
  `series.update_counter(highest)`. Prints one line per prefix: prefix, old value, new
  value or "unchanged", and the count of raised prefixes at the end.

The code table (20 codes; the setter of each code stays its owner):

| Code | Set in | control |
|---|---|---|
| MISSING_DATE, MISSING_AMOUNT, MISSING_CATEGORY, INVALID_INCOME_FLAG | `importer/parser.py` | none |
| SQL_MASTER_UNRESOLVED | `importer/sqlite_reader.py` | none |
| CASHEW_ACCOUNT_NOT_MAPPED, EXTERNAL_ACCOUNT_NOT_MAPPED | `importer/mapping.py` | mapping |
| MAPPING_NOT_FOUND | `importer/validation.py` | mapping |
| INVALID_ACCOUNT_TYPE | `validation.py` | account |
| GROUP_ACCOUNT | `validation.py` | account |
| CATEGORY_ACCOUNT_CLASS_MISMATCH | `validation.py`, `api.py` | none |
| PARTY_MISSING, LOAN_PARTY_MISSING | `validation.py` | party |
| EXCHANGE_RATE_MISSING, EXCHANGE_RATE_INVALID | `validation.py` | none |
| TRANSFER_PAIR_INCOMPLETE | `validation.py`, `api.py`, `parser.py`, `worker.py` | none |
| TRANSFER_JV_IMBALANCE, TRANSFER_RATE_UNAVAILABLE | `importer/posting.py` | none |
| RESYNC_PERIOD_CLOSED | `importer/resync.py` | none |
| POSTING_ERROR | `importer/worker.py` (fallback code) | none |

Text rules for `todo` when `control` is `none`: name the place to fix it (the Cashew app
for a parser code, Currency Exchange for a rate, the date window of the run for an unpaired
transfer, the Accounting Period for a closed period), then "Validate again". For `mapping`:
"Map it once in the Unmapped panel; every row with the same {category or account} is fixed
with it." For GROUP_ACCOUNT, `todo` says to pick a posting (leaf) account, and adds: "If the group
account comes from the Cashew Account Mapping, change the mapping on Desk instead."
CATEGORY_ACCOUNT_CLASS_MISMATCH is `none` because the check reads the category mapping's
`default_account`, not the row's account (`importer/validation.py:119-129`); its `todo`
points to Desk > Cashew Category Mapping (an Income category needs an Income account).

## Data
Reads `Cashew Import Run.name`. Writes the standard `Series` rows (`name`, `current`) for
prefixes `CASHEW-IMPORT-YYYY-` only. No DocType change, no new field.

## Hooks
None. One line in `patches.txt` under `[post_model_sync]`:
`cashew_integration.patches.v1_0.raise_import_run_series`.

## Permissions
- `get_validation_error_guide`: logged-in user with read on Cashew Import Run (the same gate
  as `get_import_row_field_guide`); `throw=True` gives 403 otherwise. Returns static text
  only. Not `allow_guest`.
- The patch runs at migrate as Administrator; no user input.

## Errors
- `row_explorer_set_account` on a row with a mapping-only code returns that row in
  `updated` with its code unchanged; no error. The c004 dialog shows no Save for these
  codes, so only the Desk row explorer or a direct call meets this path.
- The guide method has no failure path besides the permission check.
- The patch only raises a counter, never lowers it, so a second run prints "unchanged" for
  each prefix and writes nothing. A name that does not match the pattern (a renamed run) is
  skipped and counted in the output.
- The patch runs once per site (Patch Log). A database restored later without its `Series`
  rows can lose the counter again; then the c002 toast shows the duplicate error, and
  `bench execute cashew_integration.patches.v1_0.raise_import_run_series.execute` repairs it.

## Platform premises
- `NamingSeries.update_counter` inserts the `Series` row when missing, then sets `current`:
  `frappe/model/naming.py:124-134`.
- `NamingSeries.get_current_value` returns 0 when the row is missing:
  `frappe/model/naming.py:136-138` (`cint(None)` is 0).
- The run name comes from `autoname: "CASHEW-IMPORT-.YYYY.-.######"`:
  `cashew_integration/cashew_integration/doctype/cashew_import_run/cashew_import_run.json:3`.
- On `rahmed.dev` (production, `personal-bench`) no `Series` row starts with `CASHEW` while 16 runs exist up to
  `CASHEW-IMPORT-2026-000018` (read 2026-12-03 with `bench --site rahmed.dev execute
  frappe.db.sql`); `rahmed.local` shows the same gap.

## Screens
None. c004 shows the guide.

## Impact

### Touch points
| Consumer | Where | Breaks if |
|---|---|---|
| New run insert | `frontend/src/components/run-workspace/sections/UploadSection.vue:47` (`frappe.client.insert`) | the counter is set lower than an existing run |
| Desk new run | Cashew Import Run form | same |
| SPA fix dialog (c004) | `ValidationFixModal.vue` | the guide shape changes |
| Desk row explorer | `cashew-row-explorer` page, account picker | it expects a mapping-only code to clear |

### Frappe blast radius
- **Server:** one new whitelisted method; a guard in `row_explorer_set_account`; no `doc_events`, no controller change, no job.
- **Client:** c004 calls the new method. No Desk script.
- **Metadata:** none.
- **Data:** the `Series` rows of `CASHEW-IMPORT-YYYY-` only. No row of any DocType changes.
- **Tests:** none cover naming today.

### Migration
The patch above. It writes the counter only; it prints the old and new value per prefix.

### Reversibility
reversible (a raised counter only skips unused numbers).

### Not changing
- Any message text in the importer, and which code each check sets.
- `get_import_row_field_guide` and `field_guide.py`.
- The naming rule of Cashew Import Run.

## Tests
`cashew_integration/tests/test_error_guide.py`:
- Every entry of `ERROR_GUIDE` has the four keys, non-empty text, and a `control` from the
  allowed set (item 9).
- An `ast` scan of `cashew_integration/importer/*.py` and `cashew_integration/api.py`
  collects each string constant in `UPPER_SNAKE` form passed to `set_row_validation_error`, `_error`,
  `_refuse_pair` or used as the `or "..."` fallback of `validation_error_code`; every such
  code has a guide entry. A short `NOT_ROW_CODES` set in the test lists the file-level and
  run-level titles the scan may meet (`FILE_*`, `SQL_FILE_UNREADABLE`,
  `SQL_DATE_WINDOW_INVALID`, `RUN_CONFIG_MISSING`, `RUN_BLOCKED_BY_ROW_ERRORS`,
  `BUDGET_REOCCURRENCE_UNKNOWN`, `UNKNOWN_ERROR`). A new row code fails the test until it
  gets an entry (item 9, drift guard).
- `get_validation_error_guide` as a user without read on Cashew Import Run raises
  `frappe.PermissionError`.

`cashew_integration/tests/test_run_series.py`:
- A missing `Series` row with runs up to number 18: the patch sets `current` to 18, and the
  next new run is named `...000019` (item 5).
- A `Series` row at 30 with runs up to 18: the patch leaves 30.
- A second run of the patch changes nothing.

`cashew_integration/tests/test_error_guide.py` (guard):
- A row with CASHEW_ACCOUNT_NOT_MAPPED and one with EXTERNAL_ACCOUNT_NOT_MAPPED: a call to
  `row_explorer_set_account` with an account keeps status Error and the code. A row with
  GROUP_ACCOUNT in the same call still clears when the account is a leaf.

## Tasks
- [x] `importer/error_guide.py` with the 20 entries, `FALLBACK` and `build_error_guide`
- [x] `get_validation_error_guide` in `api.py` with its permission check
- [x] guard `_MAPPING_ONLY_CODES` in `row_explorer_set_account`
- [x] `patches/v1_0/raise_import_run_series.py` and its line in `patches.txt`
- [ ] on the dev site (`~/benches/v16`, site `rahmed.dev`, never `personal-bench`):
      `bench --site rahmed.dev migrate`; read the printed counts; insert a run in the SPA
      and check its name
