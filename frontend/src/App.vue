<script setup>
// f017 c005 — the frappe-ui app frame: DesktopShell + Sidebar on desktop,
// MobileShell + MobileNav on a phone. frappe-ui has no single responsive
// shell, so the frame switches on the shared md breakpoint.
import { onErrorCaptured } from 'vue';
import { toast, FrappeUIProvider, DesktopShell, MobileShell } from 'frappe-ui';
import Sidebar from '@/components/Shell/Sidebar.vue';
import MobileBottomNav from '@/components/Shell/MobileBottomNav.vue';
import { useIsMobile } from '@/state/useIsMobile';

const isMobile = useIsMobile();

onErrorCaptured((err, instance, info) => {
  // eslint-disable-next-line no-console
  console.error('[cashew] component error:', err, info, instance);
  toast.error('Something broke on this page', { description: err?.message || String(err) });
  return false;
});
</script>

<template>
  <FrappeUIProvider>
    <MobileShell v-if="isMobile" class="cashew-app text-ink-gray-9">
      <RouterView />
      <template #nav>
        <MobileBottomNav />
      </template>
    </MobileShell>

    <DesktopShell v-else class="cashew-app h-screen bg-surface-base text-ink-gray-9">
      <template #sidebar>
        <Sidebar />
      </template>
      <RouterView />
    </DesktopShell>
  </FrappeUIProvider>
</template>
