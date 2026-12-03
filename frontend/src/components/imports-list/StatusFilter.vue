<script setup>
// f017 c006 — run status filter, on the frappe-ui MultiSelect.
import { computed } from 'vue';
import { MultiSelect } from 'frappe-ui';

const props = defineProps({ modelValue: { type: Array, default: () => [] } });
const emit = defineEmits(['update:modelValue']);

const STATUSES = [
  'Draft','Parsed','Validated','Queued','Processing',
  'Completed','Failed','Cancelled','Reverting','Reverted','Revert-Failed',
];
const OPTIONS = STATUSES.map((s) => ({ label: s, value: s }));

const label = computed(() => {
  if (!props.modelValue.length) return 'Status';
  if (props.modelValue.length === 1) return `Status: ${props.modelValue[0]}`;
  return `Status: ${props.modelValue.length} selected`;
});
</script>

<template>
  <MultiSelect
    :modelValue="modelValue"
    :options="OPTIONS"
    :placeholder="label"
    hide-search
    class="w-44"
    @update:modelValue="(v) => emit('update:modelValue', v || [])"
  >
    <template #summary>{{ label }}</template>
  </MultiSelect>
</template>
