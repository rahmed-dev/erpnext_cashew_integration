<script setup>
import { computed, ref } from 'vue';
import { Button, DateRangePicker, Dialog, Dropdown } from 'frappe-ui';

const props = defineProps({
  modelValue: { type: String, default: 'any' },
  range: { type: Object, default: null },
});
// One event per change: period and range must reach the page in one update,
// else the second patch spreads stale props and writes back the old period.
const emit = defineEmits(['change']);

const OPTIONS = [
  { value: 'any',           label: 'Any time' },
  { value: 'this-month',    label: 'This month' },
  { value: 'last-month',    label: 'Last month' },
  { value: 'last-3-months', label: 'Last 3 months' },
  { value: 'custom',        label: 'Custom…' },
];

const customOpen = ref(false);
const customRange = ref([]);

const menu = computed(() => OPTIONS.map((opt) => ({
  label: opt.label,
  icon: props.modelValue === opt.value ? 'lucide-check' : undefined,
  onClick: () => pick(opt),
})));

function pick(opt) {
  if (opt.value === 'custom') {
    customRange.value = props.range?.start && props.range?.end ? [props.range.start, props.range.end] : [];
    customOpen.value = true;
    return;
  }
  emit('change', { period: opt.value, period_range: null });
}
function saveCustom() {
  if (customRange.value.length !== 2) return;
  const [start, end] = customRange.value;
  emit('change', { period: 'custom', period_range: { start, end } });
  customOpen.value = false;
}

function currentLabel() {
  return OPTIONS.find((o) => o.value === props.modelValue)?.label || 'Any time';
}
</script>

<template>
  <div>
    <Dropdown :options="menu" side="bottom" align="start">
      <Button :variant="modelValue !== 'any' ? 'subtle' : 'outline'" icon-right="lucide-chevron-down">
        Period: {{ currentLabel() }}
      </Button>
    </Dropdown>

    <Dialog v-model="customOpen" title="Custom period" size="sm">
      <template #default>
        <DateRangePicker
          :modelValue="customRange"
          label="From and to"
          placeholder="Pick two dates"
          @update:modelValue="(v) => (customRange = v || [])"
        />
      </template>
      <template #actions>
        <div class="flex justify-end gap-2">
          <Button variant="ghost" label="Cancel" @click="customOpen = false" />
          <Button variant="solid" label="Apply" :disabled="customRange.length !== 2" @click="saveCustom" />
        </div>
      </template>
    </Dialog>
  </div>
</template>
