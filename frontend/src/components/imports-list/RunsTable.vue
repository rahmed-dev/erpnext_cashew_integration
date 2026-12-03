<script setup>
/*
 * RunsTable — f017 c006: the Imports list on the frappe-ui list
 * (frappe-ui/list). A row opens its run and also holds the kebab, so each row
 * is static with a stretched transparent button; the kebab gets `relative` to
 * sit above it (frappe-ui list docs, "Clickable rows with buttons").
 */
import { useRouter } from 'vue-router';
import { Button } from 'frappe-ui';
import { List, ListHeader, ListHeaderCell, ListHeaderCellSort, ListRows, ListRow, ListCell } from 'frappe-ui/list';
import SkeletonBlock from '@/components/shared/SkeletonBlock.vue';
import StatusPill from '@/components/shared/StatusPill.vue';
import DateRange from '@/components/shared/DateRange.vue';
import RowKebabMenu from './RowKebabMenu.vue';

const props = defineProps({
  rows: { type: Array, required: true },
  loading: { type: Boolean, default: false },
  sort: { type: Object, required: true },
  pulseMap: { type: Object, default: () => ({}) },
});
const emit = defineEmits(['sort', 'action']);

const router = useRouter();

const COLUMNS = [
  { key: 'name',         label: 'Run',     sortable: false, track: '12.5rem' },
  { key: 'status',       label: 'Status',  sortable: true,  track: '9rem' },
  { key: 'company',      label: 'Company', sortable: false, track: 'minmax(6rem,1fr)' },
  { key: 'period_start', label: 'Period',  sortable: true,  track: '9.5rem' },
  { key: 'rows_total',   label: 'Total',   sortable: false, track: '3.5rem', right: true },
  { key: 'rows_valid',   label: 'Valid',   sortable: false, track: '3.5rem', right: true },
  { key: 'rows_failed',  label: 'Failed',  sortable: false, track: '3.5rem', right: true },
  { key: 'rows_posted',  label: 'Posted',  sortable: false, track: '3.5rem', right: true },
  { key: 'rows_skipped', label: 'Skipped', sortable: false, track: '3.75rem', right: true },
  { key: 'modified',     label: 'Updated', sortable: true,  track: '7.75rem' },
];
const TRACKS = [...COLUMNS.map((c) => c.track), '2.5rem'];

function toggleSort(col) {
  if (props.sort.column === col.key) {
    emit('sort', { column: col.key, dir: props.sort.dir === 'asc' ? 'desc' : 'asc' });
  } else {
    emit('sort', { column: col.key, dir: 'desc' });
  }
}

function open(row) { router.push(`/runs/${row.name}`); }

function formatModified(s) {
  if (!s) return '—';
  const d = new Date(s.replace(' ', 'T'));
  if (Number.isNaN(+d)) return s;
  return d.toLocaleString('en-PK', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
}
</script>

<template>
  <div class="overflow-x-auto rounded-6 border border-outline-gray-2 bg-surface-base">
    <List :columns="TRACKS" class="min-w-max list-row-px-3" divider="full">
      <ListHeader class="bg-surface-gray-1">
        <template v-for="c in COLUMNS" :key="c.key">
          <ListHeaderCellSort
            v-if="c.sortable"
            :direction="sort.column === c.key ? sort.dir : null"
            @click="toggleSort(c)"
          >{{ c.label }}</ListHeaderCellSort>
          <ListHeaderCell v-else :class="c.right ? 'justify-end' : ''">{{ c.label }}</ListHeaderCell>
        </template>
        <ListHeaderCell aria-label="Actions" />
      </ListHeader>

      <div v-if="loading && !rows.length" class="space-y-3 p-3">
        <SkeletonBlock v-for="i in 5" :key="`sk-${i}`" class="h-4" />
      </div>
      <ListRows v-else :items="rows" row-key="name" v-slot="{ item: row, value }">
        <ListRow :value="value" class="hover:bg-surface-gray-1" :class="pulseMap[row.name] ? 'animate-pulse-once' : ''">
          <Button
            variant="ghost"
            class="!absolute inset-0 !h-full !w-full !bg-transparent rounded-none"
            :aria-label="`Open ${row.name}`"
            @click="open(row)"
          />
          <ListCell class="whitespace-nowrap text-sm font-medium tabular-nums text-ink-gray-9" :title="row.name">{{ row.name }}</ListCell>
          <ListCell class="gap-1.5">
            <StatusPill kind="run-status" :value="row.status" size="sm" />
            <StatusPill v-if="row.source_type" kind="source-type" :value="row.source_type" size="sm" />
          </ListCell>
          <ListCell class="text-sm text-ink-gray-7"><span class="truncate">{{ row.company || '—' }}</span></ListCell>
          <ListCell class="text-sm"><DateRange :start="row.period_start" :end="row.period_end" /></ListCell>
          <ListCell class="justify-end text-sm tabular-nums">{{ row.rows_total ?? '—' }}</ListCell>
          <ListCell class="justify-end text-sm tabular-nums">{{ row.rows_valid ?? '—' }}</ListCell>
          <ListCell class="justify-end text-sm tabular-nums text-ink-red-4">{{ row.rows_failed ?? '—' }}</ListCell>
          <ListCell class="justify-end text-sm tabular-nums">{{ row.rows_posted ?? '—' }}</ListCell>
          <ListCell class="justify-end text-sm tabular-nums text-ink-gray-5">{{ row.rows_skipped ?? '—' }}</ListCell>
          <ListCell class="whitespace-nowrap text-xs text-ink-gray-5">{{ formatModified(row.modified) }}</ListCell>
          <ListCell class="justify-end">
            <RowKebabMenu class="relative" :row="row" @action="(e) => emit('action', e)" />
          </ListCell>
        </ListRow>
      </ListRows>
    </List>
  </div>
</template>
