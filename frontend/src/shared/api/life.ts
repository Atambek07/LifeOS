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
}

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
    monthly_limit: string;
    month_total: string;
    today_total: string;
    by_category: Array<{ category: ExpenseCategory; label: string; total: string }>;
    expenses: Expense[];
  };
  sleep: Array<{ date: string; quality: 1 | 2 | 3 }>;
  contacts: Contact[];
}

export const lifeKey = ['life'] as const;

export const lifeApi = {
  get: () => api.get<LifeData>('/life/'),
  addExam: (input: { subject: string; date: string; tickets_total: number }) =>
    api.post<{ exam: Exam; blocks: number }>('/life/exams/', input),
  setTickets: (id: string, tickets_done: number) =>
    api.patch<Exam>(`/life/exams/${id}/`, { tickets_done }),
  removeExam: (id: string) => api.delete(`/life/exams/${id}/`),
  addExpense: (input: { amount: string; note: string; category?: ExpenseCategory }) =>
    api.post<Expense>('/life/expenses/', input),
  removeExpense: (id: string) => api.delete(`/life/expenses/${id}/`),
  setBudget: (monthly_limit: string) =>
    request<unknown>('/life/budget/', { method: 'PUT', body: { monthly_limit } }),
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
