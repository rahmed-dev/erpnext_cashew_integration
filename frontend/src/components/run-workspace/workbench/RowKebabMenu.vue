<script setup>
import { computed } from 'vue';
import { Button, Dropdown } from 'frappe-ui';

const props = defineProps({
  row: { type: Object, required: true },
  editable: { type: Boolean, default: true },
});
const emit = defineEmits(['action']);

const options = computed(() => {
  const items = [];
  // "Fix" is surfaced as a dedicated row-level button (RowsTable / RowCard); the
  // kebab keeps only secondary actions.
  if (props.editable) {
    items.push({ label: 'Re-validate row', onClick: () => emit('action', { action: 'revalidate', row: props.row }) });
  }
  items.push({ label: 'View row JSON', onClick: () => emit('action', { action: 'view-json', row: props.row }) });
  if (props.row.posted_docname) {
    items.push({ label: 'Open posted doc', onClick: () => emit('action', { action: 'open-posted', row: props.row }) });
  }
  return items;
});
</script>

<template>
  <Dropdown :options="options" side="bottom" align="start">
    <Button variant="ghost" size="sm" icon="lucide-more-vertical" aria-label="Row actions" @click.stop />
  </Dropdown>
</template>
