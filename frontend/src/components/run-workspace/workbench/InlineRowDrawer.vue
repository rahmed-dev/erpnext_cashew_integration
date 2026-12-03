<script setup>
/*
 * InlineRowDrawer — the details of one import row.
 *
 * f017 (Riz, manual test: "this drawer needs a better organization"). It was a
 * raw dump of every field name in storage order. It is now:
 *   - a header with what a reader looks for first (status, type, date, amount);
 *   - the validation error, with a button into the fix dialog;
 *   - the ledger notice for a resynced or reverted row (unchanged);
 *   - labelled sections in plain words: Transaction, Amount, Where it posts,
 *     Posting; an empty optional field is left out;
 *   - the source and record fields folded at the end, for a support check;
 *   - the JSON tab, unchanged.
 * f008 c003: an Allocations block lists the documents the row pays (from
 * `row_open_documents`, read when the drawer opens) and the advance (from the
 * run summary in `row._allocation`).
 */
import { ref, computed, watch } from 'vue';
import { Alert, Button, TabButtons, frappeRequest } from 'frappe-ui';
import StatusPill from '@/components/shared/StatusPill.vue';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';

const props = defineProps({
  row: { type: [Object, null], default: null },
  editable: { type: Boolean, default: false },
});
const emit = defineEmits(['close', 'fix', 'allocate']);

const tab = ref('details');
const showTechnical = ref(false);
watch(() => props.row?.row_idx, () => { showTechnical.value = false; });

const allocations = ref([]);
const allocationsCurrency = ref('');
watch(() => [props.row?.name, props.row?._allocation?.count], async ([name, count]) => {
  allocations.value = [];
  allocationsCurrency.value = '';
  if (!name || !count) return;
  try {
    const view = await frappeRequest({
      url: 'cashew_integration.api.row_open_documents',
      method: 'GET',
      params: { row_name: name },
    });
    if (props.row?.name !== name) return; // another row opened meanwhile
    allocations.value = view.allocations || [];
    allocationsCurrency.value = view.account_currency || '';
  } catch (_e) { /* interceptor toasted; the block stays empty */ }
}, { immediate: true });

const deskSlug = (doctype) => (doctype || '').toLowerCase().replace(/ /g, '-');
const deskUrl = (doctype, name) => (doctype && name ? `/app/${deskSlug(doctype)}/${encodeURIComponent(name)}` : null);

const companyCurrency = computed(() => props.row?.company_currency || 'PKR');
const foreign = computed(() => {
  const r = props.row;
  return Boolean(r?.source_currency && r.source_currency !== companyCurrency.value);
});

/** A field line: `link` opens Desk; an empty value hides the line unless `always`. */
function line(label, value, { link = null, always = false, mono = false } = {}) {
  const empty = value === null || value === undefined || value === '' || value === 0 && !always;
  return empty && !always ? null : { label, value: empty ? '—' : value, link, mono };
}
const compact = (lines) => lines.filter(Boolean);

const transaction = computed(() => {
  const r = props.row;
  if (!r) return [];
  const category = r.sub_category ? `${r.category} > ${r.sub_category}` : r.category;
  return compact([
    line('Title', r.title),
    line('Note', r.note),
    line('Date', [r.txn_date, r.raw_txn_time].filter(Boolean).join(' '), { always: true }),
    line('Type', r.txn_type, { always: true }),
    line('Category', category, { always: true }),
    line('Cashew account', r.raw_account, { always: true }),
    line('Item', r.item_label),
    line('Transfer pair', r.transfer_pair_row_idx ? `Row ${r.transfer_pair_row_idx}` : null),
  ]);
});

const amount = computed(() => {
  const r = props.row;
  if (!r) return [];
  return compact([
    foreign.value ? line('Exchange rate', `1 ${r.source_currency} = ${r.exchange_rate} ${companyCurrency.value}`) : null,
  ]);
});

const posting = computed(() => {
  const r = props.row;
  if (!r) return [];
  const party = r.resolved_party
    ? `${r.resolved_party}${r.resolved_party_type ? ` (${r.resolved_party_type})` : ''}`
    : (r.requires_party ? 'Required, not set' : null);
  return compact([
    line('Route', r.resolved_route, { always: true }),
    line('Party', party, { link: deskUrl(r.resolved_party_type, r.resolved_party) }),
    line('Party from', r.resolved_party ? r.party_source : null),
    line('GL account', r.resolved_account, { link: deskUrl('Account', r.resolved_account) }),
    line('Income account', r.resolved_income_account, { link: deskUrl('Account', r.resolved_income_account) }),
    line('Expense account', r.resolved_expense_account, { link: deskUrl('Account', r.resolved_expense_account) }),
    line('Cash account', r.resolved_erp_account, { link: deskUrl('Account', r.resolved_erp_account) }),
    line('External account', r.resolved_external_account, { link: deskUrl('Account', r.resolved_external_account) }),
  ]);
});

