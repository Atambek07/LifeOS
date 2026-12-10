/** Upcoming all-day dates (module week, exams, holidays) for the dashboard countdown. */
import type { CalendarEvent } from '@/shared/api/types';
import { dateKey, daysBetween } from '@/shared/utils/datetime';

export interface KeyDate {
  event: CalendarEvent;
  start: string;
  /** Last local day the event covers (inclusive). */
  end: string;
  /** Days from today to the start; 0 or less means it is under way. */
  inDays: number;
}

export function upcomingKeyDates(
  events: CalendarEvent[],
  today: string,
  timezone: string,
  limit = 4,
): KeyDate[] {
  const seen = new Set<string>();
  return events
    .filter((e) => e.all_day && e.status !== 'CANCELLED')
    .map((event) => {
      const start = dateKey(new Date(event.start_at), timezone);
      // end_at is the next local midnight, so step back 1 ms to get the last covered day.
      const end = dateKey(new Date(Date.parse(event.end_at) - 1), timezone);
      return { event, start, end, inDays: daysBetween(today, start) };
    })
    .filter((d) => d.end >= today)
    .filter((d) => {
      const key = `${d.event.title}|${d.start}`;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    })
    .sort((a, b) => a.start.localeCompare(b.start))
    .slice(0, limit);
}
