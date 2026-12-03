<script setup>
import { computed } from 'vue';
import { Badge } from 'frappe-ui';
import { ArrowUp, ArrowDown, Minus } from 'lucide-vue-next';

const props = defineProps({
  current: { type: [Number, null], default: null },
  prior: { type: [Number, null], default: null },
  invert: { type: Boolean, default: false }, // expense delta is "good" when negative
});

const delta = computed(() => {
  if (props.prior == null || props.current == null) return null;
  const d = props.current - props.prior;
  if (Math.abs(d) < 0.01) return 0;
  return d;
});

const pct = computed(() => {
  if (delta.value == null || !props.prior) return null;
  return Math.round((delta.value / Math.abs(props.prior)) * 100);
});

const tone = computed(() => {
  if (delta.value == null) return 'neutral';
  if (delta.value === 0) return 'neutral';
  const positive = props.invert ? delta.value < 0 : delta.value > 0;
  return positive ? 'pos' : 'neg';
});

const Icon = computed(() => {
  if (delta.value == null || delta.value === 0) return Minus;
  return delta.value > 0 ? ArrowUp : ArrowDown;
});
</script>

<template>
  <Badge
    v-if="delta != null"
    size="sm"
    variant="subtle"
    :theme="tone === 'pos' ? 'green' : tone === 'neg' ? 'red' : 'gray'"
  >
    <template #prefix><component :is="Icon" :size="10" /></template>
    <span v-if="pct != null">{{ Math.abs(pct) }}%</span>
  </Badge>
</template>
