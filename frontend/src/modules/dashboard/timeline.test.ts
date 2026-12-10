import { describe, expect, it } from 'vitest';

import { daysUntil, placeOnWindow, toMinutes } from './timeline';

describe('placeOnWindow', () => {
  const from = toMinutes('07:00');
  const to = toMinutes('23:00'); // 960 minutes

  it('places a span inside the window', () => {
    expect(placeOnWindow(toMinutes('15:00'), toMinutes('16:20'), from, to)).toEqual({
      left: 50,
      width: (80 / 960) * 100,
    });
  });

  it('clips spans at the edges and drops spans outside', () => {
    expect(placeOnWindow(toMinutes('06:00'), toMinutes('08:00'), from, to)).toEqual({
      left: 0,
      width: (60 / 960) * 100,
    });
    expect(placeOnWindow(toMinutes('23:30'), toMinutes('23:50'), from, to)).toBeNull();
  });
});

describe('daysUntil', () => {
  it('counts calendar days', () => {
    expect(daysUntil('2026-12-10', '2027-01-11')).toBe(32);
    expect(daysUntil('2026-12-10', '2026-12-10')).toBe(0);
  });
});
