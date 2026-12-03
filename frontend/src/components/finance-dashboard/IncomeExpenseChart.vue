<script setup>
// f012 c003, f017 c007 — income and expense per bucket with the net as a line,
// on frappe-ui/charts. Expense draws below the axis (negated), so one stack
// shows both flows; the net line is `seriesConfig.net.type = 'line'`.
import { computed } from 'vue';
import { ChartCard, BarChart } from 'frappe-ui/charts';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';
import { moneyFormat, compactFormat, SERIES_COLOR } from '@/charts/format';
import { granularityAdjective, bucketAxisLabel, bucketTooltipLabel } from '@/utils/granularity';

const props = defineProps({
  series: { type: [Object, null], default: null },
  income: { type: [Number, null], default: 0 },
  expense: { type: [Number, null], default: 0 },
  currency: { type: String, default: 'PKR' },
});

const buckets = computed(() => props.series?.buckets || []);
const grain = computed(() => granularityAdjective(props.series));

const hasData = computed(() => buckets.value.some((_b, i) => (
  Math.abs(props.series?.income?.[i] || 0) > 0.005 || Math.abs(props.series?.expense?.[i] || 0) > 0.005
)));

// One row per bucket. `key` is the x column; the tooltip prints the wide label.
const rows = computed(() => (hasData.value ? buckets.value.map((b, i) => {
  const inc = props.series?.income?.[i] || 0;
  const exp = props.series?.expense?.[i] || 0;
  return { key: b.key, income: inc, expense: -exp, net: inc - exp };
}) : []));

const byKey = computed(() => new Map(buckets.value.map((b) => [b.key, b])));

const money = computed(() => moneyFormat(props.currency));
const seriesConfig = computed(() => ({
  income: { label: 'Income', color: SERIES_COLOR.income, stackName: 'flow', format: money.value },
  expense: { label: 'Expense', color: SERIES_COLOR.expense, stackName: 'flow', format: (v) => money.value(Math.abs(v)) },
  net: { label: 'Net', color: SERIES_COLOR.accent, type: 'line', format: money.value },
}));
const xAxis = computed(() => ({
  format: (key) => bucketTooltipLabel(byKey.value.get(key), props.series),
  echartOptions: { axisLabel: { formatter: (key) => bucketAxisLabel(byKey.value.get(key), props.series), hideOverlap: true } },
}));
const yAxis = computed(() => ({ format: compactFormat(props.currency, { unsigned: true }) }));

const chartedIncome = computed(() => props.series?.totals?.income ?? 0);
const chartedExpense = computed(() => props.series?.totals?.expense ?? 0);

/**
 * The scalars clamp each GL row at zero; the series nets. They diverge exactly
 * when an income or expense account carries a reversing posting inside the
 * period, and that divergence is worth saying out loud — a chart that quietly
 * adds up to a different number than the tile above it reads as a bug.
 */
const reconciliation = computed(() => {
  const diffs = [];
  if (Math.abs(chartedIncome.value - (props.income || 0)) > 0.01) {
    diffs.push({ label: 'income', charted: chartedIncome.value, booked: props.income || 0 });
  }
  if (Math.abs(chartedExpense.value - (props.expense || 0)) > 0.01) {
    diffs.push({ label: 'expense', charted: chartedExpense.value, booked: props.expense || 0 });
  }
  return diffs;
});

</script>

<template>
  <div>
    <ChartCard class="h-80">
      <BarChart
        title="Income vs Expense"
        :subtitle="`${grain} — expense below the axis, net as the line`"
        :data="rows"
        x="key"
        :y="['income', 'expense', 'net']"
        :series-config="seriesConfig"
        :x-axis="xAxis"
        :y-axis="yAxis"
        stacked
      >
        <template #empty>No income or expense posted this period.</template>
      </BarChart>
    </ChartCard>

    <p
      v-for="d in reconciliation"
      :key="d.label"
      class="mt-2 text-xs leading-snug text-ink-gray-5"
    >
      Charted {{ d.label }}
      <AmountDisplay :amount="d.charted" :currency="currency" class="text-ink-gray-7" />
      against
      <AmountDisplay :amount="d.booked" :currency="currency" class="text-ink-gray-7" />
      booked — the bars net reversing postings within a period, the tile above counts
      each posting as it stands.
    </p>
  </div>
</template>
