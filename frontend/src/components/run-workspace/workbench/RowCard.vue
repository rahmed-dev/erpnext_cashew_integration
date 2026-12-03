<script setup>
import { Badge, Button, Checkbox } from 'frappe-ui';
import StatusPill from '@/components/shared/StatusPill.vue';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';
import RowKebabMenu from './RowKebabMenu.vue';
import { allocationChip } from './registries/allocation';

defineProps({
  row: { type: Object, required: true },
  selected: { type: Boolean, default: false },
  editable: { type: Boolean, default: true },
  pulse: { type: Boolean, default: false },
});
const emit = defineEmits(['select-toggle', 'row-action', 'row-click']);
</script>

<template>
  <article
    :class="[
      'relative rounded-6 border border-outline-gray-2 bg-surface-base p-3',
      row.validation_status === 'Error' && 'border-l-2 border-l-red-500',
      row.validation_status === 'Skipped' && 'border-l-2 border-l-amber-500',
      row.is_duplicate && 'opacity-60',
      pulse && 'animate-pulse-once',
    ]"
  >
    <!-- f017 c006: the card opens the drawer through a stretched button; each
         control after it is `relative`, so it sits above it. -->
    <Button
      variant="ghost"
      class="!absolute inset-0 !h-full !w-full !bg-transparent"
      :aria-label="`Open row ${row.row_idx}`"
      @click="emit('row-click', row)"
    />
    <header class="flex items-start gap-2">
      <Checkbox class="relative" :modelValue="selected" :aria-label="`Select row ${row.row_idx}`" @update:modelValue="() => emit('select-toggle', row.row_idx)" />
      <span class="text-xs text-gray-500 tabular-nums">#{{ row.row_idx }}</span>
      <span class="ml-auto inline-flex items-center gap-1">
        <StatusPill kind="row-validation" :value="row.validation_status" />
        <RowKebabMenu class="relative" :row="row" :editable="editable" @action="(p) => emit('row-action', p)" />
      </span>
    </header>

    <div class="mt-2 flex items-baseline justify-between gap-2">
      <div class="text-sm text-gray-900 truncate min-w-0">{{ row.raw_account || '—' }}</div>
      <div class="text-right shrink-0">
        <AmountDisplay :amount="row.base_amount" :currency="row.company_currency || 'PKR'" :signed="true" />
        <div
          v-if="row.source_currency && row.source_currency !== (row.company_currency || 'PKR')"
          class="text-xs text-gray-500"
        >
          <AmountDisplay :amount="row.raw_amount" :currency="row.source_currency" />
        </div>
      </div>
    </div>

    <div class="mt-1.5 flex items-center gap-2 text-xs text-gray-500">
      <span>{{ row.txn_date || '—' }}</span>
      <StatusPill v-if="row.txn_type" kind="txn-type" :value="row.txn_type" />
      <span v-if="row.category" class="truncate min-w-0">· {{ row.category }}</span>
    </div>

    <p v-if="row.validation_error_message" class="text-xs text-red-700 mt-1 line-clamp-2">{{ row.validation_error_message }}</p>

    <div
      v-if="(editable && row.validation_status === 'Error') || allocationChip(row) || (row._allocation?.eligible && !row.posted_docname)"
      class="mt-2 flex flex-wrap items-center gap-2"
    >
      <Button v-if="editable && row.validation_status === 'Error'" class="relative" variant="subtle" theme="red" size="sm" @click="emit('row-action', { action: 'fix', row })">Fix this row</Button>
      <Button
        v-if="row._allocation?.eligible && !row.posted_docname"
        class="relative"
        variant="subtle"
        size="sm"
        label="Allocate"
        @click="emit('row-action', { action: 'allocate', row })"
      />
      <Badge v-if="allocationChip(row)" class="relative rounded-full" :theme="allocationChip(row).theme" :label="allocationChip(row).label" />
    </div>
  </article>
</template>
