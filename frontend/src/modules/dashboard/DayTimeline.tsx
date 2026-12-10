import { TIME_TYPE_META } from '@/modules/planning/meta';
import type { CalendarEvent } from '@/shared/api/types';
import { useNow, usePrefs } from '@/shared/hooks/usePrefs';
import { formatClock, formatTime, minutesOfDay } from '@/shared/utils/datetime';

import { placeOnWindow, toMinutes } from './timeline';
import styles from './dashboard.module.css';

const hhmm = (m: number) =>
  `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;

/** Today's events as blocks on one line across the working window, with a "now" marker. */
export function DayTimeline({ events }: { events: CalendarEvent[] }) {
  const prefs = usePrefs();
  const now = useNow(60_000);
  const from = toMinutes(prefs.dayStart);
  const to = toMinutes(prefs.dayEnd);
  const nowMin = minutesOfDay(now, prefs.timezone);
  const nowAt = placeOnWindow(nowMin, nowMin + 1, from, to);

  // Labels on every third whole hour strictly inside the window, plus its two edges.
  const ticks: number[] = [];
  for (let m = Math.ceil((from + 1) / 180) * 180; m < to; m += 180) ticks.push(m);

  return (
    <div className={styles.timeline}>
      <div className={styles.track}>
        {events
          .filter((e) => !e.all_day && e.status !== 'CANCELLED')
          .map((e) => {
            const start = minutesOfDay(new Date(e.start_at), prefs.timezone);
            const end = start + (Date.parse(e.end_at) - Date.parse(e.start_at)) / 60_000;
            const at = placeOnWindow(start, end, from, to);
            if (!at) return null;
            const label = `${formatTime(new Date(e.start_at), prefs)}–${formatTime(new Date(e.end_at), prefs)} ${e.title}`;
            return (
              <span
                key={e.id ?? e.occurrence_key}
                className={styles.tlBlock}
                data-past={end <= nowMin || undefined}
                style={{
                  left: `${at.left}%`,
                  width: `${at.width}%`,
                  ['--c' as string]: e.color ?? TIME_TYPE_META[e.time_type].color,
                }}
                title={label}
              />
            );
          })}
        {nowAt ? <span className={styles.tlNow} style={{ left: `${nowAt.left}%` }} /> : null}
      </div>
      <div className={styles.tlTicks} aria-hidden="true">
        <span style={{ left: 0 }} data-edge="start">
          {formatClock(prefs.dayStart, prefs.timeFormat)}
        </span>
        {ticks.map((m) => (
          <span key={m} style={{ left: `${((m - from) / (to - from)) * 100}%` }}>
            {formatClock(hhmm(m), prefs.timeFormat)}
          </span>
        ))}
        <span style={{ left: '100%' }} data-edge="end">
          {formatClock(prefs.dayEnd, prefs.timeFormat)}
        </span>
      </div>
    </div>
  );
}
