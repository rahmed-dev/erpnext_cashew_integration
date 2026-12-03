<script setup>
// f012 c007 — calendar heatmap of daily spend density.
//
// Reads c002's `daily_spend` block, which is ALWAYS daily whatever the period
// length: a calendar is a day grid by nature, so it never follows the series'
// daily/monthly granularity switch.
//
// THE SCALE IS CAPPED AT A PERCENTILE, NOT THE MAXIMUM. Spending is long-tailed
// — one rent day or one equipment purchase is an order of magnitude above a
// normal day — and anchoring the colour ramp at the true maximum pushes every
// ordinary day into the palest band, leaving a grid that says nothing except
// "one day was big". The ramp therefore tops out near the 94th percentile of
// spending days and the days above it share the darkest colour, which is stated
// under the chart rather than left for the reader to discover.
//
// Days that net to zero are drawn as empty cells rather than the lightest
// colour, so "nothing happened" is visually distinct from "a little happened".
// A day whose refunds outweigh its spending is uncolourable on a scale that
// starts at zero, so it is left empty too and counted in words underneath.
// f017 c007 — drawn by the frappe-ui CalendarHeatmapChart.
import { computed } from 'vue';
import { ChartCard, CalendarHeatmapChart } from 'frappe-ui/charts';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';
import { moneyFormat } from '@/charts/format';

const props = defineProps({
  days: { type: Array, default: () => [] },
  currency: { type: String, default: 'PKR' },
  series: { type: [Object, null], default: null },
});

const dashboardIsDaily = computed(
  () => !props.series || props.series.granularity === 'daily',
);

const rows = computed(() => (props.days || []).filter((d) => d && d.date));

const spendDays = computed(() =>
  rows.value.map((d) => d.amount || 0).filter((v) => v > 0.005),
);

const hasData = computed(() => spendDays.value.length > 0);

/**
 * The 94th percentile of days that carried spending. Zero days are excluded
 * from the ranking — on a period with weekends and gaps they are most of the
 * grid, and including them would drag the cap down to near nothing.
 */
const cap = computed(() => {
  const sorted = [...spendDays.value].sort((a, b) => a - b);
  if (!sorted.length) return 1;
  const idx = Math.floor(0.94 * (sorted.length - 1));
  return sorted[idx] || sorted[sorted.length - 1] || 1;
});

const peak = computed(() => Math.max(0, ...spendDays.value));
const cappedCount = computed(() => spendDays.value.filter((v) => v > cap.value).length);
const refunds = computed(() => rows.value.filter((d) => (d.amount || 0) < -0.005));
const refundTotal = computed(() =>
  refunds.value.reduce((sum, d) => sum + Math.abs(d.amount || 0), 0),
);

// Only spending days carry a value; a refund day draws uncoloured, since the
// scale starts at zero.
const cells = computed(() => (hasData.value
  ? rows.value.filter((d) => (d.amount || 0) > 0.005).map((d) => ({ date: d.date, spent: d.amount }))
  : []));
const start = computed(() => rows.value[0]?.date);
const end = computed(() => rows.value[rows.value.length - 1]?.date);
const subtitle = computed(() => (dashboardIsDaily.value
  ? 'One cell per day, darker means more spent'
  : 'One cell per day, darker means more spent — always daily, whatever width the rest of the dashboard is set to'));
</script>

<template>
  <div>
    <ChartCard class="h-80">
      <CalendarHeatmapChart
        title="Spending calendar"
        :subtitle="subtitle"
        :data="cells"
        date="date"
        value="spent"
        :start="start"
        :end="end"
        week-start="monday"
        :min="0"
        :max="cap"
        :format="moneyFormat(currency)"
        :palette="['var(--cs-accent-50)', 'var(--cs-accent)', 'var(--cs-accent-700)']"
      >
        <template v-if="hasData" #actions>
          <span class="text-xs text-ink-gray-5">{{ spendDays.length }} days with spending</span>
        </template>
        <template #empty>No expense was posted on any day in this period.</template>
      </CalendarHeatmapChart>
    </ChartCard>

    <p v-if="hasData" class="mt-2 text-xs leading-snug text-ink-gray-5">
      The colour scale stops near the 94th percentile so ordinary days stay
      readable.
      <template v-if="cappedCount">
        {{ cappedCount }} {{ cappedCount === 1 ? 'day is' : 'days are' }} above it,
        peaking at <AmountDisplay :amount="peak" :currency="currency" />, and all
        share the darkest shade.
      </template>
      <template v-if="refunds.length">
        {{ refunds.length }} {{ refunds.length === 1 ? 'day' : 'days' }} netted to a
        refund of <AmountDisplay :amount="refundTotal" :currency="currency" /> in total
        and {{ refunds.length === 1 ? 'is' : 'are' }} left uncoloured, since the scale
        starts at zero.
      </template>
    </p>
  </div>
</template>
