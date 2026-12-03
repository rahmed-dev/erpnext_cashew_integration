<script setup>
/*
 * AllocationModal — f008 c003: a row pays open invoices or loan entries.
 *
 * The server owns every figure: `row_open_documents` gives the documents, the
 * row amount and the current lines, all in the party account currency, and
 * `set_row_allocations` checks and saves. The client adds the typed amounts for
 * the live total and advance only; an amount above a limit is a hint that
 * disables Save, not a gate.
 */
import { ref, computed, watch } from 'vue';
import { Alert, Badge, Button, Dialog, TextInput, frappeRequest, toast } from 'frappe-ui';
import { List, ListHeader, ListHeaderCell, ListRows, ListRow, ListCell } from 'frappe-ui/list';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';

const props = defineProps({
  open: { type: Boolean, default: false },
  row: { type: [Object, null], default: null },
  runName: { type: String, required: true },
});
const emit = defineEmits(['update:open', 'saved']);

const view = ref(null);
const amounts = ref({});
const loading = ref(false);
const saving = ref(false);
const loadError = ref('');
const saveError = ref('');

const TOLERANCE = 0.005;

async function load() {
  if (!props.row?.name) return;
  loading.value = true;
  loadError.value = '';
  saveError.value = '';
  view.value = null;
  try {
    const data = await frappeRequest({
      url: 'cashew_integration.api.row_open_documents',
      method: 'GET',
      params: { row_name: props.row.name },
    });
    view.value = data;
    const next = {};
    for (const d of data.documents || []) next[d.reference_name] = '';
    for (const a of data.allocations || []) next[a.reference_name] = String(a.allocated_amount ?? '');
    amounts.value = next;
  } catch (e) {
    loadError.value = e?.messages?.join(' ') || e?.message || 'The open documents could not be loaded.';
  } finally {
    loading.value = false;
  }
}

watch(() => [props.open, props.row?.name], ([isOpen]) => { if (isOpen) load(); }, { immediate: true });

const currency = computed(() => view.value?.account_currency || '');
const documents = computed(() => view.value?.documents || []);
const editable = computed(() => Boolean(view.value?.editable));

function amountOf(name) {
  const n = parseFloat(amounts.value[name]);
  return Number.isFinite(n) ? n : 0;
}

const total = computed(() => documents.value.reduce((sum, d) => sum + amountOf(d.reference_name), 0));
const advance = computed(() => (view.value?.row_amount == null ? null : view.value.row_amount - total.value));

function lineHint(doc) {
  const n = amountOf(doc.reference_name);
  if (n < 0) return 'The amount must not be less than 0.';
  if (n > doc.available + TOLERANCE) {
    return doc.open
      ? `At most ${doc.available.toFixed(2)} ${doc.currency} is still open.`
      : 'This document is no longer open. Set the amount to 0.';
  }
  return '';
}

const overTotal = computed(() => advance.value != null && advance.value < -TOLERANCE);
const hasHint = computed(() => overTotal.value || documents.value.some((d) => lineHint(d)));

const columns = ['minmax(10rem,1.4fr)', '6.5rem', '9rem', '9rem'];

function deskUrl(doctype, name) {
  return `/app/${doctype.toLowerCase().replace(/ /g, '-')}/${encodeURIComponent(name)}`;
}

function clearAll() {
  const next = {};
  for (const key of Object.keys(amounts.value)) next[key] = '';
  amounts.value = next;
}

function close() { emit('update:open', false); }

async function save() {
  if (saving.value || hasHint.value || !editable.value) return;
  saving.value = true;
  saveError.value = '';
  const lines = documents.value
    .filter((d) => amountOf(d.reference_name) > 0)
    .map((d) => ({
      reference_type: d.reference_type,
      reference_name: d.reference_name,
      allocated_amount: amountOf(d.reference_name),
    }));
  try {
    await frappeRequest({
      url: 'cashew_integration.api.set_row_allocations',
      method: 'POST',
      params: { row_name: props.row.name, allocations: JSON.stringify(lines) },
    });
    toast.success(lines.length
      ? `Row ${props.row.row_idx} pays ${lines.length} document${lines.length === 1 ? '' : 's'}.`
      : `Allocations cleared on row ${props.row.row_idx}.`);
    emit('saved');
    close();
  } catch (e) {
    // The dialog stays open with the typed amounts; the server text says why.
    saveError.value = (e?.messages || []).join(' ') || e?.message || 'The allocation was refused.';
  } finally {
    saving.value = false;
  }
}