const posted = computed(() => {
  const r = props.row;
  if (!r) return [];
  return compact([
    line('Document', r.posted_docname ? `${r.posted_doctype}: ${r.posted_docname}` : null, {
      link: deskUrl(r.posted_doctype, r.posted_docname),
    }),
    line('GL date', r.posted_gl_date),
    line('Revert status', r.revert_status),
    line('Replaces', r.supersedes, { link: deskUrl(r.posted_doctype || 'Journal Entry', r.supersedes) }),
    line('Replaced by', r.superseded_by, { link: deskUrl(r.posted_doctype || 'Journal Entry', r.superseded_by) }),
  ]);
});

const technical = computed(() => {
  const r = props.row;
  if (!r) return [];
  return compact([
    line('Import run', r.import_run, { link: deskUrl('Cashew Import Run', r.import_run) }),
    line('Row index', r.row_idx, { always: true }),
    line('Row name', r.name, { link: deskUrl('Cashew Import Row', r.name), mono: true }),
    line('Cashew id', r.source_pk, { mono: true }),
    line('Source hash', r.source_hash, { mono: true }),
    line('Edited in Cashew', r.source_modified),
    line('Month', r.month_key),
    line('Income flag', r.income_flag),
    line('Severity', r.validation_severity),
    line('Created', r.creation),
    line('Modified', r.modified ? `${r.modified}${r.modified_by ? ` by ${r.modified_by}` : ''}` : null),
  ]);
});

const sections = computed(() => [
  { title: 'Transaction', lines: transaction.value },
  { title: 'Amount', lines: amount.value, amount: true },
  { title: 'Where it posts', lines: posting.value },
  { title: 'Posting', lines: posted.value },
].filter((s) => s.amount || s.lines.length));

const hasError = computed(() => props.row?.validation_status === 'Error');

const LEDGER_NOTICES = {
  Resynced: { title: 'Source edited in Cashew. This row replaced an earlier posting.', theme: 'blue' },
  Superseded: { title: 'Superseded. This row’s document was cancelled and replaced.', theme: 'gray' },
  'Cancelled Externally': { title: 'Cancelled outside the import. The GL impact is gone.', theme: 'red' },
  'Deleted Externally': { title: 'Deleted outside the import. The posted document no longer exists.', theme: 'red' },
  'Revert-Failed': { title: 'Revert failed. The document may still be submitted.', theme: 'red' },
  'Supersede-Failed': { title: 'Both documents are live. This transaction is counted twice.', theme: 'red' },
};
const ledgerNotice = computed(() => (props.row && LEDGER_NOTICES[props.row.revert_status]) || null);
</script>

