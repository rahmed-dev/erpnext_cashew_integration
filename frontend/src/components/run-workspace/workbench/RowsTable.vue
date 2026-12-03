<script setup>
/*
 * RowsTable — f017 c006: the workbench table on the frappe-ui list
 * (frappe-ui/list). Each column's width is its `track` in the column registry.
 *
 * A row opens the drawer on click and also holds controls (checkbox, party
 * edit, Fix, kebab). A row cannot be a button and hold buttons, so each row is
 * static with a stretched transparent button under the controls; every control
 * gets `relative` to sit above it (frappe-ui list docs, "Clickable rows with
 * buttons"). The list's own `selectable` is not used: it turns a row click into
 * a toggle, and the workbench keeps its own selection Set and events.
 */
import { computed } from 'vue';
import { Badge, Button, Checkbox } from 'frappe-ui';
import { List, ListHeader, ListHeaderCell, ListHeaderCellSort, ListRows, ListRow, ListCell } from 'frappe-ui/list';
import { colDef } from './registries/columns';

import StatusPill from '@/components/shared/StatusPill.vue';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';
import InlinePartyEdit from './InlinePartyEdit.vue';
import RowKebabMenu from './RowKebabMenu.vue';
import { allocationChip } from './registries/allocation';
import { ExternalLink } from 'lucide-vue-next';

const props = defineProps({
  rows: { type: Array, default: () => [] },
  visibleColumns: { type: Array, required: true },
  selected: { type: Set, default: () => new Set() },
  editable: { type: Boolean, default: true },
  runName: { type: [String, null], default: null },
  sort: { type: [Object, null], default: null },
  recentPatches: { type: Set, default: () => new Set() },
  filtered: { type: Boolean, default: false },
});
const emit = defineEmits(['select-toggle', 'select-all', 'row-action', 'row-click', 'sort', 'row-saved', 'clear-filters']);

const allSelected = computed(() => props.rows.length > 0 && props.rows.every((r) => props.selected.has(r.row_idx)));
const someSelected = computed(() => !allSelected.value && props.rows.some((r) => props.selected.has(r.row_idx)));

const columns = computed(() => props.visibleColumns.map((cid) => colDef(cid)?.track || '8rem'));

function header(id) { return colDef(id); }

function cellClass(col) {
  return [
    col.align === 'right' && 'justify-end text-right',
    col.tabular && 'tabular-nums',
    'text-sm',
  ];
}

function rowClass(row) {
  return [
    'hover:bg-surface-gray-1',
    row.validation_status === 'Error' && 'border-l-2 border-l-red-500',
    row.validation_status === 'Skipped' && 'border-l-2 border-l-amber-500',
    row.is_duplicate && 'opacity-60',
    props.recentPatches.has(row.row_idx) && 'animate-pulse-once',
  ];
}

function sortDirection(cid) {
  return props.sort?.column === cid ? props.sort.dir : null;
}

function toggleSort(col) {
  if (!col.sortable) return;
  if (props.sort?.column === col.id) {
    emit('sort', { column: col.id, dir: props.sort.dir === 'asc' ? 'desc' : null });
  } else {
    emit('sort', { column: col.id, dir: 'asc' });
  }
}
</script>

