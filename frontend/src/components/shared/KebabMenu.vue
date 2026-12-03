<script setup>
import { Button, Dropdown } from 'frappe-ui';

defineProps({
  items: { type: Array, required: true }, // [{ label, icon?, action, disabled?, danger?, divider? }]
  align: { type: String, default: 'right' },
});

function normalize(items) {
  return items.filter(Boolean).map((it) => ({
    label: it.label,
    icon: it.icon,
    onClick: () => { if (!it.disabled && typeof it.action === 'function') it.action(); },
    disabled: !!it.disabled,
    isDivider: !!it.divider,
    component: undefined,
    class: it.danger ? 'text-red-600' : '',
  }));
}
</script>

<template>
  <Dropdown
    side="bottom"
    :align="align === 'left' ? 'start' : 'end'"
    :options="normalize(items)"
  >
    <Button variant="ghost" icon="lucide-more-vertical" aria-label="More actions" @click.stop />
  </Dropdown>
</template>
