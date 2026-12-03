<script setup>
import { computed, ref } from 'vue';
import { Button } from 'frappe-ui';
import { List, ListHeader, ListHeaderCell, ListRows, ListRow, ListCell } from 'frappe-ui/list';
import StatusPill from '@/components/shared/StatusPill.vue';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';

const props = defineProps({
  rows: { type: Array, default: () => [] },
  currency: { type: String, default: 'PKR' },
});

const PAGE_SIZE = 25;
// f017 c006: column widths of the frappe-ui list grid.
const TRACKS = ['3rem', '6.5rem', '9rem', '9rem', '8rem', '10rem', 'minmax(12rem,1fr)'];
const page = ref(0);

const totalPages = computed(() => Math.max(1, Math.ceil(props.rows.length / PAGE_SIZE)));
const pageRows = computed(() => props.rows.slice(page.value * PAGE_SIZE, (page.value + 1) * PAGE_SIZE));

function prev() { if (page.value > 0) page.value -= 1; }
function next() { if (page.value < totalPages.value - 1) page.value += 1; }

// A row is foreign when its source currency differs from the company currency.
function isForeign(r) {
  return !!r.source_currency && r.source_currency !== props.currency;
}

</script>

<template>
  <div class="overflow-x-auto rounded-6 border border-outline-gray-2 bg-surface-base">
    <List :columns="TRACKS" class="min-w-max list-row-px-3" divider="full">
      <ListHeader class="bg-surface-gray-1">
        <ListHeaderCell class="justify-end">#</ListHeaderCell>
        <ListHeaderCell>Date</ListHeaderCell>
        <ListHeaderCell>Account</ListHeaderCell>
        <ListHeaderCell class="justify-end">Amount</ListHeaderCell>
        <ListHeaderCell>Type</ListHeaderCell>
        <ListHeaderCell>Category</ListHeaderCell>
        <ListHeaderCell>Note</ListHeaderCell>
      </ListHeader>
      <ListRows :items="pageRows" row-key="row_idx" v-slot="{ item: r, value }">
        <ListRow :value="value">
          <ListCell class="justify-end tabular-nums text-ink-gray-5">{{ r.row_idx }}</ListCell>
          <ListCell class="text-sm">{{ r.txn_date || '—' }}</ListCell>
          <ListCell class="text-sm"><span class="truncate" :title="r.raw_account">{{ r.raw_account || '—' }}</span></ListCell>
          <ListCell class="justify-end">
            <div class="text-right">
              <!-- Primary: the original figure in its own currency (PKR rows = company currency). -->
              <AmountDisplay :amount="r.raw_amount" :currency="r.source_currency || currency" :signed="true" />
              <!-- Foreign rows: show the company-currency value beneath, or why it isn't known yet. -->
              <div v-if="isForeign(r)" class="mt-0.5 text-xs text-ink-gray-5">
                <template v-if="r.base_amount">
                  ≈ <AmountDisplay :amount="r.base_amount" :currency="currency" />
                </template>
                <template v-else-if="r.txn_type === 'Transfer'">
                  {{ currency }} value set at posting
                </template>
                <template v-else>
                  {{ currency }} rate pending
                </template>
              </div>
            </div>
          </ListCell>
          <ListCell>
            <StatusPill v-if="r.txn_type" kind="txn-type" :value="r.txn_type" />
            <span v-else class="text-ink-gray-4">—</span>
          </ListCell>
          <ListCell>
            <div class="min-w-0">
              <div class="truncate text-sm">{{ r.category || '—' }}</div>
              <div v-if="r.sub_category" class="truncate text-xs text-ink-gray-5">{{ r.sub_category }}</div>
            </div>
          </ListCell>
          <ListCell class="text-sm"><span class="truncate" :title="r.note">{{ r.note || '' }}</span></ListCell>
        </ListRow>
      </ListRows>
    </List>
    <div class="flex items-center justify-between border-t px-3 py-2 text-sm text-ink-gray-5">
      <span>Page {{ page + 1 }} of {{ totalPages }} · {{ rows.length }} rows</span>
      <div class="flex gap-1">
        <Button variant="ghost" size="sm" label="Previous" :disabled="page === 0" @click="prev" />
        <Button variant="ghost" size="sm" label="Next" :disabled="page >= totalPages - 1" @click="next" />
      </div>
    </div>
  </div>
</template>
