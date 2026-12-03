<script setup>
import { computed } from 'vue';
import LinkField from '@/components/shared/LinkField.vue';

const props = defineProps({
  modelValue: { type: [String, null], default: null },
});
const emit = defineEmits(['update:modelValue']);

const value = computed({
  get: () => props.modelValue || '',
  set: (v) => emit('update:modelValue', v || null),
});
</script>

<template>
  <LinkField v-model="value" doctype="Company" placeholder="Company" />
</template>