const title = computed(() => {
  const r = props.row;
  if (!r) return 'Allocate';
  const party = r.resolved_party ? ` · ${r.resolved_party} (${r.resolved_party_type})` : '';
  const amount = r.source_currency ? ` · ${Math.abs(r.raw_amount)} ${r.source_currency}` : '';
  return `Allocate row #${r.row_idx}${party}${amount}`;
});
</script>

<template>
  <Dialog
    :modelValue="open"
    :title="title"
    size="3xl"
    @update:modelValue="(v) => emit('update:open', v)"
  >
    <template #default>
      <div class="space-y-3">
        <p v-if="loading" class="py-6 text-center text-sm text-ink-gray-5">Loading the open documents…</p>
        <Alert v-else-if="loadError" theme="red" title="Could not load" :description="loadError" />

        <template v-else-if="view">
          <Alert v-if="!view.eligible" theme="gray" title="This row cannot allocate" :description="view.reason || ''" />

          <template v-else>
            <Alert
              theme="blue"
              :title="`Open ${view.reference_type} of ${view.party} (${view.party_type})`"
              :description="`Amounts are in ${currency}, the currency of the party account.`"
            />
            <Alert v-if="view.reason" theme="amber" title="Row amount unknown" :description="view.reason" />
            <Alert
              v-if="!view.editable"
              theme="gray"
              title="Read only"
              :description="`The run status is ${view.run_status}, or the row is posted. Allocations cannot change.`"
            />

            <p v-if="!documents.length" class="rounded-6 border border-outline-gray-2 px-3 py-6 text-center text-sm text-ink-gray-5">
              {{ view.party }} has no open {{ view.reference_type }}.
            </p>

            <div v-else class="overflow-x-auto rounded-6 border border-outline-gray-2">
              <List :columns="columns" class="min-w-max list-row-px-2" divider="full">
                <ListHeader class="bg-surface-gray-1">
                  <ListHeaderCell>Document</ListHeaderCell>
                  <ListHeaderCell>Due</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Open</ListHeaderCell>
                  <ListHeaderCell class="justify-end">Allocate</ListHeaderCell>
                </ListHeader>
                <ListRows :items="documents" row-key="reference_name" v-slot="{ item: doc, value }">
                  <ListRow :value="value">
                    <ListCell class="text-sm">
                      <a :href="deskUrl(doc.reference_type, doc.reference_name)" target="_blank" class="text-ink-blue-link hover:underline">
                        {{ doc.reference_name }}
                      </a>
                      <div v-if="!doc.open" class="text-xs text-red-700">No longer open</div>
                      <div v-else-if="doc.held" class="text-xs text-ink-gray-5">{{ doc.held.toFixed(2) }} held by other rows</div>
                    </ListCell>
                    <ListCell class="text-sm text-ink-gray-6">{{ doc.due_date || doc.posting_date || '—' }}</ListCell>
                    <ListCell class="justify-end text-sm tabular-nums">
                      <AmountDisplay :amount="doc.available" :currency="doc.currency" />
                    </ListCell>
                    <ListCell class="justify-end">
                      <div class="w-full">
                        <TextInput
                          type="number"
                          size="sm"
                          class="rounded-4 text-right"
                          :disabled="!editable"
                          :modelValue="amounts[doc.reference_name]"
                          :aria-label="`Amount for ${doc.reference_name}`"
                          @update:modelValue="(v) => (amounts = { ...amounts, [doc.reference_name]: v })"
                        />
                        <p v-if="lineHint(doc)" class="mt-0.5 text-xs text-red-700">{{ lineHint(doc) }}</p>
                      </div>
                    </ListCell>
                  </ListRow>
                </ListRows>
              </List>
            </div>

            <p v-if="overTotal" class="text-xs text-red-700">
              The total is more than the row amount of {{ view.row_amount.toFixed(2) }} {{ currency }}.
            </p>
          </template>

          <Alert v-if="saveError" theme="red" title="Allocation refused" :description="saveError" />
        </template>
      </div>
    </template>

    <template #actions>
      <div class="flex flex-wrap items-center justify-end gap-2">
        <Badge
          v-if="view?.eligible"
          theme="gray"
          size="lg"
          class="mr-auto rounded-full tabular-nums"
          :label="`Allocated ${total.toFixed(2)} · Advance ${advance == null ? '—' : advance.toFixed(2)} ${currency}`"
        />
        <Button variant="ghost" label="Cancel" @click="close" />
        <Button v-if="view?.eligible && editable" variant="subtle" label="Clear all" @click="clearAll" />
        <Button
          v-if="view?.eligible && editable"
          variant="solid"
          label="Save"
          :loading="saving"
          :disabled="saving || hasHint"
          @click="save"
        />
      </div>
    </template>
  </Dialog>
</template>