<template>
  <div class="overflow-x-auto rounded-6 border border-outline-gray-2 bg-surface-base">
    <List :columns="columns" class="min-w-max list-row-px-2" divider="full">
      <ListHeader class="bg-surface-gray-1">
        <template v-for="cid in visibleColumns" :key="cid">
          <ListHeaderCell v-if="header(cid)?.renderer === 'select-checkbox'">
            <Checkbox
              :modelValue="allSelected"
              :indeterminate="someSelected"
              aria-label="Select all rows"
              @update:modelValue="() => emit('select-all', !allSelected)"
            />
          </ListHeaderCell>
          <ListHeaderCellSort
            v-else-if="header(cid)?.sortable"
            :direction="sortDirection(cid)"
            :align="header(cid)?.align === 'right' ? 'end' : 'start'"
            @click="toggleSort(header(cid))"
          >{{ header(cid)?.header }}</ListHeaderCellSort>
          <ListHeaderCell v-else>{{ header(cid)?.header }}</ListHeaderCell>
        </template>
      </ListHeader>

      <ListRows :items="rows" row-key="row_idx" v-slot="{ item: row, value }">
        <ListRow :value="value" :class="rowClass(row)">
          <Button
            variant="ghost"
            class="!absolute inset-0 !h-full !w-full !bg-transparent rounded-none"
            :aria-label="`Open row ${row.row_idx}`"
            @click="emit('row-click', row)"
          />
          <ListCell
            v-for="cid in visibleColumns"
            :key="cid"
            :class="cellClass(header(cid))"
          >
            <template v-if="header(cid).renderer === 'select-checkbox'">
              <Checkbox
                class="relative"
                :modelValue="selected.has(row.row_idx)"
                :aria-label="`Select row ${row.row_idx}`"
                @update:modelValue="() => emit('select-toggle', row.row_idx)"
              />
            </template>
            <template v-else-if="header(cid).renderer === 'validation-pill'">
              <StatusPill kind="row-validation" :value="row.validation_status" />
            </template>
            <template v-else-if="header(cid).renderer === 'type-pill'">
              <StatusPill v-if="row.txn_type" kind="txn-type" :value="row.txn_type" />
              <span v-else class="text-ink-gray-4">—</span>
            </template>
            <template v-else-if="header(cid).renderer === 'date-short'">
              {{ row.txn_date || '—' }}
            </template>
            <div v-else-if="header(cid).renderer === 'amount-signed'" class="text-right">
              <AmountDisplay :amount="row.base_amount" :currency="row.company_currency || 'PKR'" :signed="true" />
              <div
                v-if="row.source_currency && row.source_currency !== (row.company_currency || 'PKR')"
                class="text-xs text-ink-gray-5"
                :title="`Original amount in ${row.source_currency}`"
              >
                <AmountDisplay :amount="row.raw_amount" :currency="row.source_currency" />
              </div>
            </div>
            <div v-else-if="header(cid).renderer === 'category-with-sub'" class="min-w-0">
              <div class="truncate text-sm">{{ row.category || '—' }}</div>
              <div v-if="row.sub_category" class="truncate text-xs text-ink-gray-5">{{ row.sub_category }}</div>
            </div>
            <template v-else-if="header(cid).renderer === 'truncated'">
              <!-- f017: most Cashew rows have no title; show the note in gray then. -->
              <span v-if="cid === 'title' && !row.title && row.note" class="line-clamp-2 text-ink-gray-5" :title="row.note">{{ row.note }}</span>
              <span v-else class="line-clamp-2" :title="row[header(cid).field]">{{ row[header(cid).field] || '' }}</span>
            </template>
            <template v-else-if="header(cid).renderer === 'error-text'">
              <span class="text-xs text-red-700 line-clamp-2" :title="row.validation_error_message">{{ row.validation_error_message || '' }}</span>
            </template>
            <template v-else-if="header(cid).renderer === 'party-edit'">
              <InlinePartyEdit class="relative" :row="row" :run-name="runName" :editable="editable" @saved="emit('row-saved')" />
            </template>
            <template v-else-if="header(cid).renderer === 'posted-link'">
              <a
                v-if="row.posted_docname"
                class="relative inline-flex items-center gap-1 text-xs text-ink-blue-link hover:underline"
                :href="`/app/${(row.posted_doctype || '').toLowerCase().replace(/ /g, '-')}/${row.posted_docname}`"
                target="_blank"
              >
                {{ row.posted_docname }}
                <ExternalLink :size="11" />
              </a>
              <span v-else class="text-ink-gray-4">—</span>
            </template>
            <template v-else-if="header(cid).renderer === 'revert-pill'">
              <span v-if="!row.revert_status" class="text-ink-gray-4">—</span>
              <!-- Shared pill, not a local class map: the local one keyed off
                   'Failed' and 'Pending', which are not values this field can hold
                   (the doctype has Reverted / Revert-Failed / Cancelled Externally /
                   Deleted Externally / Resynced / Superseded), so every real state
                   but 'Reverted' rendered unstyled. -->
              <span v-else :title="row.revert_error">
                <StatusPill kind="row-revert" :value="row.revert_status" />
              </span>
            </template>
            <template v-else-if="header(cid).renderer === 'row-kebab'">
              <div class="flex items-center justify-end gap-1">
                <Badge
                  v-if="allocationChip(row)"
                  class="relative rounded-full"
                  :theme="allocationChip(row).theme"
                  :label="allocationChip(row).label"
                />
                <Button
                  v-if="row._allocation?.eligible && !row.posted_docname"
                  variant="subtle"
                  size="sm"
                  label="Allocate"
                  class="relative"
                  @click="emit('row-action', { action: 'allocate', row })"
                />
                <Button
                  v-if="editable && row.validation_status === 'Error'"
                  variant="subtle"
                  theme="red"
                  size="sm"
                  label="Fix"
                  class="relative"
                  @click="emit('row-action', { action: 'fix', row })"
                />
                <RowKebabMenu class="relative" :row="row" :editable="editable" @action="(p) => emit('row-action', p)" />
              </div>
            </template>
            <template v-else>
              <span :class="header(cid).tabular ? 'tabular-nums' : ''">{{ row[header(cid).field] ?? '—' }}</span>
            </template>
          </ListCell>
        </ListRow>
      </ListRows>
      <div v-if="rows.length === 0" class="flex flex-col items-center gap-2 px-3 py-6 text-sm text-ink-gray-5">
        <p>{{ filtered ? 'No rows match the current filters.' : 'This run has no rows.' }}</p>
        <Button v-if="filtered" variant="subtle" label="Clear filters" @click="emit('clear-filters')" />
      </div>
    </List>
  </div>
</template>
