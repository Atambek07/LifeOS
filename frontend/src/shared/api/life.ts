/** Life areas shared with the Telegram bot: exams, money, sleep, people. */
import { api, request } from '@/shared/api/client';

export interface Exam {
  id: string;
  subject: string;
  date: string;
  tickets_total: number;
  tickets_done: number;
  prep_minutes: number;
  prep_days: number;
  prep: Array<{ id: string; start_at: string; end_at: string; status: string }>;
  classes_left: number;
}

export type ExamEdit = Partial<
  Pick<Exam, 'subject' | 'date' | 'tickets_total' | 'tickets_done' | 'prep_minutes' | 'prep_days'>
>;

export const EXPENSE_CATEGORIES = [
  'FOOD',
  'TRANSPORT',
  'STUDY',
  'HOME',
  'HEALTH',
  'FUN',
  'GIFTS',
  'TECH',
  'OTHER',
] as const;
export type ExpenseCategory = (typeof EXPENSE_CATEGORIES)[number];

export interface Expense {
  id: string;
  amount: string;
  category: ExpenseCategory;
  category_label: string;
  note: string;
  spent_on: string;
}

/** Decimals come as strings from serializers and as numbers from aggregates. */
export type Num = string | number;

export interface Income {
  id: string;
  amount: string;
  note: string;
  received_on: string;
}

export interface Contact {
  id: string;
  name: string;
  birthday: string | null;
  every_days: number | null;
  last_contact: string | null;
  due: { kind: 'birthday' | 'silent'; days: number } | null;
  next_birthday: string | null;
}

export interface LifeData {
  today: string;
  exams: Exam[];
  money: {
    currency: string;
    monthly_limit: Num;
    month_total: Num;
    today_total: Num;
    prev_month_total: Num;
    prev_month_same_day: Num;
    month_income: Num;
    by_category: Array<{ category: ExpenseCategory; label: string; total: Num }>;
    category_limits: Partial<Record<ExpenseCategory, Num>>;
    daily: Array<{ date: string; total: Num }>;
    expenses: Expense[];
    incomes: Income[];
  };
  sleep: Array<{ date: string; quality: 1 | 2 | 3 }>;
  sleep_effect: {
    rated: number;
    good?: { pct: number; blocks: number };
    bad?: { pct: number; blocks: number };
  };
  contacts: Contact[];
}

export const lifeKey = ['life'] as const;

export const lifeApi = {
  get: () => api.get<LifeData>('/life/'),
  addExam: (input: { subject: string; date: string; tickets_total: number }) =>
    api.post<{ exam: Exam; blocks: number }>('/life/exams/', input),
  editExam: (id: string, input: ExamEdit) =>
    api.patch<{ exam: Exam; blocks: number }>(`/life/exams/${id}/`, input),
  togglePrep: (id: string) => api.post<{ status: string }>(`/life/prep/${id}/done/`),
  removeExam: (id: string) => api.delete(`/life/exams/${id}/`),
  addExpense: (input: { amount: string; note: string; category?: ExpenseCategory }) =>
    api.post<Expense>('/life/expenses/', input),
  editExpense: (
    id: string,
    input: { amount: string; note: string; category: ExpenseCategory; spent_on: string },
  ) => api.patch<Expense>(`/life/expenses/${id}/`, input),
  removeExpense: (id: string) => api.delete(`/life/expenses/${id}/`),
  addIncome: (input: { amount: string; note: string }) => api.post<Income>('/life/incomes/', input),
  removeIncome: (id: string) => api.delete(`/life/incomes/${id}/`),
  setBudget: (body: { monthly_limit?: string; category_limits?: Record<string, string> }) =>
    request<unknown>('/life/budget/', { method: 'PUT', body }),
  rateSleep: (date: string, quality: number) =>
    request<unknown>('/life/sleep/', { method: 'PUT', body: { date, quality } }),
  addContact: (input: { name: string; birthday?: string; every_days?: number | null }) =>
    api.post<Contact>('/life/contacts/', input),
  touchContact: (id: string) => api.post<Contact>(`/life/contacts/${id}/touch/`),
  removeContact: (id: string) => api.delete(`/life/contacts/${id}/`),
};

export interface PrayerSettings {
  enabled: boolean;
  city: string;
  latitude: number;
  longitude: number;
  asr_factor: 1 | 2;
  juma: boolean;
  juma_start: string;
  reminder_minutes: number;
  azkar: boolean;
  ramadan_start: string | null;
  ramadan_end: string | null;
}

export const PRAYER_TIMES = ['fajr', 'sunrise', 'dhuhr', 'asr', 'maghrib', 'isha'] as const;

export interface SpiritData {
  settings: PrayerSettings;
  times: Record<(typeof PRAYER_TIMES)[number], string>;
  in_ramadan: boolean;
  quran: { goal_id: string; done: string; total: string } | null;
}

export const spiritKey = ['life', 'spirit'] as const;

export const spiritApi = {
  get: () => api.get<SpiritData>('/life/spirit/'),
  save: (input: Partial<PrayerSettings>) => api.patch<SpiritData>('/life/spirit/', input),
  quran: (pages: number) => api.post<SpiritData['quran']>('/life/quran/', { pages }),
};
