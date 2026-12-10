/** Aggregate of all habits per day for the year map (tested in yearMap.test.ts). */
import type { HabitDay } from '@/shared/api/types';

export interface YearCell {
  date: string;
  planned: number;
  /** DONE counts as 1, PARTIAL as 0.5. */
  done: number;
  /** 0 = nothing done, 1..4 = share of planned habits done; null = nothing was planned. */
  level: number | null;
}

export function aggregateYear(histories: HabitDay[][]): YearCell[] {
  const byDate = new Map<string, YearCell>();
  for (const days of histories) {
    for (const d of days) {
      const cell = byDate.get(d.date) ?? { date: d.date, planned: 0, done: 0, level: null };
      if (d.planned && !d.paused) {
        cell.planned += 1;
        if (d.status === 'DONE') cell.done += 1;
        else if (d.status === 'PARTIAL') cell.done += 0.5;
      }
      byDate.set(d.date, cell);
    }
  }
  return [...byDate.values()]
    .sort((a, b) => a.date.localeCompare(b.date))
    .map((c) => ({
      ...c,
      level: c.planned ? (c.done ? Math.max(1, Math.ceil((c.done / c.planned) * 4)) : 0) : null,
    }));
}
