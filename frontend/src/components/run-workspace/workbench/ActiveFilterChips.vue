<script setup>
import { computed } from 'vue';
import { Badge, Button } from 'frappe-ui';
import { FILTER_FACETS } from './registries/filters';

const props = defineProps({
  filters: { type: Object, default: () => ({}) },
  search: { type: String, default: '' },
});
const emit = defineEmits(['remove', 'clear-all', 'clear-search']);

const chips = computed(() => {
  const out = [];
  for (const facet of FILTER_FACETS) {
    const value = props.filters[facet.id];
    if (value == null) continue;
    if (Array.isArray(value) && value.length === 0) continue;
    out.push({ id: facet.id, label: facet.chipLabel(value) });
  }
  return out;
});
</script>

<template>
  <div v-if="chips.length || search" class="flex flex-wrap items-center gap-2">
    <Badge v-if="search" theme="blue" variant="subtle">
      Search: "{{ search }}"
      <template #suffix>
        <Button variant="ghost" size="sm" icon="lucide-x" class="!h-4 !w-4" aria-label="Clear search" @click="emit('clear-search')" />
      </template>
    </Badge>
    <Badge v-for="chip in chips" :key="chip.id" theme="gray" variant="subtle">
      {{ chip.label }}
      <template #suffix>
        <Button variant="ghost" size="sm" icon="lucide-x" class="!h-4 !w-4" :aria-label="`Remove ${chip.label}`" @click="emit('remove', chip.id)" />
      </template>
    </Badge>
    <Button v-if="chips.length" variant="ghost" size="sm" label="Clear all" @click="emit('clear-all')" />
  </div>
</template>
