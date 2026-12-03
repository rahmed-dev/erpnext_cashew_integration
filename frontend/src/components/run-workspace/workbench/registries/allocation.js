// f008 c003 — the allocation chip of a row, from the server summary in
// `row._allocation` (useRun). No chip when the row cannot allocate.
export function allocationChip(row) {
  const a = row?._allocation;
  if (!a?.eligible) return null;
  if (!a.count) return { label: 'None', theme: 'gray' };
  const docs = `${a.count} doc${a.count === 1 ? '' : 's'}`;
  const advance = a.advance == null ? '' : ` · advance ${Number(a.advance).toFixed(2)}`;
  return { label: `${docs}${advance}`, theme: 'blue' };
}
