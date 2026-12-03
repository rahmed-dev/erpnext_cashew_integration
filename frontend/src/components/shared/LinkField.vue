<script setup>
/*
 * LinkField — canonical link/reference picker for the cashew SPA.
 *
 * frappe-ui <Combobox> does not self-fetch: it only shows the :options array
 * you pass it (client filtering is off here, `:filterable="false"`).
 * This wrapper feeds it server results: every keystroke (debounced) hits
 * `frappe.desk.search.search_link`, which honors any get_query / standard_queries
 * registered for that doctype — the same code path the Desk Link field uses.
 * See CLAUDE.md "SPA API discipline" rule 2.
 */
import { computed, ref, watch } from 'vue';
import { Button, Combobox, frappeRequest } from 'frappe-ui';

const props = defineProps({
  modelValue: { type: [String, null], default: '' },
  doctype: { type: String, required: true },
  placeholder: { type: String, default: '' },
  // Optional Frappe filters dict forwarded to search_link, e.g. { is_group: 0 }.
  filters: { type: Object, default: null },
  pageLength: { type: Number, default: 20 },
  disabled: { type: Boolean, default: false },
});
const emit = defineEmits(['update:modelValue']);

const options = ref([]);
// idle: no search yet · loading · ok: last search answered · error: last search failed
const status = ref('idle');
const lastQuery = ref('');
let seq = 0;
let timer = null;

function toOption(v, description) {
  return { label: v, value: v, description: description || '' };
}

function selectedOnly() {
  return props.modelValue ? [toOption(props.modelValue)] : [];
}

async function fetchOptions(txt) {
  const mine = ++seq;
  status.value = 'loading';
  lastQuery.value = txt || '';
  try {
    const rows = await frappeRequest({
      url: 'frappe.desk.search.search_link',
      params: {
        doctype: props.doctype,
        txt: txt || '',
        page_length: props.pageLength,
        ...(props.filters ? { filters: JSON.stringify(props.filters) } : {}),
      },
    });
    if (mine !== seq) return; // a newer keystroke already won
    const list = Array.isArray(rows) ? rows : [];
    options.value = list.map((r) => toOption(r.value, r.description));
    status.value = 'ok';
  } catch (_e) {
    // The c002 interceptor already toasted the reason. Keep the selected value
    // so its label still shows while the search is down.
    if (mine !== seq) return;
    options.value = selectedOnly();
    status.value = 'error';
  }
}

function retry() {
  fetchOptions(lastQuery.value);
}

// On a failed search the empty line carries the error, so the list never says
// "No match" for a search that did not run. The footer adds the Retry.
const emptyText = computed(() => {
  if (status.value === 'error') return `Could not load ${props.doctype}.`;
  return lastQuery.value ? `No match for "${lastQuery.value}"` : `No ${props.doctype} found`;
});

function onQuery(txt) {
  if (timer) clearTimeout(timer);
  timer = setTimeout(() => fetchOptions(txt), 250);
}

function onSelect(opt) {
  // Combobox commits the plain option value (null when cleared).
  const v = opt == null ? '' : (typeof opt === 'object' ? (opt.value ?? '') : String(opt));
  // Keep the chosen row available so its label renders even before next search.
  if (v && !options.value.some((o) => o.value === v)) {
    options.value = [toOption(v), ...options.value];
  }
  emit('update:modelValue', v);
}

// Seed the list with the current value so the selected label shows on open.
watch(
  () => [props.modelValue, props.doctype],
  () => {
    if (props.modelValue && !options.value.some((o) => o.value === props.modelValue)) {
      options.value = [toOption(props.modelValue), ...options.value];
    }
  },
  { immediate: true },
);

// Fetch-on-focus: every time the field gains focus, prime a top-N list so the
// dropdown is never blank before the user types (Desk Link fields behave the same).
// <Combobox> does not self-fetch, so without this the list stays empty until the
// first keystroke.
function onFocus() {
  fetchOptions('');
}

// When the doctype changes (e.g. party_type Customer→Supplier) the old options are
// stale — drop them so the next focus re-primes for the new doctype.
watch(
  () => props.doctype,
  (dt, prev) => {
    if (dt === prev) return;
    options.value = selectedOnly();
    status.value = 'idle';
  },
);
</script>

<template>
  <!-- f017: full width, so the picker fills its dialog or cell. -->
  <Combobox
    class="w-full"
    :modelValue="modelValue || null"
    :options="options"
    :placeholder="placeholder"
    :loading="status === 'loading'"
    :empty-text="emptyText"
    :disabled="disabled"
    :filterable="false"
    @focus="onFocus"
    @update:query="onQuery"
    @update:modelValue="onSelect"
  >
    <template v-if="status === 'error'" #footer>
      <div class="flex items-center justify-between gap-2 px-2 py-1.5 text-base text-ink-gray-5">
        <!-- With options left (the kept selection) the empty line is hidden, so
             the footer says it; with none, the empty line already says it. -->
        <span>{{ options.length ? `Could not load ${doctype}.` : '' }}</span>
        <Button variant="subtle" size="sm" label="Retry" @click.stop="retry" />
      </div>
    </template>
  </Combobox>
</template>
