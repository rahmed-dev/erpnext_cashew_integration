<script setup>
// f012 c013 — spending limits, from Cashew's non-income budgets.
//
// It shares c009's cycle grid and its filter rule (D3.d): several cycles in
// view get a bar each against the limit line, one cycle gets a single bar.
// THE COLOUR TREATMENT INVERTS. Beating a savings goal is good and c009 turns
// green at 100%; beating a spending limit is the failure the limit exists to
// catch, so here crossing 100% turns the expense hue. The two cards sit beside
// each other and must not teach the reader that "full bar" means one thing on
// the left and the opposite on the right — hence the explicit "over"/"left"
// wording on both, rather than a bare percentage.
//
// The limit is NEVER pro-rated (D3.d) and a cycle with no matching spending is
// a zero rather than a gap: a month where the category went untouched is a
// month under the limit, which is worth seeing.
//
// An unfinished cycle is drawn at reduced opacity and labelled, because a
// half-elapsed month sitting under its limit has not passed anything yet.
// f017 c007 — the per-cycle bars are a frappe-ui BarChart with the limit as a
// reference line; a single cycle is a frappe-ui Progress bar.
import { computed } from 'vue';
import { Progress } from 'frappe-ui';
import { ChartCard, BarChart } from 'frappe-ui/charts';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';
import { moneyFormat, compactFormat, SERIES_COLOR } from '@/charts/format';
import { selectBudgets, cycleLabel, cycleAxisLabel, cyclePercent, reoccurrenceLabel } from '@/utils/budget';

const props = defineProps({
  cycles: { type: Array, default: () => [] },
  currency: { type: String, default: 'PKR' },
});

const limits = computed(() => selectBudgets(props.cycles, { income: false }));
const hasLimits = computed(() => limits.value.length > 0);

const summaries = computed(() =>
  Object.fromEntries(
    limits.value.map((budget) => {
      const list = budget.cycles;
      const spent = list.reduce((sum, c) => sum + (c.spent || 0), 0);
      const closed = list.filter((c) => !c.partial);
      return [budget.budget, {
        spent,
        blown: closed.filter((c) => cyclePercent(c) >= 100).length,
        closed: closed.length,
        multi: list.length > 1,
        partial: list.some((c) => c.partial),
        single: list.length === 1 ? list[0] : null,
      }];
    }),
  ),
);

const money = computed(() => moneyFormat(props.currency));
const compact = computed(() => compactFormat(props.currency));

/** One row per cycle: what was spent, the limit, and what is left or over. */
function chartRows(budget) {
  // One bar per budget cycle, on the budget's own grid (Riz, 2026-12-03: a weekly
  // limit shows the weeks of the chosen period; a monthly limit shows months).
  return budget.cycles.map((cycle) => {
    const over = (cycle.spent || 0) - (cycle.amount || 0);
    return {
      cycle: cycleAxisLabel(cycle),
      range: cycleLabel(cycle),
      spent: cycle.partial ? 0 : Math.max(0, cycle.spent || 0),
      running: cycle.partial ? Math.max(0, cycle.spent || 0) : 0,
      limit: cycle.amount || 0,
      left: over > 0 ? 0 : -over,
      over: over > 0 ? over : 0,
      percent: cyclePercent(cycle),
      partial: !!cycle.partial,
    };
  });
}

/** A bucket that adds up 4 or 5 weekly cycles has its own limit: one flat line
 *  only when every bar has the same limit, else the limit is a line series. */
function flatLimit(budget) {
  const rows = chartRows(budget);
  return rows.every((r) => Math.abs(r.limit - rows[0].limit) < 0.005);
}

/**
 * Inverted against the savings card: at or over the limit is the expense hue
 * (an echarts colour callback per bar). A cycle still running is its own
 * series, in gray, because it has not finished.
 */
