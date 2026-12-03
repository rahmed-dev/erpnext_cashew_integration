<script setup>
import { ref, reactive, watch } from 'vue';
import { Dialog, Button, FormLabel, Select, frappeRequest, toast } from 'frappe-ui';
import LinkField from '@/components/shared/LinkField.vue';

const props = defineProps({
  open: { type: Boolean, default: false },
  runName: { type: String, required: true },
  selectedRows: { type: Array, default: () => [] },
});
const emit = defineEmits(['update:open', 'saved']);

const form = reactive({ party_type: '', party: '' });
// frappe-ui Select (reka) has no empty-string value, so 'none' stands for no party.
const PARTY_TYPE_OPTIONS = [
  { label: 'None', value: 'none' },
  { label: 'Customer', value: 'Customer' },
  { label: 'Supplier', value: 'Supplier' },
];

const saving = ref(false);

function reset() { form.party_type = ''; form.party = ''; }

// Switching Customer→Supplier must drop the already-picked party, or a Customer
// name would be submitted as a Supplier. LinkField clears its own option list on
// a doctype change but cannot clear the bound value.
watch(() => form.party_type, () => { form.party = ''; });
function close() { emit('update:open', false); }

async function save() {
  if (!props.selectedRows.length || saving.value) return;
  saving.value = true;
  try {
    const res = await frappeRequest({
      url: 'cashew_integration.api.row_explorer_set_party',
      method: 'POST',
      params: {
        run_name: props.runName,
        row_indices: props.selectedRows.map((r) => r.row_idx),
        party_type: form.party_type || null,
        party: form.party || null,
      },
    });
    const cleared = res?.allocations_cleared || [];
    for (const idx of cleared) toast.warning(`Allocations cleared on row ${idx}.`);
    toast.success(`Set party on ${props.selectedRows.length} row${props.selectedRows.length === 1 ? '' : 's'}.`);
    emit('saved');
    reset();
    close();
  } catch (_e) { /* interceptor toasted */ }
  finally { saving.value = false; }
}
</script>

<template>
  <Dialog :modelValue="open" @update:modelValue="(v) => emit('update:open', v)" bare>
    <template #default>
      <div class="p-5 space-y-3">
        <h2 class="text-base font-semibold">Set party on {{ selectedRows.length }} row{{ selectedRows.length === 1 ? '' : 's' }}</h2>
        <p class="text-xs text-gray-500">Choose the party type and value. Existing party values on selected rows are overwritten.</p>

        <div>
          <Select
            label="Party type"
            :options="PARTY_TYPE_OPTIONS"
            :modelValue="form.party_type || 'none'"
            @update:modelValue="(v) => (form.party_type = v === 'none' ? '' : v || '')"
          />
        </div>
        <div v-if="form.party_type">
          <FormLabel label="Party" class="mb-1" />
          <!-- LinkField, NOT a bare <Autocomplete reference_doctype>: that prop is a
               no-op and the list would stay permanently empty (see LinkField.vue's
               header + CLAUDE.md rule 2). Mirrors ValidationFixModal's party picker. -->
          <LinkField
            :modelValue="form.party"
            :doctype="form.party_type"
            placeholder="Search party"
            @update:modelValue="(v) => (form.party = v)"
          />
        </div>

        <div class="flex justify-end gap-2 pt-2">
          <Button variant="ghost" @click="close">Cancel</Button>
          <Button variant="solid" theme="gray" :loading="saving" :disabled="saving" @click="save">Save</Button>
        </div>
      </div>
    </template>
  </Dialog>
</template>
