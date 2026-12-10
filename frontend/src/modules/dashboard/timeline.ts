/** Pure geometry for the dashboard day timeline (tested in timeline.test.ts). */

export const toMinutes = (hhmm: string) => {
  const [h = 0, m = 0] = hhmm.split(':').map(Number);
  return h * 60 + m;
};

/** Left offset and width, in % of the working window, of a span clipped to it; null if outside. */
export function placeOnWindow(
  start: number,
  end: number,
  from: number,
  to: number,
): { left: number; width: number } | null {
  const a = Math.max(start, from);
  const b = Math.min(end, to);
  if (b <= a || to <= from) return null;
  const span = to - from;
  return { left: ((a - from) / span) * 100, width: ((b - a) / span) * 100 };
}

/** Whole days from `today` to `day` (both YYYY-MM-DD, local calendar dates). */
export function daysUntil(today: string, day: string): number {
  return Math.round(
    (Date.parse(`${day}T00:00:00Z`) - Date.parse(`${today}T00:00:00Z`)) / 86_400_000,
  );
}
