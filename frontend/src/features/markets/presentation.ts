import type { Bar, Coverage } from '../../api/client';

export const coverageName: Record<Coverage, string> = {
  complete: 'перевірено', recovered: 'відновлено, звірено', unknown: 'невідоме покриття', excluded: 'виключено',
};

// Count the union once; reasons may overlap (excluded has display priority).
export function rangeCoverage(rows: Bar[]) {
  let verified = 0, unknown = 0, excluded = 0, unavailable = 0;
  for (const row of rows) {
    const missing = row.quality.coverage === 'unknown' || row.quality.coverage === 'excluded';
    if (missing) unavailable++; else verified++;
    if (row.quality.coverage === 'excluded') excluded++;
    if (row.quality.coverage === 'unknown' || row.quality_reasons.includes('unknown')) unknown++;
  }
  return { total: rows.length, verified, unavailable, unknown, excluded };
}

// Arrow keys belong to native editors, toggles and disclosure controls.
export function cursorKeyTarget(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && !!target.closest('input, select, textarea, button, summary, a, [contenteditable="true"], [role="textbox"]');
}
