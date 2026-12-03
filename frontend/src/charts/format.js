// f017 c007 — the shared value formats and series colours of the dashboard
// charts, which are drawn by frappe-ui/charts. One place, so every chart prints
// money and colours income and expense the same way.
import { formatAmount } from '@/utils/money';

/** Full amount with the currency prefix, for tooltips: Rs 12,345.00. */
export function moneyFormat(currency = 'PKR') {
  return (v) => formatAmount(v ?? 0, currency);
}

/**
 * Short amount for axis ticks: Rs 12.3L, -Rs 45K. `unsigned` drops the sign, for
 * the income and expense chart, where expense draws below the axis.
 */
export function compactFormat(currency = 'PKR', { unsigned = false } = {}) {
  return (v) => {
    const n = v ?? 0;
    const text = formatAmount(Math.abs(n), currency, { compact: true });
    return !unsigned && n < 0 ? `-${text}` : text;
  };
}

// Fixed hues for meaning that must read the same under every accent preset.
export const SERIES_COLOR = {
  income: '#0f9d76',
  expense: '#e11d48',
  transfer: '#8b8d98',
  // The accent: frappe-ui resolves a CSS variable against the chart element and
  // again on a theme change, so an accent change in Settings recolours it.
  accent: 'var(--cs-accent)',
};
