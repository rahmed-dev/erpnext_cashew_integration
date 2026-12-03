<script setup>
import { ref, reactive, nextTick } from 'vue';
import { Select, Spinner, frappeRequest, toast } from 'frappe-ui';
import LinkField from '@/components/shared/LinkField.vue';

const props = defineProps({
  row: { type: Object, required: true },
  runName: { type: String, required: true },
  editable: { type: Boolean, default: true },
});
const emit = defineEmits(['saved']);

const editing = ref(false);
const saving = ref(false);
const typeRef = ref(null);
const local = reactive({ party_type: '', party: '' });
// frappe-ui Select (reka) has no empty-string value, so 'none' stands for no party.
const PARTY_TYPE_OPTIONS = [
  { label: 'None', value: 'none' },
  { label: 'Customer', value: 'Customer' },
  { label: 'Supplier', value: 'Supplier' },
];


function activate() {
  if (!props.editable || saving.value) return;
  local.party_type = props.row.resolved_party_type || '';
  local.party = props.row.resolved_party || '';
  editing.value = true;
  nextTick(() => typeRef.value?.focus?.());
}

function cancel() {
  editing.value = false;
  local.party_type = '';
  local.party = '';
}

async function save() {
  if (saving.value) return;
  saving.value = true;
  try {
    const res = await frappeRequest({
      url: 'cashew_integration.api.row_explorer_set_party',
      method: 'POST',
      params: {
        run_name: props.runName,
        row_indices: [props.row.row_idx],
        party_type: local.party_type || null,
        party: local.party || null,
      },
    });
    const cleared = res?.allocations_cleared || [];
    for (const idx of cleared) toast.warning(`Allocations cleared on row ${idx}.`);
    emit('saved');
    cancel();
  } catch (_e) { /* interceptor toasted */ }
  finally { saving.value = false; }
}
</script>

<template>
  <div v-if="!editing" class="cursor-pointer min-w-0" @dblclick="activate">
    <span v-if="row.resolved_party" class="text-sm truncate" :title="row.resolved_party">
      {{ row.resolved_party }}
      <span class="text-xs text-gray-500">({{ row.resolved_party_type }})</span>
    </span>
    <span v-else-if="row.requires_party" class="text-xs text-red-700">Set party</span>
    <span v-else class="text-gray-400">—</span>
  </div>
  <div v-else class="flex items-center gap-1" @keydown.esc.prevent="cancel">
    <Select
      ref="typeRef"
      size="sm"
      class="w-28 shrink-0"
      :options="PARTY_TYPE_OPTIONS"
      :modelValue="local.party_type || 'none'"
      @update:modelValue="(v) => (local.party_type = v === 'none' ? '' : v || '')"
    />
    <LinkField
      v-if="local.party_type"
      :modelValue="local.party"
      :doctype="local.party_type"
      class="text-xs flex-1 min-w-0"
      placeholder="Search party"
      @update:modelValue="(v) => (local.party = v)"
      @keydown.enter.prevent="save"
      @keydown.esc.prevent="cancel"
    />
    <Spinner v-if="saving" class="w-3 h-3" />
  </div>
</template>
