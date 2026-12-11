import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowUpRight,
  BookOpen,
  Brain,
  CalendarDays,
  CalendarRange,
  CircleCheck,
  Moon,
  Hourglass,
  Inbox,
  ListTodo,
  Target,
  Users,
  Wallet,
  type LucideIcon,
} from 'lucide-react';
import { motion } from 'motion/react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import { TIME_TYPE_META } from '@/modules/planning/meta';
import { TaskRow } from '@/modules/tasks/TaskRow';
import { lifeApi, lifeKey, type LifeData } from '@/shared/api/life';
import { dashboardApi, keys, scheduleApi } from '@/shared/api/planning';
import type { CalendarEvent, DashboardData } from '@/shared/api/types';
import { CountUp } from '@/shared/components/motion';
import { riseChild, staggerParent } from '@/shared/components/motion-utils';
import { Badge, IconTile } from '@/shared/components/ui';
import { useNow, usePrefs, useToday } from '@/shared/hooks/usePrefs';
import { addDays, daysBetween, formatKey, formatTime } from '@/shared/utils/datetime';

import { DayTimeline } from './DayTimeline';
import { upcomingKeyDates } from './keyDates';
import styles from './dashboard.module.css';

const TASK_LIMIT = 5;

function Widget({
  icon: Icon,
  title,
  to,
  action,
  wide,
  children,
  badge,
}: {
  icon: LucideIcon;
  title: string;
  to: string;
  action: string;
  wide?: boolean;
  badge?: ReactNode;
  children: ReactNode;
}) {
  return (
    <motion.div variants={riseChild} className={wide ? styles.wide : undefined}>
      <section className={styles.widget}>
        <div className={styles.widgetHead}>
          <span className={styles.widgetTitle}>
            <IconTile size={36}>
              <Icon size={17} />
            </IconTile>
            <h3>{title}</h3>
          </span>
          {badge}
        </div>
        <div className={styles.widgetBody}>{children}</div>
        <Link to={to} viewTransition className={styles.widgetLink}>
          {action}
          <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
      </section>
    </motion.div>
  );
}

export function DayWidgets() {
  const { t } = useTranslation('dashboard');
  const data = useQuery({ queryKey: keys.dashboardDay(), queryFn: () => dashboardApi.get() });
  const life = useQuery({ queryKey: lifeKey, queryFn: lifeApi.get });
  const d = data.data;
  const l = life.data;

  return (
    <section aria-labelledby="today-title" className={styles.section}>
      <div className={styles.sectionHead}>
        <h2 id="today-title">{t('todayTitle')}</h2>
        <p>{t('dayHint')}</p>
      </div>
      {!d ? (
        <div className={styles.grid} aria-busy="true">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className={[styles.skeleton, i === 0 ? styles.wide : ''].join(' ')} />
          ))}
        </div>
      ) : (
        <motion.div
          className={styles.grid}
          variants={staggerParent}
          initial="hidden"
          animate="show"
        >
          <Widget
            icon={CalendarDays}
            title={t('widgets.schedule.title')}
            to="/schedule/day"
            action={t('openSchedule')}
            wide
          >
            <ScheduleList data={d} />
          </Widget>
          <Widget
            icon={ListTodo}
            title={t('widgets.tasks.title')}
            to="/tasks?view=today"
            action={t('openTasks')}
            badge={
              d.stats.tasks_total ? (
                <Badge tone="accent">
                  {d.stats.tasks_completed}/{d.stats.tasks_total}
                </Badge>
              ) : null
            }
          >
            <DayTasks data={d} />
          </Widget>
          <Widget
            icon={Hourglass}
            title={t('widgets.free.title')}
            to="/schedule/day"
            action={t('openSchedule')}
          >
            <FreeTime data={d} />
          </Widget>
          <Widget
            icon={CalendarRange}
            title={t('widgets.keyDates.title')}
            to="/schedule/month"
            action={t('openSchedule')}
          >
            <KeyDates />
          </Widget>
          <Widget
            icon={Brain}
            title={t('widgets.focus.title')}
            to="/schedule/week"
            action={t('openSchedule')}
          >
            <Stats data={d} />
          </Widget>
          <Widget
            icon={Moon}
            title={t('widgets.prayers.title')}
            to="/schedule/day"
            action={t('openSchedule')}
            badge={<PrayerBadge data={d} />}
          >
            <Prayers data={d} />
          </Widget>
          {l ? (
            <>
              <Widget
                icon={Wallet}
                title={t('widgets.money.title')}
                to="/life?tab=money"
                action={t('openLife')}
              >
                <MoneyToday life={l} />
              </Widget>
              <Widget
                icon={BookOpen}
                title={t('widgets.study.title')}
                to="/life?tab=study"
                action={t('openLife')}
              >
                <NextExams life={l} />
              </Widget>
              {l.contacts.some((c) => c.due) ? (
                <Widget
                  icon={Users}
                  title={t('widgets.people.title')}
                  to="/life?tab=people"
                  action={t('openLife')}
                >
                  <PeopleDue life={l} />
                </Widget>
              ) : null}
            </>
          ) : null}
          <Widget
            icon={Target}
            title={t('widgets.goals.title')}
            to="/goals"
            action={t('openGoals')}
          >
            {d.goals.length ? (
              <ul className={styles.goalList}>
                {d.goals.map((goal) => (
                  <li key={goal.id}>
                    <Link to={`/goals/${goal.id}`}>{goal.title}</Link>
                    <div className={styles.split} aria-hidden="true">
                      <i style={{ width: `${Number(goal.progress_pct)}%` }} />
                    </div>
                    <small>{Math.round(Number(goal.progress_pct))}%</small>
                  </li>
                ))}
              </ul>
            ) : (
              <div className={styles.emptyBlock}>
                <p>{t('widgets.goals.none')}</p>
                <Link to="/goals" className={styles.inlineCta}>
                  {t('widgets.goals.add')}
                </Link>
              </div>
            )}
          </Widget>
        </motion.div>
      )}
    </section>
  );
}