function seriesConfig(budget) {
  const rows = chartRows(budget);
  return {
    spent: {
      label: 'Spent',
      format: money.value,
      stackName: 'cycle',
      echartOptions: {
        itemStyle: { color: (p) => (rows[p.dataIndex]?.percent >= 100 ? SERIES_COLOR.expense : SERIES_COLOR.accent) },
      },
    },
    running: { label: 'Still running', color: SERIES_COLOR.transfer, format: money.value, stackName: 'cycle' },
    limit: { label: 'Limit', type: 'line', color: SERIES_COLOR.transfer, format: money.value },
  };
}
const tooltipColumns = computed(() => [
  { name: 'range', label: 'Cycle' },
  { name: 'limit', label: 'Limit', format: money.value },
  { name: 'left', label: 'Left', format: money.value },
  { name: 'over', label: 'Over by', format: money.value },
]);

/**
 * The single cycle is a progress bar, not a one-bar chart: one value against one
 * threshold. It is scaled against the LIMIT, so an overshoot fills it and the
 * amount over is written beside it.
 */
function singleBar(cycle) {
  const percent = cyclePercent(cycle);
  return {
    percent,
    value: Math.min(100, Math.max(0, percent)),
    over: (cycle.spent || 0) - (cycle.amount || 0),
  };
}
</script>

<template>
  <ChartCard v-if="hasLimits" class="p-4">
    <header class="mb-3">
      <h3 class="text-base font-semibold text-ink-gray-9">Spending limits</h3>
      <p class="text-sm text-ink-gray-5">Against the limit set in Cashew, never pro-rated</p>
    </header>

    <div
      v-for="budget in limits"
      :key="budget.budget"
      class="mt-3 border-t pt-3 first:mt-0 first:border-t-0 first:pt-0"
    >
      <div class="flex items-start justify-between gap-4">
        <div>
          <div class="text-sm font-medium text-ink-gray-9">{{ budget.label }}</div>
          <div class="text-xs text-ink-gray-5">
            <AmountDisplay :amount="budget.amount" :currency="currency" />
            {{ reoccurrenceLabel(budget) }}
          </div>
        </div>
        <div class="shrink-0 text-right">
          <AmountDisplay
            :amount="summaries[budget.budget].spent"
            :currency="currency"
            class="text-sm font-semibold"
          />
          <div class="mt-0.5 text-xs text-ink-gray-5">
            <template v-if="summaries[budget.budget].multi">
              over the limit in {{ summaries[budget.budget].blown }} of
              {{ summaries[budget.budget].closed }} finished cycles
            </template>
            <template v-else>spent this cycle</template>
          </div>
        </div>
      </div>

      <div v-if="summaries[budget.budget].multi" class="mt-2 h-56">
        <BarChart
          :data="chartRows(budget)"
          x="cycle"
          :y="flatLimit(budget) ? ['spent', 'running'] : ['spent', 'running', 'limit']"
          :series-config="seriesConfig(budget)"
          :tooltip-columns="tooltipColumns"
          :y-axis="{ format: compact }"
          :reference-lines="flatLimit(budget) ? [{ value: chartRows(budget)[0]?.limit || 0, label: `Limit ${compact(chartRows(budget)[0]?.limit || 0)}`, dashed: true }] : []"
        />
      </div>

      <div v-else-if="summaries[budget.budget].single" class="mt-3">
        <Progress
          :value="singleBar(summaries[budget.budget].single).value"
          size="md"
          :class="summaries[budget.budget].single.partial ? 'opacity-60' : ''"
        />
        <div class="mt-1.5 flex items-baseline justify-between text-xs">
          <span class="text-ink-gray-5">
            {{ singleBar(summaries[budget.budget].single).percent.toFixed(0) }}% of the limit
          </span>
          <span
            :class="singleBar(summaries[budget.budget].single).over > 0
              ? 'font-medium text-ink-red-4'
              : 'text-ink-gray-5'"
          >
            <AmountDisplay
              :amount="Math.abs(singleBar(summaries[budget.budget].single).over)"
              :currency="currency"
            />
            {{ singleBar(summaries[budget.budget].single).over > 0 ? 'over' : 'left' }}
          </span>
        </div>
      </div>

      <p v-if="summaries[budget.budget].partial" class="mt-2 text-xs leading-snug text-ink-gray-5">
        A cycle here runs past the end of the period you are viewing, so it is drawn
        in gray: it has not finished, and a bar under the limit today may still cross
        it. The limit shown is the full cycle limit, not a share of it.
      </p>
    </div>
  </ChartCard>
</template>
