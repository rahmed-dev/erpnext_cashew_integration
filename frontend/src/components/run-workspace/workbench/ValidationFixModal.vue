<script setup>
/*
 * ValidationFixModal — f017 c004.
 *
 * Says which Cashew transaction the row is, what is wrong and what to do in
 * plain words, and shows only the control that fixes the row's code. The text
 * and the control per code come from the server guide
 * (cashew_integration/importer/error_guide.py, api.get_validation_error_guide).
 *
 * A mapping code shows no picker: only a mapping in the Unmapped panel plus
 * Validate Import clears it (a row-level account pick cannot — see the
 * _MAPPING_ONLY_CODES guard in api.row_explorer_set_account).
 */
import { reactive, ref, computed, watch } from 'vue';
import { Alert, Button, Dialog, TabButtons, createResource, frappeRequest, FormLabel } from 'frappe-ui';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';
import LinkField from '@/components/shared/LinkField.vue';

const props = defineProps({
  row: { type: [Object, null], default: null },
  runName: { type: String, required: true },
  open: { type: Boolean, default: false },
  editable: { type: Boolean, default: false },
});
const emit = defineEmits(['update:open', 'saved', 'go-unmapped']);

// One call per page load; c001 owns the data.
const guide = createResource({
  url: 'cashew_integration.api.get_validation_error_guide',
  method: 'GET',
  cache: 'cashew-error-guide',
  auto: true,
});

// null while the guide loads or after it failed: the dialog then shows the raw
// validation_error_message only (no client copy of the fallback text).
const entry = computed(() => {
  const data = guide.data;
  if (!data || !props.row) return null;
  return data.codes?.[props.row.validation_error_code] || data.fallback || null;
});
const control = computed(() => entry.value?.control || 'none');
const showsPicker = computed(() => ['account', 'external', 'party'].includes(control.value));

const PARTY_TYPES = [
  { value: 'Customer', label: 'Customer' },
  { value: 'Supplier', label: 'Supplier' },
];

function defaultPartyType(txnType) {
  if (txnType === 'Income' || txnType === 'Loan Receivable') return 'Customer';
  if (txnType === 'Expense' || txnType === 'Loan Payable') return 'Supplier';
  return 'Customer';
}

const form = reactive({
  account: '', external_account: '', party_type: '', party: '',
});

watch(() => props.row, (r) => {
  if (!r) return;
  form.account = r.resolved_account || '';
  form.external_account = r.resolved_external_account || '';
  form.party_type = r.resolved_party_type || defaultPartyType(r.txn_type);
  form.party = r.resolved_party || '';
}, { immediate: true });

function setPartyType(v) {
  if (v === form.party_type) return;
  form.party_type = v;
  form.party = '';
}

// ── rows waiting on the same mapping (the Unmapped panel's own count) ──────────
const unmapped = createResource({
  url: 'cashew_integration.api.unmapped_entities',
  makeParams: () => ({ run_name: props.runName }),
});

watch(
  () => [props.open, control.value],
  ([isOpen, ctl]) => {
    if (isOpen && ctl === 'mapping' && props.editable) unmapped.reload();
  },
  { immediate: true },
);

function matchingEntity(data, row) {
  if (!data || !row) return null;
  const code = row.validation_error_code;
  if (code === 'MAPPING_NOT_FOUND') {
    return (data.categories || []).find((c) => (
      c.cashew_category === row.category
      && (c.cashew_sub_category || '') === (row.sub_category || '')
    )) || null;
  }
  const accounts = data.accounts || [];
  if (code === 'CASHEW_ACCOUNT_NOT_MAPPED') {
    return accounts.find((a) => a.cashew_account_name === row.raw_account) || null;
  }
  if (code === 'EXTERNAL_ACCOUNT_NOT_MAPPED') {
    // The partner name comes from the transfer note; the panel lists it by name.
    const note = row.note || '';
    return accounts.find((a) => (
      a.cashew_account_name !== row.raw_account && note.includes(a.cashew_account_name)
    )) || null;
  }
  return null;
}

// Other rows of this run that the same mapping fixes; null hides the line.
const waiting = computed(() => {
  if (control.value !== 'mapping' || !unmapped.data) return null;
  const match = matchingEntity(unmapped.data, props.row);
  return match ? Math.max(match.row_count - 1, 0) : null;
});
const showUnmappedButton = computed(() => (
  control.value === 'mapping' && props.editable && waiting.value !== null
));
const waitingText = computed(() => {
  const n = waiting.value;
  if (n === null) return '';
  if (n === 0) return 'No other row of this run waits on this mapping.';
  return `${n} other row${n === 1 ? '' : 's'} of this run wait${n === 1 ? 's' : ''} on the same mapping.`;
});

// ── row facts line ─────────────────────────────────────────────────────────────
const categoryText = computed(() => {
  const r = props.row;
  if (!r?.category) return '';
  return r.sub_category ? `${r.category} > ${r.sub_category}` : r.category;
});
const showOriginal = computed(() => {
  const r = props.row;
  return Boolean(r?.source_currency && r.source_currency !== (r.company_currency || 'PKR'));
});

const saving = ref(false);

function close() { emit('update:open', false); }

