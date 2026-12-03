<script setup>
// f012 c008 — money flow as a three-column sankey.
//
// Income accounts on the left, the accounts the money landed in in the middle,
// the categories it left through on the right. The server (dashboard_series
// .money_flow) does the voucher pairing, the layer classification and the
// top-N fold; this component draws what it is handed and does not reshape it.
//
// THE DIAGRAM IS A SUBSET OF THE LEDGER, AND SAYS SO. Only Income -> Account
// and Account -> Category links can be drawn: a transfer between two accounts
// would be a link inside a single column, and a loan or an opening-balance leg
// belongs to neither end of the story this chart tells. On a real ledger the
// excluded amount is not a rounding detail — on this one it is larger than the
// drawn flow — so it is reported underneath in figures rather than left as a
// silent gap between the chart and the tiles above it.
//
// A LINK IS NOT ALWAYS AN OBSERVATION. A two-legged voucher pins the source to
// the use exactly; a voucher with several funding legs and several uses does
// not, and the server splits it proportionally. The count of such vouchers is
// stated too, because a reader tracing one ribbon deserves to know whether the
// ledger actually recorded that pairing.
// f017 c007 — drawn by the frappe-ui SankeyChart.
import { computed } from 'vue';
import { ChartCard, SankeyChart } from 'frappe-ui/charts';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';
import { moneyFormat, SERIES_COLOR } from '@/charts/format';

const props = defineProps({
  flow: { type: [Object, null], default: null },
  currency: { type: String, default: 'PKR' },
});

const nodes = computed(() => props.flow?.nodes || []);
const links = computed(() => props.flow?.links || []);
const excluded = computed(() => props.flow?.excluded || { transfers: 0, other: 0, total: 0 });
const inflow = computed(() => props.flow?.inflow || 0);
const outflow = computed(() => props.flow?.outflow || 0);
const allocated = computed(() => props.flow?.allocated_vouchers || 0);

const hasData = computed(
  () => links.value.length > 0 && (inflow.value + outflow.value) > 0.005,
);

/** One colour per column. Income and expense keep their fixed semantic hues so
 *  the sankey agrees with the trend chart; the middle column is the accent,
 *  which is where the reader's own accounts live. */
function layerColor(layer) {
  if (layer === 'Income') return SERIES_COLOR.income;
  if (layer === 'Expense') return SERIES_COLOR.expense;
  return SERIES_COLOR.accent;
}

const rows = computed(() => (hasData.value
  ? links.value.map((l) => ({ source: l.source, target: l.target, value: l.value }))
  : []));

/**
 * frappe-ui paints node N with palette colour N, in the order the nodes first
 * appear in the rows (source, then target). The palette is built in that same
 * order, so each node gets its column colour.
 */
const palette = computed(() => {
  const layerOf = Object.fromEntries(nodes.value.map((n) => [n.name, n.layer]));
  const seen = [];
  for (const r of rows.value) {
    if (!seen.includes(r.source)) seen.push(r.source);
    if (!seen.includes(r.target)) seen.push(r.target);
  }
  return seen.map((name) => layerColor(layerOf[name]));
});

/**
 * f017 (Riz, manual test: overlapping ribbons). frappe-ui places a node by its
 * links, so an account with no income in the period (Petty Cash) landed in the
 * income column and its ribbons crossed the whole chart, and an account that
 * only received (Debtors) landed in the expense column. Each node is pinned to
 * its column through echarts `depth`. `echartOptions.series` replaces the
 * library's series whole (arrays do not merge), so the style values below copy
 * frappe-ui's sankey defaults (sankeyOptions.ts): node 12 px, gap 10 px, band
 * opacity 0.4, adjacency focus; the curveness is 0.5, not 0.1, because pinned columns
 * leave long bands that read better curved. The chart card, the states and
 * the tooltip stay the library's.
 */
const DEPTH = { Income: 0, Asset: 1, Expense: 2 };
const money = computed(() => moneyFormat(props.currency));

