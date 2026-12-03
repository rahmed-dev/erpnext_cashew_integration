<script setup>
// f012 c006 — expense breakdown as a treemap.
//
// D3.b: treemap, NOT sunburst. f011's scan found `sub_category_fk` unused on
// every row in both exports, so the category dimension is flat today and a
// sunburst would degenerate into the donut the dashboard already carries. The
// data contract below is nevertheless hierarchical — every node has a `children`
// array, empty today — so moving to a sunburst later is a chart-type change in
// this one component rather than a reshape of what the server sends.
//
// AREA CANNOT SHOW A NEGATIVE. A treemap tile's meaning is its area, and there
// is no area smaller than none. `expense_by_category` reports the NET movement
// per category, so a category whose refunds outweigh its spending in the period
// comes through negative and simply cannot be drawn here. It is excluded from
// the tiles and named underneath with its figure, because a category that
// silently vanishes from a breakdown is the reader's problem, not ours.
// f017 c007 — frappe-ui/charts has no treemap, so this is a custom chart built
// from the library's own parts (frappe-ui charts docs, "Custom charts"): the
// plot through useChart, inside ChartCard and ChartContainer, with colours from
// useChartTokens. It looks like the other dashboard charts and shares their
// title, states and theme.
import { computed, ref } from 'vue';
import { TreemapChart } from 'echarts/charts';
import { TooltipComponent } from 'echarts/components';
import {
  ChartCard, ChartContainer, paletteColors, registerChartModules, useChart, useChartTokens,
} from 'frappe-ui/charts';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';
import { moneyFormat, compactFormat } from '@/charts/format';

registerChartModules([TreemapChart, TooltipComponent]);

const props = defineProps({
  series: { type: [Object, null], default: null },
  currency: { type: String, default: 'PKR' },
});

const rows = computed(() => props.series?.expense_by_category || []);

/**
 * The hierarchy-ready node contract. Every row becomes one node with an empty
 * `children` array; when Cashew sub-categories are eventually imported this
 * function is the only thing that changes.
 */
const nodes = computed(() =>
  rows.value
    .map((r) => ({
      name: r.label,
      value: r.total || 0,
      children: [],
      // Only the server's "(Other)" tile carries these — the categories it
      // folded. Named in its tooltip so the tile is readable on its own terms
      // rather than being an amount with no account of itself.
      members: r.members || [],
    }))
    .filter((n) => n.value > 0.005)
    .sort((a, b) => b.value - a.value),
);

// A tooltip taller than the window is worse than a truncated one: it clips at
// an arbitrary point with no indication anything was cut. The tail is counted
// instead, and the footnote below the chart carries every name regardless.

/** Categories that netted to zero or below — drawable nowhere, listed instead. */
const excluded = computed(() =>
  rows.value
    .filter((r) => (r.total || 0) <= 0.005)
    .map((r) => ({ label: r.label, total: r.total || 0 }))
    .sort((a, b) => a.total - b.total),
);

const total = computed(() => nodes.value.reduce((sum, n) => sum + n.value, 0));

/** The categories the server folded into "(Other)", named in full. */
const folded = computed(() => nodes.value.find((n) => n.members.length)?.members || []);

// The header counts CATEGORIES, not tiles. "(Other)" is one tile standing for
// many, so counting tiles would under-report the breakdown by the size of the
// fold — eleven tiles over thirty categories reading as eleven.
const categoryCount = computed(
  () => nodes.value.length - (folded.value.length ? 1 : 0) + folded.value.length,
);
const hasData = computed(() => nodes.value.length > 0 && total.value > 0.005);

const plotEl = ref();
const { tokens } = useChartTokens(plotEl);

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

const option = computed(() => {
  if (!hasData.value) return undefined;
  const money = moneyFormat(props.currency);
  const compact = compactFormat(props.currency);
  const sum = total.value || 1;
  const colors = paletteColors('categorical', tokens.value, nodes.value.length);

  return {
    tooltip: {
      trigger: 'item',
      formatter: (p) => {
        const share = ((p.value / sum) * 100).toFixed(1);
        const members = p.data?.members || [];
        const extra = members.length ? `<br>${members.length} small categories, listed below the chart` : '';
        return `<b>${escapeHtml(p.name)}</b><br>${money(p.value)} · ${share}%${extra}`;
      },
    },
    series: [
      {
        type: 'treemap',
        roam: false,
        nodeClick: false,
        breadcrumb: { show: false },
        animationDuration: 300,
        top: 0,
        left: 0,
        right: 0,
        bottom: 0,
        itemStyle: { borderWidth: 0, gapWidth: 2 },
        label: {
          show: true,
          color: '#ffffff',
          fontSize: 11,
          lineHeight: 15,
          overflow: 'truncate',
          formatter: (p) => `${p.name}\n${compact(p.value)}`,
        },
        labelLayout: { hideOverlap: true },
        data: nodes.value.map((n, i) => ({ ...n, itemStyle: { color: colors[i] } })),
      },
    ],
  };
});

useChart({ container: plotEl, option: () => option.value });
</script>

<template>
  <div>
    <ChartCard class="h-80">
      <ChartContainer
        title="Where the money went"
        subtitle="Expense by category, tile area proportional to the amount"
        :empty="!hasData"
      >
        <template v-if="hasData" #actions>
          <div class="text-right">
            <AmountDisplay :amount="total" :currency="currency" class="text-base font-semibold" />
            <div class="mt-0.5 text-xs text-ink-gray-5">{{ categoryCount }} categories</div>
          </div>
        </template>
        <template #empty>No expense was posted in this period.</template>
        <div ref="plotEl" class="h-full w-full" role="img" aria-label="Expense by category, sized by amount" />
      </ChartContainer>
    </ChartCard>

    <!-- "(Other)" is a tile with no name of its own; this names each category in it,
         so no category is reachable only by hovering. -->
    <p v-if="folded.length" class="mt-3 text-xs leading-snug text-ink-gray-5">
      Folded into (Other), each too small for a tile:
      <span v-for="(m, i) in folded" :key="m.label">
        <span class="text-ink-gray-7">{{ m.label }}</span>
        (<AmountDisplay :amount="m.total" :currency="currency" />){{ i < folded.length - 1 ? ', ' : '' }}
      </span>
    </p>

    <!-- See the note at the top of this file: these cannot be tiles, so they
         are stated in words rather than dropped. -->
    <p v-if="excluded.length" class="mt-3 text-xs leading-snug text-ink-gray-5">
      Not shown, because the period nets to zero or a refund:
      <span v-for="(e, i) in excluded" :key="e.label">
        <span class="text-ink-gray-7">{{ e.label }}</span>
        (<AmountDisplay :amount="e.total" :currency="currency" signed />){{ i < excluded.length - 1 ? ', ' : '' }}
      </span>
    </p>
  </div>
</template>
