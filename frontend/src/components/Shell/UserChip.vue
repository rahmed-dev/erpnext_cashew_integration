<script setup>
import { useSession } from '@/boot';
import { Avatar, Button, Dropdown } from 'frappe-ui';

const session = useSession();

function logout() {
  window.location.href = '/api/method/logout';
}
function openProfile() {
  window.open(`/app/user/${encodeURIComponent(session.user)}`, '_blank', 'noopener');
}
function backToDesk() {
  window.location.href = '/app';
}

const options = [
  { label: 'Open profile', icon: 'lucide-user', onClick: openProfile },
  { label: 'Back to Desk', icon: 'lucide-arrow-left', onClick: backToDesk },
  { label: 'Log out', icon: 'lucide-log-out', onClick: logout },
];
</script>

<template>
  <Dropdown side="top" align="start" :options="options">
    <Button variant="ghost" class="h-auto w-full justify-start py-1.5">
      <template #prefix>
        <Avatar :label="session.fullName" :image="session.image" size="sm" />
      </template>
      <span class="min-w-0 flex-1 text-left">
        <span class="block truncate text-sm font-medium leading-tight">{{ session.fullName }}</span>
        <span class="block truncate text-xs leading-tight text-ink-gray-5">{{ session.user }}</span>
      </span>
      <template #suffix>
        <span class="lucide-chevrons-up-down size-4 text-ink-gray-5" />
      </template>
    </Button>
  </Dropdown>
</template>
