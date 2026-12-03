<script setup>
/*
 * PageHeader — f017 c005. A thin wrapper over the frappe-ui page header, so the
 * pages keep one API (title, subtitle, backRoute, #meta, #actions).
 *
 * Desktop: frappe-ui PageHeader, pinned by DesktopShell above the scroll area.
 * Phone: frappe-ui PageHeaderMobile holds the back button and the title only,
 * because its side slots are capped at 35% of the width; the meta and the
 * actions render in the page, just under it.
 */
import { useSlots } from 'vue';
import {
  Button,
  PageHeader,
  PageHeaderBackButton,
  PageHeaderMobile,
  PageHeaderMobileTitle,
  PageHeaderTitle,
} from 'frappe-ui';
import { useRouter } from 'vue-router';
import { useIsMobile } from '@/state/useIsMobile';

const props = defineProps({
  title: { type: String, required: true },
  subtitle: { type: String, default: null },
  backRoute: { type: String, default: null },
});

const slots = useSlots();
const router = useRouter();
const isMobile = useIsMobile();

function goBack() {
  if (props.backRoute) router.push(props.backRoute);
}
</script>

<template>
  <template v-if="isMobile">
    <PageHeaderMobile>
      <template v-if="backRoute" #prefix>
        <PageHeaderBackButton :fallback-route="backRoute" label="Back" />
      </template>
      <PageHeaderMobileTitle :title="title" />
    </PageHeaderMobile>
    <div
      v-if="subtitle || slots.meta || slots.actions"
      class="flex flex-wrap items-center gap-2 pb-3"
    >
      <p v-if="subtitle" class="w-full text-sm text-ink-gray-5">{{ subtitle }}</p>
      <slot name="meta" />
      <div v-if="slots.actions" class="ml-auto flex flex-wrap items-center gap-2">
        <slot name="actions" />
      </div>
    </div>
  </template>

  <PageHeader v-else>
    <div class="flex min-w-0 items-center gap-2">
      <Button
        v-if="backRoute"
        variant="ghost"
        icon="lucide-chevron-left"
        :aria-label="`Back to ${backRoute}`"
        @click="goBack"
      />
      <PageHeaderTitle :title="title" />
      <span v-if="subtitle" class="hidden truncate text-sm text-ink-gray-5 lg:inline">{{ subtitle }}</span>
      <slot name="meta" />
    </div>
    <div v-if="slots.actions" class="flex shrink-0 items-center gap-2">
      <slot name="actions" />
    </div>
  </PageHeader>
</template>
