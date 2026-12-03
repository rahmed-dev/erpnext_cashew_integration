<script setup>
// f012 c009 — savings goals, from Cashew's income budgets.
//
// D3.d decides the shape, and it is the filter that decides, not a setting: a
// filter spanning SEVERAL cycles gets a bar per cycle against the target line,
// because the question then is "do I hit this most months"; a filter spanning
// ONE cycle or less gets the gauge, because the question is "where am I in
// this one". Both come from the same server-side cycle grid — cycle length is
// the budget's own reoccurrence and period_length, never assumed monthly.
//
// THE TARGET IS NEVER PRO-RATED (D3.d). Viewing a monthly goal through half a
// month does not halve the target; it shows the whole target and marks the
// cycle unfinished. A pro-rated figure would be one no one ever set.
//
// OVER-ACHIEVEMENT IS SHOWN, NOT CLIPPED. The gauge's axis extends past 100%
// when the goal is beaten, since capping the needle at the target would make
// beating it by half look identical to just reaching it. A cycle with no
// matching transactions is a zero, not a gap — a month where nothing was saved
// is a missed target, and drawing it as absent hides the miss.
//
// The card renders nothing at all when there is no goal, or when the target is
// zero: a dial at zero out of zero is not information.
// f017 c007 — one cycle is a frappe-ui Progress bar (frappe-ui/charts has no
// gauge); more cycles are a frappe-ui BarChart with the target as a reference line.
import { computed } from 'vue';
import { Progress } from 'frappe-ui';
import { BarChart, ChartCard } from 'frappe-ui/charts';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';
import { moneyFormat, compactFormat, SERIES_COLOR } from '@/charts/format';
import { selectBudgets, cycleLabel, cycleAxisLabel, cyclePercent, reoccurrenceLabel } from '@/utils/budget';

const props = defineProps({
  cycles: { type: Array, default: () => [] },
  currency: { type: String, default: 'PKR' },
});

const goals = computed(() => selectBudgets(props.cycles, { income: true }));
const hasGoals = computed(() => goals.value.length > 0);

const money = computed(() => moneyFormat(props.currency));
const compact = computed(() => compactFormat(props.currency));

/** One row per cycle; a cycle still running is its own gray series. */
function chartRows(budget) {
  // One bar per budget cycle, on the budget's own grid.
  return budget.cycles.map((cycle) => ({
    cycle: cycleAxisLabel(cycle),
    range: cycleLabel(cycle),
    // f017 (Riz, manual test): a month that spent more than it earned is a
    // negative bar below the axis, not a hidden one. Clipping it at zero made
    // the bars disagree with the total beside them.
    saved: cycle.partial ? 0 : (cycle.spent || 0),
    running: cycle.partial ? (cycle.spent || 0) : 0,
    target: cycle.amount || 0,
    percent: cyclePercent(cycle),
  }));
}

/** A bucket that adds up 4 or 5 weekly cycles has its own target: one flat line
 *  only when every bar has the same target, else the target is a line series. */
function flatTarget(budget) {
  const rows = chartRows(budget);
  return rows.every((r) => Math.abs(r.target - rows[0].target) < 0.005);
}

/** Hit colour when the target is met, accent while still short of it. */
function seriesConfig(budget) {
  const rows = chartRows(budget);
  return {
    saved: {
      label: 'Saved',
      format: money.value,
      stackName: 'cycle',
      echartOptions: {
        itemStyle: {
          color: (p) => {
            const row = rows[p.dataIndex];
            if (row?.saved < 0) return SERIES_COLOR.expense;
            return row?.percent >= 100 ? SERIES_COLOR.income : SERIES_COLOR.accent;
          },
        },
      },
    },
    running: { label: 'Still running', color: SERIES_COLOR.transfer, format: money.value, stackName: 'cycle' },
    target: { label: 'Target', type: 'line', color: SERIES_COLOR.transfer, format: money.value },
  };
}
const tooltipColumns = computed(() => [
  { name: 'range', label: 'Cycle' },
  { name: 'target', label: 'Target', format: money.value },
  { name: 'percent', label: 'Of target', format: (v) => `${Number(v || 0).toFixed(0)}%` },
]);

/** The single cycle: progress against the target, with the amounts as text. */
function single(budget) {
  const cycle = budget.cycles[0];
  const percent = cyclePercent(cycle);
  return {
    percent,
    value: Math.min(100, Math.max(0, percent)),
    saved: cycle.spent || 0,
    target: cycle.amount || 0,
  };
}

/** Per-goal headline figures, computed once rather than per template read. */
const summaries = computed(() =>
  Object.fromEntries(
    goals.value.map((budget) => {
      const list = budget.cycles;
      return [budget.budget, {
        saved: list.reduce((sum, c) => sum + (c.spent || 0), 0),
        met: list.filter((c) => !c.partial && cyclePercent(c) >= 100).length,
        finished: list.filter((c) => !c.partial).length,
        multi: list.length > 1,
        partial: list.some((c) => c.partial),
      }];
    }),
  ),
);
</script>

<template>
  <ChartCard v-if="hasGoals" class="p-4">
    <header class="mb-3">
      <h3 class="text-base font-semibold text-ink-gray-9">Savings goals</h3>
      <p class="text-sm text-ink-gray-5">Against the target set in Cashew, never pro-rated</p>
    </header>

    <div
      v-for="budget in goals"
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
            :amount="summaries[budget.budget].saved"
            :currency="currency"
            signed
            class="text-sm font-semibold"
          />
          <div class="mt-0.5 text-xs text-ink-gray-5">
            <template v-if="summaries[budget.budget].multi">
              {{ summaries[budget.budget].met }} of {{ summaries[budget.budget].finished }} cycles met
            </template>
            <template v-else>saved this cycle</template>
          </div>
        </div>
      </div>

      <div v-if="summaries[budget.budget].multi" class="mt-2 h-56">
        <BarChart
          :data="chartRows(budget)"
          x="cycle"
          :y="flatTarget(budget) ? ['saved', 'running'] : ['saved', 'running', 'target']"
          :series-config="seriesConfig(budget)"
          :tooltip-columns="tooltipColumns"
          :y-axis="{ format: compact }"
          :reference-lines="flatTarget(budget) ? [{ value: chartRows(budget)[0]?.target || 0, label: `Target ${compact(chartRows(budget)[0]?.target || 0)}`, dashed: true }] : []"
        />
      </div>

      <div v-else class="mt-3">
        <Progress :value="single(budget).value" size="md" />
        <div class="mt-1.5 flex items-baseline justify-between text-xs text-ink-gray-5">
          <span :class="single(budget).percent >= 100 ? 'font-medium text-ink-green-3' : ''">
            {{ single(budget).percent.toFixed(0) }}% of the target
          </span>
          <span>
            <AmountDisplay :amount="single(budget).saved" :currency="currency" />
            of
            <AmountDisplay :amount="single(budget).target" :currency="currency" />
          </span>
        </div>
      </div>

      <p v-if="summaries[budget.budget].partial" class="mt-2 text-xs leading-snug text-ink-gray-5">
        A cycle here runs past the end of the period you are viewing, so its figure
        covers only the part inside it. The target is the full cycle target either
        way — it is not scaled down to match a shorter view.
      </p>
    </div>
  </ChartCard>
</template>
