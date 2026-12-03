<script setup>
// f012 c010 — one band per asset account over the period.
//
// UNGATED per Decision 7. On this ledger Petty Cash sits deep in negative
// territory and, if the optional backfill has run, an Investment account sits
// near -447,850. Those are what the source says.
//
// THE STACKING DECISION. A stacked area only means anything when every band is
// positive: the top edge is then the total and each band's thickness is that
// account's share of it. Mix a large negative in and neither statement holds —
// ECharts stacks negatives onto their own baseline, so the top edge stops being
// the total and a reader measuring band thickness is measuring nothing. So the
// chart switches: all-positive draws stacked areas, and any account going
// negative in the window drops the whole chart to plain unstacked lines, with
// the header saying which mode is in force and why. Silently keeping the stack
// would be the failure that matters here — it looks correct and isn't.
// f017 c007 — drawn by frappe-ui/charts: a stacked AreaChart, or a LineChart
// when any account goes below zero. One column per account, keyed by index.
import { computed } from 'vue';
import { ChartCard, AreaChart, LineChart } from 'frappe-ui/charts';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';
import { moneyFormat, compactFormat } from '@/charts/format';
import { granularityAdjective, bucketAxisLabel, bucketTooltipLabel } from '@/utils/granularity';

const props = defineProps({
  series: { type: [Object, null], default: null },
  currency: { type: String, default: 'PKR' },
});

const buckets = computed(() => props.series?.buckets || []);
const accounts = computed(() => props.series?.balances || []);
const grain = computed(() => granularityAdjective(props.series));

const hasData = computed(() =>
  buckets.value.length > 0 &&
  accounts.value.some((a) => (a.values || []).some((v) => Math.abs(v || 0) > 0.005)),
);

/** Any negative anywhere in the window disqualifies the stack — see the note above. */
const hasNegative = computed(() =>
  accounts.value.some((a) => (a.values || []).some((v) => (v || 0) < -0.005)),
);
const stacked = computed(() => !hasNegative.value);

const folded = computed(
  () => accounts.value.find((a) => (a.members || []).length)?.members || [],
);

const keys = computed(() => accounts.value.map((_a, i) => `a${i}`));
const rows = computed(() => (hasData.value ? buckets.value.map((b, i) => {
  const row = { key: b.key };
  accounts.value.forEach((a, idx) => { row[`a${idx}`] = a.values?.[i] || 0; });
  return row;
}) : []));
const byKey = computed(() => new Map(buckets.value.map((b) => [b.key, b])));

const money = computed(() => moneyFormat(props.currency));
const seriesConfig = computed(() => Object.fromEntries(
  accounts.value.map((a, idx) => [`a${idx}`, { label: a.label, format: money.value }]),
));
const xAxis = computed(() => ({
  format: (key) => bucketTooltipLabel(byKey.value.get(key), props.series),
  echartOptions: { axisLabel: { formatter: (key) => bucketAxisLabel(byKey.value.get(key), props.series), hideOverlap: true } },
}));
const yAxis = computed(() => ({
  format: compactFormat(props.currency),
  echartOptions: { scale: !stacked.value },
}));
const subtitle = computed(() => (stacked.value
  ? `${grain.value} closing balance per account, stacked`
  : `${grain.value} closing balance per account — shown as separate lines, because an account below zero makes a stack unreadable`));
</script>

<template>
  <div>
    <ChartCard class="h-80">
      <component
        :is="stacked ? AreaChart : LineChart"
        title="Account balances"
        :subtitle="subtitle"
        :data="rows"
        x="key"
        :y="keys"
        :series-config="seriesConfig"
        :x-axis="xAxis"
        :y-axis="yAxis"
        :stacked="stacked"
      >
        <template #empty>No account carried a balance in this period.</template>
      </component>
    </ChartCard>

    <p v-if="folded.length" class="mt-2 text-xs leading-snug text-ink-gray-5">
      (Other) is
      <span v-for="(m, i) in folded" :key="m.label">
        <span class="text-ink-gray-7">{{ m.label }}</span>
        (<AmountDisplay :amount="m.closing" :currency="currency" signed />){{ i < folded.length - 1 ? ', ' : '' }}
      </span>, closing.
    </p>
  </div>
</template>