function ScheduleList({ data }: { data: DashboardData }) {
  const { t } = useTranslation('dashboard');
  const prefs = usePrefs();
  const now = useNow(60_000).getTime();
  const items = data.schedule.filter((e) => e.status !== 'CANCELLED');
  if (!items.length) {
    return (
      <div className={styles.emptyBlock}>
        <p>{t('widgets.schedule.none')}</p>
        <Link to="/schedule/day" className={styles.inlineCta}>
          {t('widgets.schedule.add')}
        </Link>
      </div>
    );
  }
  return (
    <>
      <DayTimeline events={items} />
      <ol className={styles.agenda}>
        {items.map((e) => {
          const start = Date.parse(e.start_at);
          const end = Date.parse(e.end_at);
          const state = end <= now ? 'past' : start <= now ? 'now' : 'next';
          const meta = TIME_TYPE_META[e.time_type];
          return (
            <li
              key={e.id ?? e.occurrence_key}
              data-state={state}
              style={{ ['--c' as string]: e.color ?? meta.color }}
            >
              <time>
                {e.all_day ? t('schedule:allDay') : formatTime(new Date(e.start_at), prefs)}
              </time>
              <i aria-hidden="true" />
              <span>
                <strong>{e.title}</strong>
                <small>
                  {e.all_day
                    ? t(`schedule:timeType.${e.time_type}`)
                    : `${formatTime(new Date(e.start_at), prefs)} – ${formatTime(new Date(e.end_at), prefs)} · ${t(`schedule:timeType.${e.time_type}`)}`}
                  {e.location ? ` · ${e.location}` : ''}
                </small>
              </span>
              {state === 'now' ? <em>{t('widgets.schedule.now')}</em> : null}
            </li>
          );
        })}
      </ol>
    </>
  );
}

// shortcut: prayers are found by title, as the schedule seeding names them; a real
// "prayer" event kind is the upgrade if other people start using this.
const isPrayer = (e: CalendarEvent) => Boolean(e.id) && /^(Намаз|Жума)/.test(e.title);

function PrayerBadge({ data }: { data: DashboardData }) {
  const prayers = data.schedule.filter(isPrayer);
  if (!prayers.length) return null;
  return (
    <Badge tone="accent">
      {prayers.filter((e) => e.status === 'DONE').length}/{prayers.length}
    </Badge>
  );
}