const echartOptions = computed(() => {
  if (!hasData.value) return undefined;
  const layerOf = Object.fromEntries(nodes.value.map((n) => [n.name, n.layer]));
  const names = [];
  for (const r of rows.value) {
    if (!names.includes(r.source)) names.push(r.source);
    if (!names.includes(r.target)) names.push(r.target);
  }
  const through = (name) => Math.max(
    rows.value.filter((r) => r.target === name).reduce((a, r) => a + r.value, 0),
    rows.value.filter((r) => r.source === name).reduce((a, r) => a + r.value, 0),
  );
  const label = (layer) => ({
    show: true,
    // Income labels hang left of the first column and expense labels right of
    // the last, both in the margin; the middle labels sit over the bands, so
    // they get a backing chip.
    position: layer === 'Income' ? 'left' : 'right',
    color: 'var(--ink-gray-7)',
    fontSize: 11,
    ...(layer === 'Asset'
      ? { backgroundColor: 'var(--surface-base, #ffffff)', padding: [2, 4], borderRadius: 4 }
      : {}),
    formatter: (p) => `${p.name} · ${money.value(p.value)}`,
  });
  return {
    series: [{
      type: 'sankey',
      orient: 'horizontal',
      top: '4%',
      bottom: '4%',
      left: '17%',
      right: '19%',
      nodeWidth: 12,
      nodeGap: 10,
      draggable: false,
      emphasis: { focus: 'adjacency' },
      blur: {
        itemStyle: { opacity: 0.25 },
        lineStyle: { opacity: 0.1 },
        label: { opacity: 0.25 },
      },
      lineStyle: { color: 'source', opacity: 0.4, curveness: 0.5 },
      data: names.map((name) => ({
        name,
        value: through(name),
        depth: DEPTH[layerOf[name]] ?? 1,
        itemStyle: { color: layerColor(layerOf[name]), borderWidth: 0 },
        label: label(layerOf[name]),
      })),
      links: rows.value.map((r) => ({ source: r.source, target: r.target, value: r.value })),
    }],
  };
});

/** Nodes the server folded several accounts or categories into, named in full
 *  under the chart (the frappe-ui tooltip shows the node total only). */
const foldedNodes = computed(() => nodes.value.filter((n) => (n.members || []).length));

/** The tallest column decides the height: a column of twelve nodes squeezed
 *  into 300px is unreadable whatever the other two columns hold. */
const chartHeight = computed(() => {
  const counts = { Income: 0, Asset: 0, Expense: 0 };
  for (const n of nodes.value) counts[n.layer] = (counts[n.layer] || 0) + 1;
  const tallest = Math.max(1, ...Object.values(counts));
  return `${Math.min(640, Math.max(360, 140 + tallest * 38))}px`;
});
</script>

<template>
  <div>
    <ChartCard :style="{ height: chartHeight }">
      <SankeyChart
        title="Money flow"
        subtitle="Income, the accounts it landed in, and the categories it left through"
        :data="rows"
        source="source"
        target="target"
        value="value"
        node-align="justify"
        :format="moneyFormat(currency)"
        :palette="palette"
        :echart-options="echartOptions"
      >
        <!-- Two figures, never one sum: see the note on inflow/outflow above. -->
        <template v-if="hasData" #actions>
          <div class="flex gap-6 text-right">
            <div>
              <AmountDisplay :amount="inflow" :currency="currency" class="text-base font-semibold" />
              <div class="mt-0.5 text-xs text-ink-gray-5">income traced in</div>
            </div>
            <div>
              <AmountDisplay :amount="outflow" :currency="currency" class="text-base font-semibold" />
              <div class="mt-0.5 text-xs text-ink-gray-5">spending traced out</div>
            </div>
          </div>
        </template>
        <template #empty>No income or expense could be traced to an account in this period.</template>
      </SankeyChart>
    </ChartCard>

    <p v-for="n in foldedNodes" :key="n.name" class="mt-2 text-xs leading-snug text-ink-gray-5">
      {{ n.name }} folds in:
      <span v-for="(m, i) in n.members" :key="m.label">
        <span class="text-ink-gray-7">{{ m.label }}</span>
        (<AmountDisplay :amount="m.throughput" :currency="currency" />){{ i < n.members.length - 1 ? ', ' : '' }}
      </span>
    </p>

    <!-- The gap between this chart and the totals above it, stated in figures.
         See the note at the top of this file. -->
    <p
      v-if="hasData && excluded.total > 0.005"
      class="mt-2 text-xs leading-snug text-ink-gray-5"
    >
      <AmountDisplay :amount="excluded.total" :currency="currency" /> is not drawn
      here: <AmountDisplay :amount="excluded.transfers" :currency="currency" /> moved
      between your own accounts, which changes nothing overall, and
      <AmountDisplay :amount="excluded.other" :currency="currency" /> ran through
      loans, opening balances or refunds that net out, none of which fit the three
      columns above.
      <template v-if="allocated">
        {{ allocated }} {{ allocated === 1 ? 'entry has' : 'entries have' }} several
        sources and several uses, so their ribbons are split in proportion rather
        than recorded that way in the books.
      </template>
    </p>
  </div>
</template>
