<script setup>
// f017 c005 — the phone tab bar, on the frappe-ui MobileNav.
import { useRoute } from 'vue-router';
import { MobileNav, MobileNavItem } from 'frappe-ui';
import { NAV_ITEMS } from './NavItems';

const route = useRoute();
</script>

<template>
  <MobileNav aria-label="Primary">
    <MobileNavItem
      v-for="item in NAV_ITEMS"
      :key="item.route"
      :label="item.label"
      :icon="item.icon"
      :route="item.route"
      :active="item.match(route.path)"
    />
  </MobileNav>
</template>
