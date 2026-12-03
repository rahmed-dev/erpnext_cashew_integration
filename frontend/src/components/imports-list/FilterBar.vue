<script setup>
import { ref } from 'vue';
import StatusFilter from './StatusFilter.vue';
import PeriodFilter from './PeriodFilter.vue';
import CompanyFilter from './CompanyFilter.vue';
import { useIsMobile } from '@/state/useIsMobile';
import { BottomSheet, Button, FormLabel, TextInput } from 'frappe-ui';
import { Search } from 'lucide-vue-next';

const props = defineProps({ filters: { type: Object, required: true } });
const emit = defineEmits(['update:filters', 'clear']);

const isMobile = useIsMobile();
const sheetOpen = ref(false);
const companyVisible = ref(false);

function patch(partial) {
  emit('update:filters', { ...props.filters, ...partial });
}
function setStatus(v) { patch({ status: v }); }
function setPeriodChange(v) { patch({ period: v.period, period_range: v.period_range }); }
function setCompany(v) { patch({ company: v }); }
function setSearch(e) { patch({ search: typeof e === 'string' ? e : e.target.value }); }

function hasAny() {
  return Boolean(
    props.filters.status?.length ||
    props.filters.period !== 'any' ||
    props.filters.company ||
    props.filters.search,
  );
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-2 mb-4">
    <!-- Desktop search input -->
    <div class="flex-1 min-w-[180px] max-w-md hidden md:block">
      <TextInput
        :modelValue="filters.search"
        placeholder="Search by run name…"
        @update:modelValue="(v) => setSearch(v)"
      >
        <template #prefix><Search :size="14" class="text-gray-400" /></template>
      </TextInput>
    </div>

    <!-- Desktop filter chips -->
    <div class="hidden md:flex items-center gap-2 flex-wrap">
      <StatusFilter :modelValue="filters.status" @update:modelValue="setStatus" />
      <PeriodFilter
        :modelValue="filters.period"
        :range="filters.period_range"
        @change="setPeriodChange"
      />
      <CompanyFilter
        :modelValue="filters.company"
        @update:modelValue="setCompany"
        @visible="(v) => (companyVisible = v)"
      />
      <Button v-if="hasAny()" variant="ghost" icon-left="lucide-x" label="Clear filters" @click="$emit('clear')" />
    </div>

    <!-- Mobile compact: search + Filters button -->
    <div class="flex md:hidden w-full items-center gap-2">
      <div class="flex-1">
        <TextInput
          :modelValue="filters.search"
          placeholder="Search…"
          @update:modelValue="(v) => setSearch(v)"
        >
          <template #prefix><Search :size="14" class="text-gray-400" /></template>
        </TextInput>
      </div>
      <Button variant="outline" icon-left="lucide-filter" label="Filters" @click="sheetOpen = true" />
    </div>

    <!-- Mobile filter sheet -->
    <BottomSheet v-model:open="sheetOpen" title="Filters">
      <div class="space-y-3 px-4 pb-4">
        <div class="space-y-1">
          <FormLabel label="Status" />
          <StatusFilter :modelValue="filters.status" @update:modelValue="setStatus" />
        </div>
        <div class="space-y-1">
          <FormLabel label="Period" />
          <PeriodFilter
            :modelValue="filters.period"
            :range="filters.period_range"
            @change="setPeriodChange"
          />
        </div>
        <div v-if="companyVisible" class="space-y-1">
          <FormLabel label="Company" />
          <CompanyFilter
            :modelValue="filters.company"
            @update:modelValue="setCompany"
            @visible="(v) => (companyVisible = v)"
          />
        </div>
        <div class="flex items-center justify-between border-t pt-3">
          <Button variant="ghost" label="Clear all" @click="$emit('clear')" />
          <Button variant="solid" label="Done" @click="sheetOpen = false" />
        </div>
      </div>
    </BottomSheet>
  </div>
</template>
