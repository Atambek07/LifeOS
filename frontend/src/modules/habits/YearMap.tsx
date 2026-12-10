import { useQueries, useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';

import { growthKeys, habitsApi } from '@/shared/api/growth';
import { usePrefs, useToday } from '@/shared/hooks/usePrefs';
import { addDays, formatKey, isoWeekday } from '@/shared/utils/datetime';

import h from './habits.module.css';
import { aggregateYear } from './yearMap';

const WEEKS = 53;

/** All habits over the last year: one cell per day, darker = larger share of planned habits done. */
export function YearMap() {
  const { t } = useTranslation('habits');
  const prefs = usePrefs();
  const today = useToday();
  // Start on the first weekday so that each column is one week.
  const raw = addDays(today, -WEEKS * 7 + 1);
  const from = addDays(raw, -((isoWeekday(raw) - prefs.weekStart + 7) % 7));

  const habits = useQuery({
    queryKey: growthKeys.habitList(false),
    queryFn: () => habitsApi.list(false),
  });
  const histories = useQueries({
    queries: (habits.data ?? []).map((habit) => ({
      queryKey: growthKeys.habitHistory(habit.id, from, today),
      queryFn: () => habitsApi.history(habit.id, from, today),
    })),
  });
  if (!habits.data?.length || histories.some((q) => !q.data)) return null;

  const cells = aggregateYear(histories.map((q) => q.data!.days));
  const doneDays = cells.filter((c) => c.level !== null && c.level >= 4).length;
  // Month label above the week column that holds the 1st of that month.
  const months = cells
    .map((c, i) => ({ c, col: Math.floor(i / 7) }))
    .filter(({ c }) => c.date.endsWith('-01'));

  return (
    <section className={h.year} aria-labelledby="habits-year">
      <div className={h.yearHead}>
        <h2 id="habits-year">{t('year.title')}</h2>
        <span>{t('year.perfect', { count: doneDays })}</span>
      </div>
      <div className={h.yearScroll}>
        <div className={h.yearMonths} aria-hidden="true">
          {months.map(({ c, col }) => (
            <span key={c.date} style={{ gridColumn: col + 1 }}>
              {formatKey(c.date, prefs.language, { month: 'short' })}
            </span>
          ))}
        </div>
        <div className={h.yearGrid} role="img" aria-label={t('year.title')}>
          {cells.map((c) => (
            <i
              key={c.date}
              data-l={c.level ?? 'off'}
              data-today={c.date === today || undefined}
              title={`${formatKey(c.date, prefs.language, { day: 'numeric', month: 'short' })}: ${
                c.planned ? `${c.done}/${c.planned}` : '—'
              }`}
            />
          ))}
        </div>
      </div>
      <div className={h.yearLegend} aria-hidden="true">
        <span>{t('year.less')}</span>
        {[0, 1, 2, 3, 4].map((l) => (
          <i key={l} data-l={l} />
        ))}
        <span>{t('year.more')}</span>
      </div>
    </section>
  );
}
