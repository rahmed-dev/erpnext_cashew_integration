<script setup>
import { computed, ref } from 'vue';
import { Button, Dropdown, TextInput } from 'frappe-ui';
import { Search, Filter, Columns, ChevronDown } from 'lucide-vue-next';
import { FILTER_FACETS } from './registries/filters';
import { COLUMN_PRESETS, COLUMN_DEFS, SAVED_VIEW } from './registries/columns';

const props = defineProps({
  search: { type: String, default: '' },
  filters: { type: Object, default: () => ({}) },
  preset: { type: String, default: 'Compact' },
  visibleColumns: { type: Array, default: () => [] },
  rows: { type: Array, default: () => [] },
  editable: { type: Boolean, default: true },
  hasSavedView: { type: Boolean, default: false },
});
const emit = defineEmits(['update:search', 'update:filters', 'update:preset', 'update:visibleColumns', 'validate', 'save-view', 'clear-view']);

const filtersOpen = ref(false);

const presetOptions = computed(() => [
  ...(props.hasSavedView ? [SAVED_VIEW] : []),
  ...Object.keys(COLUMN_PRESETS),
].map((id) => ({
  label: id,
  icon: props.preset === id ? 'lucide-check' : undefined,
  onClick: () => emit('update:preset', id),
})));

const colToggleOptions = computed(() => COLUMN_DEFS
  .filter((c) => c.header)
  .map((c) => ({
    label: c.header,
    icon: props.visibleColumns.includes(c.id) ? 'lucide-check' : undefined,
    onClick: () => {
      const set = new Set(props.visibleColumns);
      if (set.has(c.id)) set.delete(c.id); else set.add(c.id);
      // Registry order, so a column shown again lands in its place, not after the kebab.
      emit('update:visibleColumns', COLUMN_DEFS.map((d) => d.id).filter((id) => set.has(id)));
    },
  })));

// One "View" menu groups layout presets + column toggles (was two dropdowns).
// frappe-ui 1.x names a group's entries `options`; the 0.x `items` key renders
// an empty menu ("No options").
const viewOptions = computed(() => [
  { group: 'Layout', options: presetOptions.value },
  { group: 'Columns', options: colToggleOptions.value },
  {
    group: 'Saved view',
    options: [
      { label: 'Save these columns as my view', icon: 'lucide-save', onClick: () => emit('save-view') },
      ...(props.hasSavedView
        ? [{ label: 'Forget my view', icon: 'lucide-rotate-ccw', onClick: () => emit('clear-view') }]
        : []),
    ],
  },
]);

function setFacet(facetId, value) {
  const next = { ...props.filters };
  if (value == null || (Array.isArray(value) && value.length === 0)) {
    delete next[facetId];
  } else {
    next[facetId] = value;
  }
  emit('update:filters', next);
}

function isSelected(facetId, option) {
  const v = props.filters[facetId];
  if (Array.isArray(v)) return v.includes(option);
  return v === option;
}

function toggleSelectOption(facet, option) {
  const v = props.filters[facet.id];
  const current = Array.isArray(v) ? [...v] : [];
  const i = current.indexOf(option);
  if (i === -1) current.push(option); else current.splice(i, 1);
  setFacet(facet.id, current);
}

function setTriState(facet, option) {
  const v = props.filters[facet.id];
  setFacet(facet.id, v === option ? null : option);
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-2">
    <div class="w-full sm:w-64">
      <TextInput
        type="text"
        :modelValue="search"
        placeholder="Search rows"
        class="w-full"
        @update:modelValue="(v) => emit('update:search', v)"
      >
        <template #prefix><Search :size="14" class="text-gray-400" /></template>
      </TextInput>
    </div>

    <span class="flex-1" />

    <Dropdown :options="viewOptions">
      <template #default>
        <Button variant="outline" :icon-left="Columns" :icon-right="ChevronDown">View</Button>
      </template>
    </Dropdown>

    <Button variant="outline" :icon-left="Filter" @click="filtersOpen = !filtersOpen">Filters</Button>

    <Button v-if="editable" variant="solid" theme="gray" @click="emit('validate')">Re-validate</Button>
  </div>

  <div v-if="filtersOpen" class="mt-3 rounded-6 border border-gray-200 bg-white p-3 grid grid-cols-1 sm:grid-cols-2 gap-3">
    <div v-for="facet in FILTER_FACETS" :key="facet.id">
      <div class="text-xs font-medium text-gray-700 mb-1">{{ facet.label }}</div>
      <div v-if="facet.type === 'select'" class="flex flex-wrap gap-1.5">
        <Button
          v-for="opt in facet.options"
          :key="opt"
          size="sm"
          :variant="isSelected(facet.id, opt) ? 'solid' : 'outline'"
          :label="String(opt)"
          :aria-pressed="isSelected(facet.id, opt)"
          @click="toggleSelectOption(facet, opt)"
        />
      </div>
      <div v-else-if="facet.type === 'tri-state'" class="flex gap-1.5">
        <Button
          v-for="opt in facet.options"
          :key="opt"
          size="sm"
          :variant="isSelected(facet.id, opt) ? 'solid' : 'outline'"
          :label="String(opt)"
          :aria-pressed="isSelected(facet.id, opt)"
          @click="setTriState(facet, opt)"
        />
      </div>
      <div v-else-if="facet.type === 'string-facet'" class="flex flex-wrap gap-1.5 max-h-32 overflow-y-auto">
        <Button
          v-for="opt in Array.from(new Set(rows.map((r) => r[facet.id]).filter(Boolean))).sort().slice(0, 24)"
          :key="opt"
          size="sm"
          :variant="isSelected(facet.id, opt) ? 'solid' : 'outline'"
          :label="String(opt)"
          :aria-pressed="isSelected(facet.id, opt)"
          @click="toggleSelectOption(facet, opt)"
        />
      </div>
    </div>
  </div>
</template>
