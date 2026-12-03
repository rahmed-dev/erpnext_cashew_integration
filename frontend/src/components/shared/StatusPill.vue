<script setup>
// f017 c006 — every status pill is a frappe-ui Badge; the tables map a value
// to its label and Badge theme.
import { Badge } from 'frappe-ui';

const props = defineProps({
  kind: { type: String, required: true }, // 'run-status' | 'row-validation' | 'row-revert' | 'txn-type' | 'source-type'
  value: { type: String, required: true },
  size: { type: String, default: 'md' },  // 'sm' | 'md'
  pulse: { type: Boolean, default: false },
});

const TABLES = {
  'run-status': {
    Draft:           { label: 'Draft',         theme: 'gray' },
    Parsed:          { label: 'Parsed',        theme: 'blue' },
    Validated:       { label: 'Validated',     theme: 'blue' },
    // In-flight states: blue, the frappe-ui Badge has no accent theme.
    Queued:          { label: 'Queued',        theme: 'blue' },
    Processing:      { label: 'Processing',    theme: 'blue', pulse: true },
    Completed:       { label: 'Completed',     theme: 'green' },
    Failed:          { label: 'Failed',        theme: 'red' },
    Cancelled:       { label: 'Cancelled',     theme: 'gray' },
    Reverting:       { label: 'Reverting',     theme: 'amber', pulse: true },
    Reverted:        { label: 'Reverted',      theme: 'amber' },
    'Revert-Failed': { label: 'Revert Failed', theme: 'red' },
  },
  'row-validation': {
    Valid:   { label: 'Valid',   theme: 'green' },
    Error:   { label: 'Error',   theme: 'red' },
    Skipped: { label: 'Skipped', theme: 'gray' },
  },
  // Fixed hues, not accent: these encode "is my ledger still what this row claims",
  // which must read the same under every accent preset. Split by severity —
  // red means the GL is gone and the row still claims it, blue/gray mean the app
  // corrected itself on purpose and the row is accounted for.
  'row-revert': {
    Reverted:               { label: 'Reverted',       theme: 'amber' },
    'Revert-Failed':        { label: 'Revert Failed',  theme: 'red' },
    'Cancelled Externally': { label: 'Cancelled Outside', theme: 'red' },
    'Deleted Externally':   { label: 'Deleted Outside',   theme: 'red' },
    Resynced:               { label: 'Resynced',       theme: 'blue' },
    Superseded:             { label: 'Superseded',     theme: 'gray' },
    // Red: the replacement posted but the original could not be cancelled, so the
    // transaction is in the ledger twice. Louder than any other revert state.
    'Supersede-Failed':     { label: 'Supersede Failed', theme: 'red' },
  },
  'txn-type': {
    Income:              { label: 'Income',             theme: 'green' },
    Expense:             { label: 'Expense',            theme: 'red' },
    Transfer:            { label: 'Transfer',           theme: 'gray' },
    'External Transfer': { label: 'External Transfer',  theme: 'gray' },
    Adjustment:          { label: 'Adjustment',         theme: 'amber' },
    'Loan Receivable':   { label: 'Loan Receivable',    theme: 'violet' },
    'Loan Payable':      { label: 'Loan Payable',       theme: 'violet' },
  },
  // Fixed hues: CSV and SQLite render side by side and must stay distinct.
  'source-type': {
    CSV:    { label: 'CSV',    theme: 'gray' },
    SQLite: { label: 'SQLite', theme: 'violet' },
  },
};

function entry() {
  const table = TABLES[props.kind] || {};
  return table[props.value] || { label: props.value, theme: 'gray' };
}
</script>

<template>
  <Badge
    v-if="entry().label"
    :theme="entry().theme"
    variant="subtle"
    :size="size === 'sm' ? 'sm' : 'md'"
    :label="entry().label"
    :class="(pulse || entry().pulse) ? 'animate-pulse' : ''"
    :aria-label="`${kind}: ${entry().label}`"
  />
</template>