function goUnmapped() {
  emit('update:open', false);
  emit('go-unmapped');
}

async function save() {
  if (!props.row || saving.value || !showsPicker.value) return;
  saving.value = true;
  const idx = [props.row.row_idx];
  try {
    // 1. Party first (own existence check + party-presence revalidation).
    if (control.value === 'party' && form.party_type && form.party) {
      await frappeRequest({
        url: 'cashew_integration.api.row_explorer_set_party',
        method: 'POST',
        params: {
          run_name: props.runName, row_indices: idx,
          party_type: form.party_type, party: form.party,
        },
      });
    }
    // 2. Account / external override → runs the AUTHORITATIVE queue-time
    //    validator. Always called: it doubles as the final re-gate. Passing
    //    null leaves a field unchanged.
    await frappeRequest({
      url: 'cashew_integration.api.row_explorer_set_account',
      method: 'POST',
      params: {
        run_name: props.runName, row_indices: idx,
        account: control.value === 'account' ? (form.account || null) : null,
        external_account: control.value === 'external' ? (form.external_account || null) : null,
      },
    });
    emit('saved');
    close();
  } catch (_e) { /* the c002 interceptor toasted the reason; the dialog stays open */ }
  finally { saving.value = false; }
}
</script>

<template>
  <Dialog
    :modelValue="open"
    :title="row ? `Fix row ${row.row_idx}` : 'Fix row'"
    @update:modelValue="(v) => emit('update:open', v)"
  >
    <template #default>
      <div v-if="row" class="space-y-4">
        <!-- Transaction card: which Cashew transaction this row is -->
        <section class="rounded-6 border border-gray-200 p-3 space-y-1">
          <h3 v-if="row.title" class="text-base font-semibold text-gray-900">{{ row.title }}</h3>
          <p v-if="row.note" class="text-sm text-gray-700 whitespace-pre-line">Note: {{ row.note }}</p>
          <p class="text-sm text-gray-600 flex flex-wrap items-center gap-x-1.5">
            <span v-if="row.txn_date">{{ row.txn_date }}</span>
            <span v-if="categoryText">· {{ categoryText }}</span>
            <span v-if="row.txn_type">· {{ row.txn_type }}</span>
            <span v-if="row.raw_account">· {{ row.raw_account }}</span>
            <span>·
              <AmountDisplay :amount="row.base_amount" :currency="row.company_currency || 'PKR'" :signed="true" />
            </span>
            <span v-if="showOriginal" class="text-gray-500">
              (<AmountDisplay :amount="row.raw_amount" :currency="row.source_currency" />)
            </span>
          </p>
        </section>

        <template v-if="entry">
          <Alert theme="red" :title="`What is wrong: ${entry.title}`" :description="entry.what" />
          <Alert theme="blue" title="What to do" :description="entry.todo">
            <template v-if="waitingText" #description>
              <p>{{ entry.todo }}</p>
              <p class="mt-1 font-medium">{{ waitingText }}</p>
            </template>
          </Alert>
          <p v-if="row.validation_error_message" class="text-xs text-gray-500">
            Details: {{ row.validation_error_message }}
          </p>
        </template>
        <Alert
          v-else
          theme="red"
          title="What is wrong"
          :description="row.validation_error_message || 'The importer could not use this row.'"
        />

        <!-- Only the control that fixes this code -->
        <div v-if="control === 'account'">
          <FormLabel label="GL Account for this row only" class="mb-1" />
          <LinkField
            :modelValue="form.account"
            doctype="Account"
            :filters="{ is_group: 0 }"
            placeholder="Search account"
            @update:modelValue="(v) => (form.account = v)"
          />
        </div>

        <div v-else-if="control === 'external'">
          <FormLabel label="External Account for this row only" class="mb-1" />
          <LinkField
            :modelValue="form.external_account"
            doctype="Account"
            :filters="{ is_group: 0 }"
            placeholder="Search account"
            @update:modelValue="(v) => (form.external_account = v)"
          />
        </div>

        <div v-else-if="control === 'party'" class="space-y-2">
          <FormLabel label="Party" />
          <TabButtons
            :options="PARTY_TYPES"
            :modelValue="form.party_type"
            @update:modelValue="setPartyType"
          />
          <LinkField
            :key="form.party_type"
            :modelValue="form.party"
            :doctype="form.party_type"
            :placeholder="`Search ${form.party_type}`"
            @update:modelValue="(v) => (form.party = v)"
          />
        </div>

        <p v-if="row.validation_error_code" class="text-xs text-gray-500">
          Code: {{ row.validation_error_code }}
        </p>
      </div>
    </template>

    <template #actions>
      <div class="flex flex-wrap justify-end gap-2">
        <Button variant="ghost" @click="close">{{ showsPicker ? 'Cancel' : 'Close' }}</Button>
        <Button v-if="showUnmappedButton" variant="outline" @click="goUnmapped">
          Go to Unmapped panel
        </Button>
        <Button
          v-if="showsPicker && editable"
          variant="solid"
          :loading="saving"
          :disabled="saving"
          @click="save"
        >Save and check</Button>
      </div>
    </template>
  </Dialog>
</template>
