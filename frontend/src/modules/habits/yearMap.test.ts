import { describe, expect, it } from 'vitest';

import type { HabitDay } from '@/shared/api/types';

import { aggregateYear } from './yearMap';

const day = (date: string, extra: Partial<HabitDay> = {}): HabitDay => ({
  date,
  planned: true,
  paused: false,
  status: null,
  value: null,
  ...extra,
});

describe('aggregateYear', () => {
  it('sums planned and done across habits and grades the share in four levels', () => {
    const a = [
      day('2026-12-01', { status: 'DONE' }),
      day('2026-12-02'),
      day('2026-12-03', { planned: false }),
    ];
    const b = [
      day('2026-12-01', { status: 'DONE' }),
      day('2026-12-02', { status: 'PARTIAL' }),
      day('2026-12-03', { paused: true }),
    ];
    expect(aggregateYear([b, a])).toEqual([
      { date: '2026-12-01', planned: 2, done: 2, level: 4 },
      { date: '2026-12-02', planned: 2, done: 0.5, level: 1 },
      { date: '2026-12-03', planned: 0, done: 0, level: null },
    ]);
  });

  it('marks a planned day with nothing done as level 0', () => {
    expect(aggregateYear([[day('2026-12-05', { status: 'MISSED' })]])[0]!.level).toBe(0);
  });
});
