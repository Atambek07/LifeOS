import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BookOpen, Check, Moon, Plus, Sparkles, Trash2, Users, Wallet } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';

import styles from '@/modules/growth.module.css';
import {
  EXPENSE_CATEGORIES,
  lifeApi,
  lifeKey,
  PRAYER_TIMES,
  spiritApi,
  spiritKey,
  type PrayerSettings,
  type ExpenseCategory,
  type LifeData,
} from '@/shared/api/life';
import {
  Alert,
  Button,
  FullPageSpinner,
  PageHeader,
  SelectField,
  TextField,
} from '@/shared/components/ui';
import { ColumnChart } from '@/shared/components/charts';
import { useErrorMessage } from '@/shared/hooks/useErrorMessage';
import { usePrefs } from '@/shared/hooks/usePrefs';
import { addDays, daysBetween, formatKey, formatTime, startOfMonth } from '@/shared/utils/datetime';

import s from './life.module.css';

const TABS = ['study', 'money', 'sleep', 'people', 'spirit'] as const;
type Tab = (typeof TABS)[number];
const ICONS = { study: BookOpen, money: Wallet, sleep: Moon, people: Users, spirit: Sparkles };
const SLEEP = { 1: '😣', 2: '🙂', 3: '😊' } as const;

/**
 * Every write refreshes the whole life snapshot: it is one small request. With `optimistic`
 * the change shows at once and rolls back if the server refuses it.
 */
function useLifeMutation<A>(
  fn: (arg: A) => Promise<unknown>,
  onDone?: () => void,
  optimistic?: (data: LifeData, arg: A) => LifeData,
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onMutate: async (arg: A) => {
      if (!optimistic) return undefined;
      await qc.cancelQueries({ queryKey: lifeKey, exact: true });
      const before = qc.getQueryData<LifeData>(lifeKey);
      if (before) qc.setQueryData<LifeData>(lifeKey, optimistic(before, arg));
      return { before };
    },
    onError: (_e, _arg, ctx) => {
      if (ctx?.before) qc.setQueryData(lifeKey, ctx.before);
    },
    onSuccess: () => onDone?.(),
    onSettled: () => qc.invalidateQueries({ queryKey: lifeKey }),
  });
}

export default function LifePage() {
  const { t } = useTranslation('life');
  const errorMessage = useErrorMessage();
  const [params, setParams] = useSearchParams();
  const raw = params.get('tab') ?? '';
  const tab: Tab = (TABS as readonly string[]).includes(raw) ? (raw as Tab) : 'study';
  const life = useQuery({ queryKey: lifeKey, queryFn: lifeApi.get });

  return (
    <div className={styles.page}>
      <PageHeader title={t('title')} description={t('subtitle')} />
      <div className={styles.pills} role="group" aria-label={t('title')}>
        {TABS.map((k) => {
          const Icon = ICONS[k];
          return (
            <button
              key={k}
              type="button"
              className={s.tab}
              aria-pressed={tab === k}
              onClick={() => setParams({ tab: k }, { replace: true })}
            >
              <Icon size={14} aria-hidden="true" /> {t(`tabs.${k}`)}
            </button>
          );
        })}
      </div>
      {life.isPending ? <FullPageSpinner /> : null}
      {life.error ? <Alert>{errorMessage(life.error)}</Alert> : null}
      {life.data ? (
        <>
          {tab === 'study' ? <Study data={life.data} /> : null}
          {tab === 'money' ? <Money data={life.data} /> : null}
          {tab === 'sleep' ? <Sleep data={life.data} /> : null}
          {tab === 'people' ? <People data={life.data} /> : null}
          {tab === 'spirit' ? <Spirit /> : null}
        </>
      ) : null}
      <p className={styles.subtle}>{t('botHint')}</p>
    </div>
  );
}

function useDay() {
  const prefs = usePrefs();
  return (d: string) => formatKey(d, prefs.language, { day: 'numeric', month: 'long' });
}

const num = (v: string | number) => Math.round(Number(v)).toLocaleString('ru-RU');

/* ---------------------------------------------------------------- study */

type ExamForm = {
  id: string | null;
  subject: string;
  date: string;
  tickets: string;
  done: string;
  minutes: string;
  days: string;
};

