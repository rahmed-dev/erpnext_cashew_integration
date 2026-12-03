<script setup>
import { ref, computed } from 'vue';
import { Button, TextInput, FormLabel } from 'frappe-ui';
import LinkField from '@/components/shared/LinkField.vue';

const props = defineProps({
  balanceAdjustmentAccount: { type: [String, null], default: null },
  jeRoundingTolerance: { type: [Number, String], default: 0.01 },
  disabled: { type: Boolean, default: false },
});
const emit = defineEmits(['update:balanceAdjustmentAccount', 'update:jeRoundingTolerance']);

const open = ref(false);

const account = computed({
  get: () => props.balanceAdjustmentAccount || '',
  set: (v) => emit('update:balanceAdjustmentAccount', v || null),
});

function onTolerance(v) {
  emit('update:jeRoundingTolerance', v);
}
</script>

<template>
  <div class="rounded-6 border border-gray-200 bg-white">
    <Button
      variant="ghost"
      class="w-full justify-start"
      :icon-left="open ? 'lucide-chevron-down' : 'lucide-chevron-right'"
      label="Advanced"
      :aria-expanded="open"
      @click="open = !open"
    />
    <div v-if="open" class="px-3 pb-3 space-y-3 border-t border-gray-100 pt-3">
      <div>
        <FormLabel label="Balance adjustment account" class="mb-1" />
        <LinkField
          v-model="account"
          doctype="Account"
          :filters="{ is_group: 0 }"
          :disabled="disabled"
          placeholder="Optional"
        />
      </div>
      <div>
        <FormLabel label="JE rounding tolerance" class="mb-1" />
        <TextInput
          type="number"
          step="0.01"
          :modelValue="jeRoundingTolerance"
          :disabled="disabled"
          @update:modelValue="onTolerance"
        />
      </div>
    </div>
  </div>
</template>
