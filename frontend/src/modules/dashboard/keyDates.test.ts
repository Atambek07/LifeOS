import { describe, expect, it } from 'vitest';

import type { CalendarEvent } from '@/shared/api/types';

import { upcomingKeyDates } from './keyDates';

const TZ = 'Asia/Bishkek'; // UTC+6

function allDay(title: string, start: string, end: string): CalendarEvent {
  return {
    id: title,
    series_id: null,
    original_start_at: null,
    occurrence_key: null,
    title,
    description: '',
    location: '',
    start_at: start,
    end_at: end,
    all_day: true,
    timezone: TZ,
    time_type: 'FIXED',
    status: 'PLANNED',
    category_id: null,
    color: null,
    task: null,
    reminder_minutes: null,
    recurrence: null,
  };
}

describe('upcomingKeyDates', () => {
  // 28–31 Dec and 11–24 Jan local; local midnight is 18:00Z the day before.
  const week = allDay('Модульная неделя', '2026-12-27T18:00:00Z', '2026-12-31T18:00:00Z');
  const exams = allDay('Сессия', '2027-01-10T18:00:00Z', '2027-01-24T18:00:00Z');
  const past = allDay('Прошло', '2026-12-01T18:00:00Z', '2026-12-02T18:00:00Z');
  const pair = {
    ...allDay('Пара', '2026-12-29T02:30:00Z', '2026-12-29T03:50:00Z'),
    all_day: false,
  };

  it('lists all-day dates in order with local start, end and days left', () => {
    const list = upcomingKeyDates([exams, past, pair, week], '2026-12-10', TZ);
    expect(list.map((d) => [d.event.title, d.start, d.end, d.inDays])).toEqual([
      ['Модульная неделя', '2026-12-28', '2026-12-31', 18],
      ['Сессия', '2027-01-11', '2027-01-24', 32],
    ]);
  });

  it('keeps an event that is under way and drops duplicates of one occurrence', () => {
    const list = upcomingKeyDates([week, { ...week, id: 'copy' }], '2026-12-30', TZ);
    expect(list).toHaveLength(1);
    expect(list[0]!.inDays).toBe(-2);
  });

  it('hides a date that falls inside a longer one', () => {
    const breakDays = allDay('Каникулы', '2027-01-03T18:00:00Z', '2027-01-10T18:00:00Z');
    const xmas = allDay('Рождество', '2027-01-06T18:00:00Z', '2027-01-07T18:00:00Z');
    const list = upcomingKeyDates([xmas, breakDays, exams], '2026-12-10', TZ);
    expect(list.map((d) => d.event.title)).toEqual(['Каникулы', 'Сессия']);
  });
});
