<script setup>
// f017 c005 — the desktop nav panel, on the frappe-ui Sidebar.
import { useRoute } from 'vue-router';
import { Sidebar, SidebarHeader, SidebarItem } from 'frappe-ui';
import { Landmark } from 'lucide-vue-next';
import { NAV_ITEMS } from './NavItems';
import UserChip from './UserChip.vue';
import RealtimeStatusIndicator from './RealtimeStatusIndicator.vue';

const route = useRoute();

const appMenu = [
  { label: 'Back to Desk', icon: 'lucide-arrow-left', onClick: () => { window.location.href = '/app'; } },
];
</script>

<template>
  <Sidebar :collapsible="false" aria-label="Primary">
    <SidebarHeader title="Cashew" subtitle="Imports and finance" :menu-items="appMenu">
      <template #prefix>
        <span class="flex h-full w-full items-center justify-center bg-cs-accent-50 text-cs-accent">
          <Landmark :size="16" />
        </span>
      </template>
    </SidebarHeader>

    <div class="flex-1 overflow-y-auto px-2 py-1">
      <SidebarItem
        v-for="item in NAV_ITEMS"
        :key="item.route"
        :label="item.label"
        :icon="item.icon"
        :route="item.route"
        :active="item.match(route.path)"
      />
    </div>

    <div class="shrink-0 space-y-2 border-t px-2 py-2">
      <RealtimeStatusIndicator class="px-2" />
      <UserChip />
    </div>
  </Sidebar>
</template>
