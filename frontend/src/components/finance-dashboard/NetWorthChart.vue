<script setup>
// f012, f017 c007 — net worth at the close of each bucket, on the frappe-ui
// AreaChart. Assets and amounts owed show in the tooltip as extra columns.
import { computed } from 'vue';
import { ChartCard, AreaChart } from 'frappe-ui/charts';
import AmountDisplay from '@/components/shared/AmountDisplay.vue';
import { moneyFormat, compactFormat, SERIES_COLOR } from '@/charts/format';
import { granularityAdjective, bucketAxisLabel, bucketTooltipLabel } from '@/utils/granularity';

const props = defineProps({
  series: { type: [Object, null], default: null },
  currency: { type: String, default: 'PKR' },
});

const buckets = computed(() => props.series?.buckets || []);
const block = computed(() => props.series?.net_worth || null);
const values = computed(() => block.value?.values || []);
const grain = computed(() => granularityAdjective(props.series));

const hasData = computed(() =>
  buckets.value.length > 0 && values.value.some((v) => Math.abs(v || 0) > 0.005),
);

const opening = computed(() => block.value?.opening ?? 0);
const closing = computed(() => block.value?.closing ?? 0);
const change = computed(() => closing.value - opening.value);
const goesNegative = computed(() => values.value.some((v) => (v || 0) < -0.005));

const rows = computed(() => (hasData.value ? buckets.value.map((b, i) => ({
  key: b.key,
  net: values.value[i] || 0,
  assets: block.value?.assets?.[i] || 0,
  owed: block.value?.liabilities?.[i] || 0,
})) : []));
const byKey = computed(() => new Map(buckets.value.map((b) => [b.key, b])));

const money = computed(() => moneyFormat(props.currency));
const seriesConfig = computed(() => ({
  net: { label: 'Net worth', color: SERIES_COLOR.accent, format: money.value },
}));
const tooltipColumns = computed(() => [
  { name: 'assets', label: 'Assets', format: money.value },
  ...(block.value?.has_liabilities ? [{ name: 'owed', label: 'Owed', format: money.value }] : []),
]);
const xAxis = computed(() => ({
  format: (key) => bucketTooltipLabel(byKey.value.get(key), props.series),
  echartOptions: { axisLabel: { formatter: (key) => bucketAxisLabel(byKey.value.get(key), props.series), hideOverlap: true } },
}));
// `scale`: the axis fits the curve, not zero, so a small change stays visible.
const yAxis = computed(() => ({ format: compactFormat(props.currency), echartOptions: { scale: true } }));
const referenceLines = computed(() => (goesNegative.value ? [{ value: 0, dashed: true }] : []));
</script>

<template>
  <div>
    <ChartCard class="h-80">
      <AreaChart
        title="Net worth"
        :subtitle="`${grain} closing balance, assets less liabilities`"
        :data="rows"
        x="key"
        :y="['net']"
        :series-config="seriesConfig"
        :tooltip-columns="tooltipColumns"
        :x-axis="xAxis"
        :y-axis="yAxis"
        :reference-lines="referenceLines"
      >
        <template v-if="hasData" #actions>
          <div class="text-right">
            <AmountDisplay :amount="closing" :currency="currency" class="text-base font-semibold" />
            <div class="mt-0.5 text-xs text-ink-gray-5">
              <AmountDisplay :amount="change" :currency="currency" signed />
              this period
            </div>
          </div>
        </template>
        <template #empty>No balance-sheet account has been posted to in this period.</template>
      </AreaChart>
    </ChartCard>

    <!--
      Stated, not hidden. The negative is a property of the imported ledger —
      spending recorded without the matching funding — and a reader who sees it
      without explanation will assume the chart is broken.
    -->
    <p v-if="goesNegative" class="mt-2 text-xs leading-snug text-ink-gray-5">
      The curve runs below zero because the imported ledger records the spending
      without the opening balances or funding that preceded it. It is what the
      books say, not a charting error.
    </p>
  </div>
</template>
