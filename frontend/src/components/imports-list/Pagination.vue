<script setup>
import { computed } from 'vue';
import { Button } from 'frappe-ui';

const props = defineProps({
  start: { type: Number, required: true },
  length: { type: Number, required: true },
  total: { type: Number, required: true },
});
const emit = defineEmits(['page']);

const pageCount = computed(() => Math.max(1, Math.ceil(props.total / props.length)));
const currentPage = computed(() => Math.floor(props.start / props.length) + 1);

function buttons() {
  const total = pageCount.value;
  const cur = currentPage.value;
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);
  if (cur <= 4) return [1, 2, 3, 4, 5, '…', total];
  if (cur >= total - 3) return [1, '…', total - 4, total - 3, total - 2, total - 1, total];
  return [1, '…', cur - 1, cur, cur + 1, '…', total];
}

function go(p) {
  if (typeof p !== 'number') return;
  const next = (p - 1) * props.length;
  if (next === props.start) return;
  emit('page', { start: next, length: props.length });
}
</script>

<template>
  <nav v-if="total > length" class="mt-4 flex items-center justify-between text-sm" aria-label="Pagination">
    <p class="text-ink-gray-5">
      Showing {{ start + 1 }}–{{ Math.min(start + length, total) }} of {{ total }}
    </p>
    <div class="flex items-center gap-1">
      <Button
        variant="ghost"
        icon="lucide-chevron-left"
        :disabled="currentPage === 1"
        aria-label="Previous page"
        @click="go(currentPage - 1)"
      />
      <template v-for="(p, idx) in buttons()" :key="`${p}-${idx}`">
        <Button
          v-if="typeof p === 'number'"
          :variant="p === currentPage ? 'solid' : 'ghost'"
          :label="String(p)"
          :aria-current="p === currentPage ? 'page' : undefined"
          @click="go(p)"
        />
        <span v-else class="px-1 text-ink-gray-4">…</span>
      </template>
      <Button
        variant="ghost"
        icon="lucide-chevron-right"
        :disabled="currentPage === pageCount"
        aria-label="Next page"
        @click="go(currentPage + 1)"
      />
    </div>
  </nav>
</template>