<template>
  <Transition name="drawer">
    <!-- A drawer is an overlay: z-50, not the z-40 app-nav tier. -->
    <div v-if="row" class="fixed inset-0 z-50">
      <Button
        variant="ghost"
        class="!absolute inset-0 !h-full !w-full rounded-none !bg-black/30"
        aria-label="Close row details"
        @click="emit('close')"
      />
      <aside class="absolute bottom-0 right-0 top-0 flex w-full flex-col bg-surface-base shadow-xl sm:w-[520px]">
        <header class="border-b border-outline-gray-2 px-5 py-4">
          <div class="flex items-start gap-3">
            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-center gap-1.5">
                <h2 class="text-lg font-semibold text-ink-gray-9">Row {{ row.row_idx }}</h2>
                <StatusPill kind="row-validation" :value="row.validation_status" />
                <StatusPill v-if="row.txn_type" kind="txn-type" :value="row.txn_type" />
                <StatusPill v-if="row.revert_status" kind="row-revert" :value="row.revert_status" />
              </div>
              <p class="mt-1 truncate text-sm text-ink-gray-6" :title="row.title || row.note">
                {{ row.title || row.note || 'No title' }}
              </p>
              <p class="mt-0.5 text-xs text-ink-gray-5">
                {{ [row.txn_date, row.raw_account].filter(Boolean).join(' · ') }}
              </p>
            </div>
            <div class="shrink-0 text-right">
              <AmountDisplay :amount="row.base_amount" :currency="companyCurrency" signed class="text-lg font-semibold" />
              <div v-if="foreign" class="text-xs text-ink-gray-5">
                <AmountDisplay :amount="row.raw_amount" :currency="row.source_currency" />
              </div>
            </div>
            <Button variant="ghost" icon="lucide-x" aria-label="Close" @click="emit('close')" />
          </div>
        </header>

        <div class="flex-1 space-y-4 overflow-y-auto px-5 py-4">
          <Alert
            v-if="hasError"
            theme="red"
            title="What is wrong"
            :description="row.validation_error_message || 'The importer could not use this row.'"
          >
            <template v-if="editable" #actions>
              <Button variant="solid" theme="red" size="sm" label="Fix this row" @click="emit('fix', row)" />
            </template>
          </Alert>

          <!-- A resync cancels a submitted document and posts a replacement. That is
               the one thing here a person must not piece together from a status
               column and a raw field. -->
          <Alert v-if="ledgerNotice" :theme="ledgerNotice.theme" :title="ledgerNotice.title" :description="row.revert_error || ''" />

          <TabButtons
            :options="[{ label: 'Details', value: 'details' }, { label: 'JSON', value: 'json' }]"
            :modelValue="tab"
            @update:modelValue="(v) => (tab = v)"
          />

          <pre
            v-if="tab === 'json'"
            class="overflow-x-auto whitespace-pre-wrap rounded-6 border border-outline-gray-2 bg-surface-gray-1 p-3 text-xs"
          >{{ JSON.stringify(row, null, 2) }}</pre>

          <template v-else>
            <section
              v-for="s in sections"
              :key="s.title"
              class="rounded-6 border border-outline-gray-2 p-3"
            >
              <h3 class="mb-2 text-sm font-semibold text-ink-gray-8">{{ s.title }}</h3>
              <dl class="grid grid-cols-[9rem_1fr] gap-x-3 gap-y-1.5 text-sm">
                <template v-if="s.amount">
                  <dt class="text-ink-gray-5">Amount</dt>
                  <dd class="text-ink-gray-9">
                    <AmountDisplay :amount="row.raw_amount" :currency="row.source_currency || companyCurrency" />
                  </dd>
                  <template v-if="foreign">
                    <dt class="text-ink-gray-5">In {{ companyCurrency }}</dt>
                    <dd class="text-ink-gray-9">
                      <AmountDisplay :amount="row.base_amount" :currency="companyCurrency" />
                    </dd>
                  </template>
                </template>
                <template v-for="l in s.lines" :key="l.label">
                  <dt class="text-ink-gray-5">{{ l.label }}</dt>
                  <dd :class="['min-w-0 break-words text-ink-gray-9', l.mono && 'font-mono text-xs']">
                    <a v-if="l.link" :href="l.link" target="_blank" class="text-ink-blue-link hover:underline">{{ l.value }}</a>
                    <span v-else class="whitespace-pre-line">{{ l.value }}</span>
                  </dd>
                </template>
              </dl>
            </section>

            <section v-if="row._allocation?.eligible" class="rounded-6 border border-outline-gray-2 p-3">
              <div class="mb-2 flex items-center gap-2">
                <h3 class="text-sm font-semibold text-ink-gray-8">Allocations</h3>
                <Button
                  v-if="!row.posted_docname"
                  class="ml-auto"
                  variant="subtle"
                  size="sm"
                  label="Allocate"
                  @click="emit('allocate', row)"
                />
              </div>
              <p v-if="!row._allocation.count" class="text-sm text-ink-gray-5">This row pays no open document.</p>
              <dl v-else class="grid grid-cols-[1fr_auto] gap-x-3 gap-y-1.5 text-sm">
                <template v-for="a in allocations" :key="a.reference_name">
                  <dt class="min-w-0 truncate">
                    <a :href="deskUrl(a.reference_type, a.reference_name)" target="_blank" class="text-ink-blue-link hover:underline">
                      {{ a.reference_type }} {{ a.reference_name }}
                    </a>
                  </dt>
                  <dd class="text-right tabular-nums text-ink-gray-9">
                    <AmountDisplay :amount="a.allocated_amount" :currency="a.account_currency || allocationsCurrency" />
                  </dd>
                </template>
                <template v-if="row._allocation.advance != null">
                  <dt class="text-ink-gray-5">Advance (no document)</dt>
                  <dd class="text-right tabular-nums text-ink-gray-9">
                    <AmountDisplay :amount="row._allocation.advance" :currency="row._allocation.currency || allocationsCurrency" />
                  </dd>
                </template>
              </dl>
            </section>

            <section class="rounded-6 border border-outline-gray-2">
              <Button
                variant="ghost"
                class="w-full !justify-between rounded-6 !px-3"
                :icon-right="showTechnical ? 'lucide-chevron-up' : 'lucide-chevron-down'"
                :aria-expanded="showTechnical"
                label="Source and record"
                @click="showTechnical = !showTechnical"
              />
              <dl v-if="showTechnical" class="grid grid-cols-[9rem_1fr] gap-x-3 gap-y-1.5 px-3 pb-3 text-sm">
                <template v-for="l in technical" :key="l.label">
                  <dt class="text-ink-gray-5">{{ l.label }}</dt>
                  <dd :class="['min-w-0 break-all text-ink-gray-9', l.mono && 'font-mono text-xs']">
                    <a v-if="l.link" :href="l.link" target="_blank" class="text-ink-blue-link hover:underline">{{ l.value }}</a>
                    <span v-else>{{ l.value }}</span>
                  </dd>
                </template>
              </dl>
            </section>
          </template>
        </div>
      </aside>
    </div>
  </Transition>
</template>

<style scoped>
.drawer-enter-from, .drawer-leave-to { opacity: 0; }
.drawer-enter-active, .drawer-leave-active { transition: opacity 150ms ease-out; }
.drawer-enter-active aside, .drawer-leave-active aside { transition: transform 200ms ease-out; }
.drawer-enter-from aside, .drawer-leave-to aside { transform: translateX(100%); }
</style>