function Prayers({ data }: { data: DashboardData }) {
  const { t } = useTranslation('dashboard');
  const prefs = usePrefs();
  const client = useQueryClient();
  const key = keys.dashboardDay();
  const flip = (status: string) => (status === 'DONE' ? 'PLANNED' : 'DONE');
  const toggle = useMutation({
    mutationFn: (e: CalendarEvent) => scheduleApi.setStatus(e.id!, flip(e.status)),
    // The tick shows at once; the server answer only confirms it (or rolls it back).
    onMutate: async (e: CalendarEvent) => {
      await client.cancelQueries({ queryKey: key });
      const before = client.getQueryData<DashboardData>(key);
      client.setQueryData<DashboardData>(
        key,
        (d) =>
          d && {
            ...d,
            schedule: d.schedule.map((x) => (x.id === e.id ? { ...x, status: flip(x.status) } : x)),
          },
      );
      return { before };
    },
    onError: (_err, _e, ctx) => client.setQueryData(key, ctx?.before),
    onSettled: () => client.invalidateQueries({ queryKey: key }),
  });
  const prayers = data.schedule.filter(isPrayer);
  if (!prayers.length) return <p className={styles.emptyBlock}>{t('widgets.prayers.none')}</p>;
  return (
    <ul className={styles.prayerList}>
      {prayers.map((e) => {
        const done = e.status === 'DONE';
        return (
          <li key={e.id}>
            <button
              type="button"
              className={styles.prayer}
              data-done={done || undefined}
              aria-pressed={done}
              onClick={() => toggle.mutate(e)}
            >
              <CircleCheck size={18} aria-hidden="true" />
              <span>{e.title.split('·').pop()?.trim()}</span>
              <time>{formatTime(new Date(e.start_at), prefs)}</time>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function DayTasks({ data }: { data: DashboardData }) {
  const { t } = useTranslation('dashboard');
  const navigate = useNavigate();
  const tasks = [...data.tasks.overdue, ...data.tasks.today];
  const unique = tasks.filter((task, i) => tasks.findIndex((x) => x.id === task.id) === i);
  return (
    <>
      {unique.length ? (
        <ul className={styles.taskList}>
          {unique.slice(0, TASK_LIMIT).map((task) => (
            <TaskRow
              key={task.id}
              task={task}
              onOpen={(x) => navigate(`/tasks/${x.id}`, { state: { from: '/' } })}
            />
          ))}
        </ul>
      ) : (
        <div className={styles.emptyBlock}>
          <CircleCheck size={22} aria-hidden="true" />
          <p>{data.tasks.completed_count ? t('widgets.tasks.allDone') : t('widgets.tasks.none')}</p>
        </div>
      )}
      {data.inbox_count ? (
        <Link to="/tasks/inbox" className={styles.inboxLink}>
          <Inbox size={15} />
          {t('widgets.tasks.inbox', { count: data.inbox_count })}
        </Link>
      ) : null}
    </>
  );
}

function FreeTime({ data }: { data: DashboardData }) {
  const { t } = useTranslation('dashboard');
  const prefs = usePrefs();
  const f = data.free_time;
  const total = f.busy_minutes + f.free_minutes || 1;
  return (
    <>
      <p className={styles.bigNumber}>
        <CountUp
          value={f.free_minutes / 60}
          format={(n) => t('units.hours', { value: n.toFixed(1) })}
        />
      </p>
      <div className={styles.split} aria-hidden="true">
        <i style={{ width: `${(f.busy_minutes / total) * 100}%` }} />
      </div>
      <p className={styles.muted}>
        {t('widgets.free.busy', { busy: Math.round(f.busy_minutes / 6) / 10 })}
      </p>
      <ul className={styles.slots}>
        {f.slots.slice(0, 3).map((s) => (
          <li key={s.start_at}>
            {formatTime(new Date(s.start_at), prefs)} – {formatTime(new Date(s.end_at), prefs)}
          </li>
        ))}
      </ul>
    </>
  );
}

function Stats({ data }: { data: DashboardData }) {
  const { t } = useTranslation('dashboard');
  const s = data.stats;
  return (
    <dl className={styles.stats}>
      <div>
        <dt>{t('stats.focus')}</dt>
        <dd>
          <CountUp
            value={s.focus_minutes / 60}
            format={(n) => t('units.hours', { value: n.toFixed(1) })}
          />
        </dd>
      </div>
      <div>
        <dt>{t('stats.planned')}</dt>
        <dd>
          <CountUp
            value={s.planned_minutes / 60}
            format={(n) => t('units.hours', { value: n.toFixed(1) })}
          />
        </dd>
      </div>
      <div>
        <dt>{t('stats.done')}</dt>
        <dd>
          {s.tasks_completed}
          <small>/{s.tasks_total}</small>
        </dd>
      </div>
    </dl>
  );
}

const KEY_DATES_AHEAD = 60;

/** Countdown to the next all-day dates: module week, exams, holidays. */
function KeyDates() {
  const { t } = useTranslation('dashboard');
  const prefs = usePrefs();
  const today = useToday();
  const until = addDays(today, KEY_DATES_AHEAD);
  const range = useQuery({
    queryKey: keys.eventRange(today, until),
    queryFn: () => scheduleApi.range(today, until),
  });
  const list = upcomingKeyDates(range.data ?? [], today, prefs.timezone);
  if (!list.length) {
    return (
      <div className={styles.emptyBlock}>
        <p>{t('widgets.keyDates.none')}</p>
      </div>
    );
  }
  const short = (key: string) => formatKey(key, prefs.language, { day: 'numeric', month: 'short' });
  return (
    <ul className={styles.keyDates}>
      {list.map((d) => (
        <li
          key={`${d.event.title}-${d.start}`}
          style={{ ['--c' as string]: d.event.color ?? TIME_TYPE_META[d.event.time_type].color }}
        >
          <span className={styles.keyCount}>
            {d.inDays > 0 ? (
              <>
                <b>{d.inDays}</b>
                <small>{t('widgets.keyDates.days')}</small>
              </>
            ) : (
              <small>
                {d.inDays === 0 ? t('widgets.keyDates.today') : t('widgets.keyDates.ongoing')}
              </small>
            )}
          </span>
          <span className={styles.keyText}>
            <strong>{d.event.title}</strong>
            <small>
              {short(d.start)}
              {d.end !== d.start ? ` – ${short(d.end)}` : ''}
            </small>
          </span>
        </li>
      ))}
    </ul>
  );
}

const money = (v: string | number, currency: string) =>
  `${Math.round(Number(v)).toLocaleString('ru-RU')} ${currency}`;

function MoneyToday({ life }: { life: LifeData }) {
  const { t } = useTranslation('dashboard');
  const m = life.money;
  const limit = Number(m.monthly_limit);
  const total = Number(m.month_total);
  return (
    <>
      <p className={styles.bigNumber}>{money(m.today_total, m.currency)}</p>
      {limit ? (
        <>
          <div className={styles.split} aria-hidden="true">
            <i
              style={{
                width: `${Math.min(100, (100 * total) / limit)}%`,
                background: total > limit ? 'var(--color-danger)' : undefined,
              }}
            />
          </div>
          <p className={styles.muted}>
            {total > limit
              ? t('widgets.money.over', { value: money(total - limit, m.currency) })
              : t('widgets.money.left', { value: money(limit - total, m.currency) })}
          </p>
        </>
      ) : (
        <p className={styles.muted}>
          {t('widgets.money.month', { value: money(total, m.currency) })}
        </p>
      )}
    </>
  );
}

function NextExams({ life }: { life: LifeData }) {
  const { t } = useTranslation('dashboard');
  const prefs = usePrefs();
  if (!life.exams.length) {
    return (
      <div className={styles.emptyBlock}>
        <p>{t('widgets.study.none')}</p>
        <Link to="/life?tab=study" className={styles.inlineCta}>
          {t('widgets.study.add')}
        </Link>
      </div>
    );
  }
  return (
    <ul className={styles.keyDates}>
      {life.exams.slice(0, 3).map((x) => {
        const left = daysBetween(life.today, x.date);
        return (
          <li
            key={x.id}
            style={{
              ['--c' as string]: left <= 3 ? 'var(--color-danger)' : 'var(--color-primary)',
            }}
          >
            <span className={styles.keyCount}>
              {left > 0 ? (
                <>
                  <b>{left}</b>
                  <small>{t('widgets.keyDates.days')}</small>
                </>
              ) : (
                <small>{t('widgets.keyDates.today')}</small>
              )}
            </span>
            <span className={styles.keyText}>
              <strong>{x.subject}</strong>
              <small>
                {formatKey(x.date, prefs.language, { day: 'numeric', month: 'short' })}
                {x.tickets_total
                  ? ` · ${t('widgets.study.tickets', { done: x.tickets_done, total: x.tickets_total })}`
                  : ''}
              </small>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

function PeopleDue({ life }: { life: LifeData }) {
  const { t } = useTranslation(['dashboard', 'life']);
  return (
    <ul className={styles.keyDates}>
      {life.contacts
        .filter((c) => c.due)
        .slice(0, 3)
        .map((c) => (
          <li key={c.id} style={{ ['--c' as string]: 'var(--color-warning)' }}>
            <span className={styles.keyCount}>
              {c.due?.kind === 'birthday' ? <b aria-hidden="true">🎂</b> : <b>{c.due?.days}</b>}
              {c.due?.kind === 'silent' ? <small>{t('widgets.keyDates.days')}</small> : null}
            </span>
            <span className={styles.keyText}>
              <strong>{c.name}</strong>
              <small>
                {c.due?.kind === 'birthday'
                  ? t(c.due.days ? 'life:people.birthdayTomorrow' : 'life:people.birthdayToday')
                  : t('life:people.silent', { count: c.due?.days })}
              </small>
            </span>
          </li>
        ))}
    </ul>
  );
}