function Study({ data }: { data: LifeData }) {
  const { t } = useTranslation('life');
  const errorMessage = useErrorMessage();
  const prefs = usePrefs();
  const day = useDay();
  const blank: ExamForm = {
    id: null,
    subject: '',
    date: addDays(data.today, 7),
    tickets: '',
    done: '',
    minutes: '90',
    days: '7',
  };
  const [form, setForm] = useState<ExamForm>(blank);
  const [made, setMade] = useState<number | null>(null);
  const field = (k: keyof ExamForm) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));
  const save = useLifeMutation(
    () =>
      (form.id
        ? lifeApi.editExam(form.id, {
            subject: form.subject,
            date: form.date,
            tickets_total: Number(form.tickets) || 0,
            tickets_done: Number(form.done) || 0,
            prep_minutes: Number(form.minutes) || 90,
            prep_days: Number(form.days) || 7,
          })
        : lifeApi.addExam({
            subject: form.subject,
            date: form.date,
            tickets_total: Number(form.tickets) || 0,
          })
      ).then((r) => setMade(r.blocks)),
    () => setForm(blank),
  );
  const tickets = useLifeMutation(
    ({ id, n }: { id: string; n: number }) => lifeApi.editExam(id, { tickets_done: n }),
    undefined,
    (d, { id, n }) => ({
      ...d,
      exams: d.exams.map((x) => (x.id === id ? { ...x, tickets_done: n } : x)),
    }),
  );
  const prep = useLifeMutation(lifeApi.togglePrep, undefined, (d, blockId: string) => ({
    ...d,
    exams: d.exams.map((x) => ({
      ...x,
      prep: x.prep.map((b) =>
        b.id === blockId ? { ...b, status: b.status === 'DONE' ? 'PLANNED' : 'DONE' } : b,
      ),
    })),
  }));
  const remove = useLifeMutation(lifeApi.removeExam, undefined, (d, id: string) => ({
    ...d,
    exams: d.exams.filter((x) => x.id !== id),
  }));
  const when = (iso: string) =>
    `${formatKey(iso.slice(0, 10), prefs.language, { weekday: 'short', day: 'numeric' })} ${formatTime(new Date(iso), prefs)}`;

  return (
    <div className={styles.split}>
      <section className={styles.panel} aria-labelledby="exams-title">
        <h2 id="exams-title">
          <BookOpen size={16} /> {t('study.upcoming')}
        </h2>
        {data.exams.length ? (
          <ul className={styles.list}>
            {data.exams.map((x) => {
              const left = daysBetween(data.today, x.date);
              const full = !!x.tickets_total && x.tickets_done >= x.tickets_total;
              const doneBlocks = x.prep.filter((b) => b.status === 'DONE').length;
              return (
                <li key={x.id} className={`${styles.item} ${s.exam}`}>
                  <div className={s.examHead}>
                    <button
                      type="button"
                      className={styles.itemLink}
                      aria-label={t('study.edit', { subject: x.subject })}
                      onClick={() =>
                        setForm({
                          id: x.id,
                          subject: x.subject,
                          date: x.date,
                          tickets: x.tickets_total ? String(x.tickets_total) : '',
                          done: String(x.tickets_done),
                          minutes: String(x.prep_minutes),
                          days: String(x.prep_days),
                        })
                      }
                    >
                      <strong>{x.subject}</strong>
                      <small>
                        {[
                          day(x.date),
                          x.tickets_total
                            ? t('study.tickets', { done: x.tickets_done, total: x.tickets_total })
                            : x.tickets_done
                              ? t('study.ticketsDone', { done: x.tickets_done })
                              : null,
                          x.classes_left ? t('study.classes', { count: x.classes_left }) : null,
                        ]
                          .filter(Boolean)
                          .join(' · ')}
                      </small>
                    </button>
                    <span
                      className={styles.chip}
                      data-tone={left <= 3 ? 'danger' : left <= 7 ? 'warning' : 'accent'}
                    >
                      {left === 0 ? t('study.today') : t('study.daysLeft', { count: left })}
                    </span>
                    <button
                      type="button"
                      className={styles.iconBtn}
                      onClick={() => tickets.mutate({ id: x.id, n: x.tickets_done + 1 })}
                      disabled={full}
                      aria-label={t('study.plusTicket', { subject: x.subject })}
                      title={t('study.plusTicket', { subject: x.subject })}
                    >
                      <Plus size={15} />
                    </button>
                    <button
                      type="button"
                      className={styles.iconBtn}
                      onClick={() => {
                        if (window.confirm(t('study.confirmDelete', { subject: x.subject })))
                          remove.mutate(x.id);
                      }}
                      aria-label={t('delete')}
                    >
                      <Trash2 size={15} />
                    </button>
                  </div>
                  {x.tickets_total ? (
                    <div className={styles.bar} aria-hidden="true">
                      <i style={{ width: `${(100 * x.tickets_done) / x.tickets_total}%` }} />
                    </div>
                  ) : null}
                  {x.prep.length ? (
                    <div className={s.prep}>
                      <small>{t('study.prep', { done: doneBlocks, total: x.prep.length })}</small>
                      <div className={styles.pills} role="group" aria-label={t('study.prepBlocks')}>
                        {x.prep.map((b) => (
                          <button
                            key={b.id}
                            type="button"
                            aria-pressed={b.status === 'DONE'}
                            onClick={() => prep.mutate(b.id)}
                            title={t('study.toggleBlock')}
                          >
                            {b.status === 'DONE' ? '✓ ' : ''}
                            {when(b.start_at)}
                          </button>
                        ))}
                      </div>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        ) : (
          <p className={styles.muted}>{t('study.none')}</p>
        )}
        {tickets.error || remove.error || prep.error ? (
          <Alert>{errorMessage(tickets.error ?? remove.error ?? prep.error)}</Alert>
        ) : null}
      </section>
      <aside className={styles.panel} aria-labelledby="exam-form">
        <h2 id="exam-form">{form.id ? t('study.editTitle') : t('study.add')}</h2>
        <form
          className={styles.stack}
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate(undefined);
          }}
        >
          <TextField
            label={t('study.subject')}
            value={form.subject}
            required
            maxLength={120}
            onChange={field('subject')}
          />
          <TextField
            label={t('study.date')}
            type="date"
            value={form.date}
            min={data.today}
            required
            onChange={field('date')}
          />
          <TextField
            label={t('study.ticketsTotal')}
            type="number"
            min={0}
            max={500}
            value={form.tickets}
            onChange={field('tickets')}
          />
          {form.id ? (
            <>
              <TextField
                label={t('study.ticketsLearned')}
                type="number"
                min={0}
                max={500}
                value={form.done}
                onChange={field('done')}
              />
              <div className={styles.formGrid}>
                <TextField
                  label={t('study.prepMinutes')}
                  type="number"
                  min={15}
                  max={480}
                  value={form.minutes}
                  onChange={field('minutes')}
                />
                <TextField
                  label={t('study.prepDays')}
                  type="number"
                  min={1}
                  max={60}
                  value={form.days}
                  onChange={field('days')}
                />
              </div>
            </>
          ) : null}
          <Button type="submit" loading={save.isPending} disabled={!form.subject.trim()}>
            {form.id ? t('study.saveEdit') : t('study.save')}
          </Button>
          {form.id ? (
            <Button variant="secondary" onClick={() => setForm(blank)}>
              {t('money.cancel')}
            </Button>
          ) : null}
        </form>
        <p className={styles.subtle}>{form.id ? t('study.replanHint') : t('study.prepHint')}</p>
        {made !== null && save.isSuccess ? (
          <p className={styles.subtle}>{t('study.planned', { count: made })}</p>
        ) : null}
        {save.error ? <Alert>{errorMessage(save.error)}</Alert> : null}
      </aside>
    </div>
  );
}

/* ---------------------------------------------------------------- money */

type ExpenseForm = {
  id: string | null;
  amount: string;
  note: string;
  category: ExpenseCategory | '';
  spent_on: string;
};

function Money({ data }: { data: LifeData }) {
  const { t } = useTranslation('life');
  const errorMessage = useErrorMessage();
  const prefs = usePrefs();
  const day = useDay();
  const m = data.money;
  const limit = Number(m.monthly_limit);
  const total = Number(m.month_total);
  const income = Number(m.month_income);
  const prev = Number(m.prev_month_same_day);
  const blank: ExpenseForm = { id: null, amount: '', note: '', category: '', spent_on: data.today };
  const [form, setForm] = useState<ExpenseForm>(blank);
  const [inc, setInc] = useState({ amount: '', note: '' });
  const [budget, setBudget] = useState(limit ? String(limit) : '');
  const [catLimits, setCatLimits] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      EXPENSE_CATEGORIES.map((c) => [
        c,
        m.category_limits[c] ? String(Number(m.category_limits[c])) : '',
      ]),
    ),
  );
  const save = useLifeMutation(
    () =>
      form.id && form.category
        ? lifeApi.editExpense(form.id, {
            amount: form.amount,
            note: form.note,
            category: form.category,
            spent_on: form.spent_on,
          })
        : lifeApi.addExpense({
            amount: form.amount,
            note: form.note,
            category: form.category || undefined,
          }),
    () => setForm(blank),
  );
  const remove = useLifeMutation(lifeApi.removeExpense, undefined, (d, id: string) => ({
    ...d,
    money: { ...d.money, expenses: d.money.expenses.filter((x) => x.id !== id) },
  }));
  const addIncome = useLifeMutation(
    () => lifeApi.addIncome(inc),
    () => setInc({ amount: '', note: '' }),
  );
  const removeIncome = useLifeMutation(lifeApi.removeIncome, undefined, (d, id: string) => ({
    ...d,
    money: { ...d.money, incomes: d.money.incomes.filter((x) => x.id !== id) },
  }));
  const saveBudget = useLifeMutation(() =>
    lifeApi.setBudget({
      monthly_limit: budget || '0',
      category_limits: Object.fromEntries(Object.entries(catLimits).map(([c, v]) => [c, v || '0'])),
    }),
  );
  const cur = (v: string | number) => `${num(v)} ${m.currency}`;
  const daily = new Map(m.daily.map((d) => [d.date, Number(d.total)]));
  const monthDays = Array.from({ length: Number(data.today.slice(8, 10)) }, (_, k) =>
    addDays(startOfMonth(data.today), k),
  );
  const diff = prev ? Math.round((100 * (total - prev)) / prev) : null;

  return (
    <>
      <dl className={styles.stats}>
        <div className={styles.stat}>
          <dt>{t('money.today')}</dt>
          <dd>{cur(m.today_total)}</dd>
        </div>
        <div className={styles.stat}>
          <dt>{t('money.month')}</dt>
          <dd>{cur(total)}</dd>
          {diff !== null ? (
            <small>{t(diff > 0 ? 'money.more' : 'money.less', { value: Math.abs(diff) })}</small>
          ) : null}
        </div>
        <div className={styles.stat}>
          <dt>{t('money.left')}</dt>
          <dd>{limit ? cur(limit - total) : '—'}</dd>
        </div>
        <div className={styles.stat}>
          <dt>{t('money.balance')}</dt>
          <dd>{income ? cur(income - total) : '—'}</dd>
          {income ? <small>{t('money.income', { value: cur(income) })}</small> : null}
        </div>
      </dl>
      {limit ? (
        <div
          className={styles.bar}
          role="meter"
          aria-label={t('money.limitUsed')}
          aria-valuemin={0}
          aria-valuemax={limit}
          aria-valuenow={Math.min(total, limit)}
        >
          <i
            className={total > limit ? s.over : undefined}
            style={{ width: `${Math.min(100, (100 * total) / limit)}%` }}
          />
        </div>
      ) : null}
      {m.daily.length ? (
        <section className={styles.panel} aria-labelledby="daily-title">
          <h3 id="daily-title">{t('money.daily')}</h3>
          <ColumnChart
            ariaLabel={t('money.daily')}
            tableLabel={t('money.daily')}
            format={(v) => cur(v)}
            data={monthDays.map((d) => ({
              key: d,
              label: d.slice(8, 10).replace(/^0/, ''),
              title: formatKey(d, prefs.language, {
                weekday: 'long',
                day: 'numeric',
                month: 'long',
              }),
              value: daily.get(d) ?? 0,
            }))}
          />
        </section>
      ) : null}
      <div className={styles.split}>
        <section className={styles.panel} aria-labelledby="exp-title">
          <h2 id="exp-title">
            <Wallet size={16} /> {t('money.expenses')}
          </h2>
          {m.by_category.length ? (
            <div className={styles.pills} aria-label={t('money.byCategory')}>
              {m.by_category.map((c) => {
                const cap = Number(m.category_limits[c.category] ?? 0);
                return (
                  <span
                    key={c.category}
                    className={styles.chip}
                    data-tone={cap && Number(c.total) > cap ? 'danger' : undefined}
                  >
                    {c.label} · {cur(c.total)}
                    {cap ? ` / ${num(cap)}` : ''}
                  </span>
                );
              })}
            </div>
          ) : null}
          {m.expenses.length ? (
            <ul className={styles.list}>
              {m.expenses.map((x) => (
                <li key={x.id} className={styles.item} data-editing={form.id === x.id || undefined}>
                  <button
                    type="button"
                    className={styles.itemLink}
                    onClick={() =>
                      setForm({
                        id: x.id,
                        amount: String(Number(x.amount)),
                        note: x.note,
                        category: x.category,
                        spent_on: x.spent_on,
                      })
                    }
                    aria-label={t('money.edit', { value: cur(x.amount) })}
                  >
                    <strong>
                      {cur(x.amount)}
                      {x.note ? ` · ${x.note}` : ''}
                    </strong>
                    <small>
                      {day(x.spent_on)} · {x.category_label}
                    </small>
                  </button>
                  <button
                    type="button"
                    className={styles.iconBtn}
                    onClick={() => remove.mutate(x.id)}
                    aria-label={t('delete')}
                  >
                    <Trash2 size={15} />
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className={styles.muted}>{t('money.none')}</p>
          )}
          {remove.error ? <Alert>{errorMessage(remove.error)}</Alert> : null}
        </section>
        <aside className={styles.stack}>
          <section className={styles.panel} aria-labelledby="exp-form">
            <h2 id="exp-form">{form.id ? t('money.editTitle') : t('money.add')}</h2>
            <form
              className={styles.stack}
              onSubmit={(e) => {
                e.preventDefault();
                save.mutate(undefined);
              }}
            >
              <TextField
                label={`${t('money.amount')}, ${m.currency}`}
                inputMode="decimal"
                value={form.amount}
                required
                onChange={(e) => setForm((f) => ({ ...f, amount: e.target.value }))}
              />
              <TextField
                label={t('money.note')}
                value={form.note}
                maxLength={200}
                onChange={(e) => setForm((f) => ({ ...f, note: e.target.value }))}
              />
              <SelectField
                label={t('money.category')}
                value={form.category}
                options={[
                  ...(form.id ? [] : [{ value: '', label: t('money.auto') }]),
                  ...EXPENSE_CATEGORIES.map((c) => ({ value: c, label: t(`categories.${c}`) })),
                ]}
                onChange={(e) =>
                  setForm((f) => ({ ...f, category: e.target.value as ExpenseCategory | '' }))
                }
              />
              {form.id ? (
                <TextField
                  label={t('money.date')}
                  type="date"
                  max={data.today}
                  value={form.spent_on}
                  required
                  onChange={(e) => setForm((f) => ({ ...f, spent_on: e.target.value }))}
                />
              ) : null}
              <Button type="submit" loading={save.isPending} disabled={!form.amount.trim()}>
                {form.id ? t('money.saveEdit') : t('money.save')}
              </Button>
              {form.id ? (
                <Button variant="secondary" onClick={() => setForm(blank)}>
                  {t('money.cancel')}
                </Button>
              ) : null}
            </form>
            {save.error ? <Alert>{errorMessage(save.error)}</Alert> : null}
          </section>
          <section className={styles.panel} aria-labelledby="income-form">
            <h2 id="income-form">{t('money.incomes')}</h2>
            <form
              className={styles.stack}
              onSubmit={(e) => {
                e.preventDefault();
                addIncome.mutate(undefined);
              }}
            >
              <TextField
                label={`${t('money.amount')}, ${m.currency}`}
                inputMode="decimal"
                value={inc.amount}
                required
                onChange={(e) => setInc((f) => ({ ...f, amount: e.target.value }))}
              />
              <TextField
                label={t('money.incomeNote')}
                value={inc.note}
                maxLength={200}
                onChange={(e) => setInc((f) => ({ ...f, note: e.target.value }))}
              />
              <Button
                type="submit"
                variant="secondary"
                loading={addIncome.isPending}
                disabled={!inc.amount.trim()}
              >
                {t('money.addIncome')}
              </Button>
            </form>
            {m.incomes.length ? (
              <ul className={styles.list}>
                {m.incomes.map((x) => (
                  <li key={x.id} className={styles.item}>
                    <div className={s.info}>
                      <strong>
                        +{cur(x.amount)}
                        {x.note ? ` · ${x.note}` : ''}
                      </strong>
                      <small>{day(x.received_on)}</small>
                    </div>
                    <button
                      type="button"
                      className={styles.iconBtn}
                      onClick={() => removeIncome.mutate(x.id)}
                      aria-label={t('delete')}
                    >
                      <Trash2 size={15} />
                    </button>
                  </li>
                ))}
              </ul>
            ) : null}
            {addIncome.error || removeIncome.error ? (
              <Alert>{errorMessage(addIncome.error ?? removeIncome.error)}</Alert>
            ) : null}
          </section>
          <section className={styles.panel} aria-labelledby="budget-form">
            <h2 id="budget-form">{t('money.limit')}</h2>
            <form
              className={styles.stack}
              onSubmit={(e) => {
                e.preventDefault();
                saveBudget.mutate(undefined);
              }}
            >
              <TextField
                label={`${t('money.limitLabel')}, ${m.currency}`}
                type="number"
                min={0}
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
              />
              <details>
                <summary className={styles.subtle}>{t('money.categoryLimits')}</summary>
                <div className={styles.stack}>
                  {EXPENSE_CATEGORIES.map((c) => (
                    <TextField
                      key={c}
                      label={t(`categories.${c}`)}
                      type="number"
                      min={0}
                      value={catLimits[c] ?? ''}
                      onChange={(e) => setCatLimits((x) => ({ ...x, [c]: e.target.value }))}
                    />
                  ))}
                </div>
              </details>
              <Button type="submit" variant="secondary" loading={saveBudget.isPending}>
                {t('money.saveLimit')}
              </Button>
            </form>
            {saveBudget.isSuccess ? <p className={styles.subtle}>{t('saved')}</p> : null}
            {saveBudget.error ? <Alert>{errorMessage(saveBudget.error)}</Alert> : null}
          </section>
        </aside>
      </div>
    </>
  );
}

/* ---------------------------------------------------------------- sleep */

function Sleep({ data }: { data: LifeData }) {
  const { t } = useTranslation('life');
  const prefs = usePrefs();
  const errorMessage = useErrorMessage();
  const [date, setDate] = useState(data.today);
  const rate = useLifeMutation(
    (q: number) => lifeApi.rateSleep(date, q),
    undefined,
    (d, q) => ({
      ...d,
      sleep: [...d.sleep.filter((x) => x.date !== date), { date, quality: q as 1 | 2 | 3 }],
    }),
  );
  const byDate = new Map(data.sleep.map((x) => [x.date, x.quality]));
  const days = Array.from({ length: 14 }, (_, i) => addDays(data.today, i - 13));
  const current = byDate.get(date);
  const good = data.sleep.filter((x) => x.quality === 3).length;
  const bad = data.sleep.filter((x) => x.quality === 1).length;

  return (
    <div className={styles.split}>
      <section className={styles.panel} aria-labelledby="sleep-title">
        <h2 id="sleep-title">
          <Moon size={16} /> {t('sleep.last14')}
        </h2>
        <ol className={s.nights}>
          {days.map((d) => {
            const q = byDate.get(d);
            return (
              <li
                key={d}
                data-today={d === data.today || undefined}
                title={formatKey(d, prefs.language, {
                  weekday: 'long',
                  day: 'numeric',
                  month: 'long',
                })}
              >
                <span>{formatKey(d, prefs.language, { weekday: 'short', day: 'numeric' })}</span>
                <b aria-label={q ? t(`sleep.q${q}`) : t('sleep.noRating')}>{q ? SLEEP[q] : '·'}</b>
              </li>
            );
          })}
        </ol>
        <p className={styles.muted}>
          {data.sleep.length
            ? t('sleep.summary', { rated: data.sleep.length, good, bad })
            : t('sleep.none')}
        </p>
      </section>
      <aside className={styles.panel} aria-labelledby="sleep-form">
        <h2 id="sleep-form">{t('sleep.howSlept')}</h2>
        <TextField
          label={t('sleep.night')}
          type="date"
          value={date}
          max={data.today}
          onChange={(e) => setDate(e.target.value)}
        />
        <div className={styles.pills} role="group" aria-label={t('sleep.howSlept')}>
          {([1, 2, 3] as const).map((q) => (
            <button
              key={q}
              type="button"
              aria-pressed={current === q}
              onClick={() => rate.mutate(q)}
            >
              {SLEEP[q]} {t(`sleep.q${q}`)}
            </button>
          ))}
        </div>
        {rate.error ? <Alert>{errorMessage(rate.error)}</Alert> : null}
        <SleepEffect effect={data.sleep_effect} />
      </aside>
    </div>
  );
}

const MIN_RATED = 5;

function SleepEffect({ effect }: { effect: LifeData['sleep_effect'] }) {
  const { t } = useTranslation('life');
  return (
    <section className={styles.stack} aria-labelledby="sleep-effect">
      <h3 id="sleep-effect">{t('sleep.effect')}</h3>
      {effect.good && effect.bad ? (
        <>
          {(['good', 'bad'] as const).map((k) => (
            <div key={k} className={styles.stack} style={{ gap: 4 }}>
              <small className={styles.subtle}>
                {t(`sleep.after_${k}`, { pct: effect[k]?.pct, blocks: effect[k]?.blocks })}
              </small>
              <div className={styles.bar} aria-hidden="true">
                <i
                  className={k === 'bad' ? s.over : undefined}
                  style={{ width: `${effect[k]?.pct ?? 0}%` }}
                />
              </div>
            </div>
          ))}
        </>
      ) : (
        <p className={styles.muted}>
          {effect.rated < MIN_RATED
            ? t('sleep.needMore', { count: MIN_RATED - effect.rated })
            : t('sleep.needBoth')}
        </p>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------- people */

function People({ data }: { data: LifeData }) {
  const { t } = useTranslation('life');
  const errorMessage = useErrorMessage();
  const day = useDay();
  const [form, setForm] = useState({ name: '', birthday: '', every: '' });
  const add = useLifeMutation(
    () =>
      lifeApi.addContact({
        name: form.name,
        birthday: form.birthday.trim() || undefined,
        every_days: form.every ? Number(form.every) : null,
      }),
    () => setForm({ name: '', birthday: '', every: '' }),
  );
  const touch = useLifeMutation(lifeApi.touchContact, undefined, (d, id: string) => ({
    ...d,
    contacts: d.contacts.map((c) =>
      c.id === id
        ? { ...c, last_contact: d.today, due: c.due?.kind === 'silent' ? null : c.due }
        : c,
    ),
  }));
  const remove = useLifeMutation(lifeApi.removeContact, undefined, (d, id: string) => ({
    ...d,
    contacts: d.contacts.filter((c) => c.id !== id),
  }));
  const people = [...data.contacts].sort((a, b) => Number(!!b.due) - Number(!!a.due));

  return (
    <div className={styles.split}>
      <section className={styles.panel} aria-labelledby="people-title">
        <h2 id="people-title">
          <Users size={16} /> {t('people.title')}
        </h2>
        {people.length ? (
          <ul className={styles.list}>
            {people.map((c) => (
              <li key={c.id} className={styles.item}>
                <div className={s.info}>
                  <strong>{c.name}</strong>
                  <small>
                    {[
                      c.next_birthday ? `🎂 ${day(c.next_birthday)}` : null,
                      c.every_days ? t('people.every', { count: c.every_days }) : null,
                      c.last_contact ? t('people.last', { date: day(c.last_contact) }) : null,
                    ]
                      .filter(Boolean)
                      .join(' · ')}
                  </small>
                  {c.due ? (
                    <span className={styles.chip} data-tone="warning">
                      {c.due.kind === 'birthday'
                        ? t(c.due.days ? 'people.birthdayTomorrow' : 'people.birthdayToday')
                        : t('people.silent', { count: c.due.days })}
                    </span>
                  ) : null}
                </div>
                <button
                  type="button"
                  className={styles.iconBtn}
                  onClick={() => touch.mutate(c.id)}
                  aria-label={t('people.touched', { name: c.name })}
                  title={t('people.touched', { name: c.name })}
                >
                  <Check size={15} />
                </button>
                <button
                  type="button"
                  className={styles.iconBtn}
                  onClick={() => {
                    if (window.confirm(t('people.confirmDelete', { name: c.name })))
                      remove.mutate(c.id);
                  }}
                  aria-label={t('delete')}
                >
                  <Trash2 size={15} />
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className={styles.muted}>{t('people.none')}</p>
        )}
        {touch.error || remove.error ? (
          <Alert>{errorMessage(touch.error ?? remove.error)}</Alert>
        ) : null}
      </section>
      <aside className={styles.panel} aria-labelledby="person-form">
        <h2 id="person-form">{t('people.add')}</h2>
        <form
          className={styles.stack}
          onSubmit={(e) => {
            e.preventDefault();
            add.mutate(undefined);
          }}
        >
          <TextField
            label={t('people.name')}
            value={form.name}
            required
            maxLength={80}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
          />
          <TextField
            label={t('people.birthday')}
            placeholder="25.03"
            pattern="\d{1,2}\.\d{1,2}"
            value={form.birthday}
            onChange={(e) => setForm((f) => ({ ...f, birthday: e.target.value }))}
          />
          <TextField
            label={t('people.everyLabel')}
            type="number"
            min={1}
            max={365}
            value={form.every}
            onChange={(e) => setForm((f) => ({ ...f, every: e.target.value }))}
          />
          <Button type="submit" loading={add.isPending} disabled={!form.name.trim()}>
            {t('people.save')}
          </Button>
        </form>
        {add.error ? <Alert>{errorMessage(add.error)}</Alert> : null}
      </aside>
    </div>
  );
}

/* ---------------------------------------------------------------- spirit */

function Spirit() {
  const { t } = useTranslation('life');
  const prefs = usePrefs();
  const errorMessage = useErrorMessage();
  const qc = useQueryClient();
  const spirit = useQuery({ queryKey: spiritKey, queryFn: spiritApi.get });
  const [pages, setPages] = useState('');
  const quran = useMutation({
    mutationFn: () => spiritApi.quran(Number(pages)),
    onSuccess: () => setPages(''),
    onSettled: () => qc.invalidateQueries({ queryKey: lifeKey }),
  });
  if (spirit.isPending) return <FullPageSpinner />;
  if (spirit.error || !spirit.data) return <Alert>{errorMessage(spirit.error)}</Alert>;
  const d = spirit.data;
  const done = Number(d.quran?.done ?? 0);
  const total = Number(d.quran?.total ?? 604);

  return (
    <div className={styles.split}>
      <div className={styles.stack}>
        <section className={styles.panel} aria-labelledby="times-title">
          <div className={styles.panelHead}>
            <h2 id="times-title">
              <Moon size={16} /> {t('spirit.times', { city: d.settings.city })}
            </h2>
            {d.in_ramadan ? (
              <span className={styles.chip} data-tone="accent">
                🌙 {t('spirit.ramadan')}
              </span>
            ) : null}
          </div>
          <dl className={styles.stats}>
            {PRAYER_TIMES.map((k) => (
              <div className={styles.stat} key={k}>
                <dt>{t(`spirit.prayer.${k}`)}</dt>
                <dd>{formatTime(new Date(d.times[k]), prefs)}</dd>
              </div>
            ))}
          </dl>
        </section>
        <section className={styles.panel} aria-labelledby="quran-title">
          <h2 id="quran-title">📗 {t('spirit.quran')}</h2>
          <p className={styles.muted}>
            {t('spirit.quranProgress', { done: Math.round(done), total: Math.round(total) })}
          </p>
          <div
            className={styles.bar}
            role="meter"
            aria-label={t('spirit.quran')}
            aria-valuemin={0}
            aria-valuemax={total}
            aria-valuenow={done}
          >
            <i style={{ width: `${(100 * done) / total}%` }} />
          </div>
          <form
            className={styles.row}
            onSubmit={(e) => {
              e.preventDefault();
              quran.mutate();
            }}
          >
            <div className={styles.grow}>
              <TextField
                label={t('spirit.pages')}
                type="number"
                min={1}
                max={604}
                value={pages}
                onChange={(e) => setPages(e.target.value)}
              />
            </div>
            <Button type="submit" loading={quran.isPending} disabled={!Number(pages)}>
              {t('spirit.addPages')}
            </Button>
          </form>
          {quran.error ? <Alert>{errorMessage(quran.error)}</Alert> : null}
        </section>
      </div>
      <PrayerSettingsForm key={JSON.stringify(d.settings)} settings={d.settings} />
    </div>
  );
}

function PrayerSettingsForm({ settings }: { settings: PrayerSettings }) {
  const { t } = useTranslation('life');
  const errorMessage = useErrorMessage();
  const qc = useQueryClient();
  const [f, setF] = useState(settings);
  const set = <K extends keyof PrayerSettings>(k: K, v: PrayerSettings[K]) =>
    setF((x) => ({ ...x, [k]: v }));
  const save = useMutation({
    mutationFn: () => spiritApi.save({ ...f, juma_start: f.juma_start.slice(0, 5) }),
    onSuccess: (data) => qc.setQueryData(spiritKey, data),
  });
  const check = (k: 'enabled' | 'juma' | 'azkar', label: string) => (
    <label className={styles.toggle}>
      <input type="checkbox" checked={f[k]} onChange={(e) => set(k, e.target.checked)} />
      {label}
    </label>
  );

  return (
    <aside className={styles.panel} aria-labelledby="prayer-settings">
      <h2 id="prayer-settings">{t('spirit.settings')}</h2>
      <form
        className={styles.stack}
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        {check('enabled', t('spirit.enabled'))}
        <TextField
          label={t('spirit.city')}
          value={f.city}
          maxLength={80}
          onChange={(e) => set('city', e.target.value)}
        />
        <div className={styles.formGrid}>
          <TextField
            label={t('spirit.lat')}
            type="number"
            step="0.0001"
            min={-66}
            max={66}
            value={f.latitude}
            onChange={(e) => set('latitude', Number(e.target.value))}
          />
          <TextField
            label={t('spirit.lng')}
            type="number"
            step="0.0001"
            min={-180}
            max={180}
            value={f.longitude}
            onChange={(e) => set('longitude', Number(e.target.value))}
          />
        </div>
        <SelectField
          label={t('spirit.asr')}
          value={String(f.asr_factor)}
          options={[
            { value: '2', label: t('spirit.hanafi') },
            { value: '1', label: t('spirit.shafii') },
          ]}
          onChange={(e) => set('asr_factor', Number(e.target.value) as 1 | 2)}
        />
        {check('juma', t('spirit.juma'))}
        {f.juma ? (
          <TextField
            label={t('spirit.jumaStart')}
            type="time"
            value={f.juma_start.slice(0, 5)}
            onChange={(e) => set('juma_start', e.target.value)}
          />
        ) : null}
        {check('azkar', t('spirit.azkar'))}
        <TextField
          label={t('spirit.reminder')}
          type="number"
          min={0}
          max={120}
          value={f.reminder_minutes}
          onChange={(e) => set('reminder_minutes', Number(e.target.value))}
        />
        <div className={styles.formGrid}>
          <TextField
            label={t('spirit.ramadanStart')}
            type="date"
            value={f.ramadan_start ?? ''}
            onChange={(e) => set('ramadan_start', e.target.value || null)}
          />
          <TextField
            label={t('spirit.ramadanEnd')}
            type="date"
            value={f.ramadan_end ?? ''}
            min={f.ramadan_start ?? undefined}
            onChange={(e) => set('ramadan_end', e.target.value || null)}
          />
        </div>
        <Button type="submit" loading={save.isPending}>
          {t('spirit.save')}
        </Button>
      </form>
      <p className={styles.subtle}>{t('spirit.replanHint')}</p>
      {save.isSuccess ? <p className={styles.subtle}>{t('spirit.saved')}</p> : null}
      {save.error ? <Alert>{errorMessage(save.error)}</Alert> : null}
    </aside>
  );
}
