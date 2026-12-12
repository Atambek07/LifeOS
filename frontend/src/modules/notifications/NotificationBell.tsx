import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bell, CheckCheck } from 'lucide-react';
import { AnimatePresence, motion } from 'motion/react';
import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { insightKeys, notificationsApi, type AppNotification } from '@/shared/api/insight';
import { useCelebration } from '@/shared/components/motion-utils';
import { usePrefs } from '@/shared/hooks/usePrefs';
import { formatTime } from '@/shared/utils/datetime';

import styles from './notifications.module.css';

/** In-app notifications (ADR-020): polled, never pushed. */
export function NotificationBell({ align = 'left' }: { align?: 'left' | 'right' }) {
  const { t } = useTranslation('notifications');
  const prefs = usePrefs();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  // The panel is portalled to <body>: the sidebar scrolls and has a backdrop filter, which clip it.
  const [pos, setPos] = useState<CSSProperties>({});
  const toggle = () => {
    const r = box.current?.getBoundingClientRect();
    if (r)
      setPos(
        align === 'right'
          ? // Pinned to the screen edge: the bell sits ~90px in, so a bell-aligned panel overflows left on phones.
            { top: r.bottom + 6, right: 16 }
          : { top: r.bottom + 6, left: r.left },
      );
    setOpen((v) => !v);
  };
  const unread = useQuery({
    queryKey: [...insightKeys.notifications, 'unread'],
    queryFn: notificationsApi.unread,
    refetchInterval: 60_000,
  });
  const list = useQuery({
    queryKey: [...insightKeys.notifications, 'list'],
    queryFn: notificationsApi.list,
    enabled: open,
  });
  const refresh = () => void qc.invalidateQueries({ queryKey: insightKeys.notifications });
  const read = useMutation({ mutationFn: notificationsApi.read, onSettled: refresh });
  const readAll = useMutation({ mutationFn: notificationsApi.readAll, onSettled: refresh });

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (!box.current?.contains(target) && !panel.current?.contains(target)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    // A fixed panel would drift away from the bell, so it closes instead.
    const close = () => setOpen(false);
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    window.addEventListener('resize', close);
    window.addEventListener('scroll', close);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
      window.removeEventListener('resize', close);
      window.removeEventListener('scroll', close);
    };
  }, [open]);

  const count = unread.data?.count ?? 0;
  // The bell swings each time a new notification arrives (not on page load).
  const [seen, setSeen] = useState<number | undefined>(undefined);
  useEffect(() => {
    if (unread.data) setSeen((prev) => (prev === undefined ? count : Math.max(prev, count)));
  }, [unread.data, count]);
  const ring = useCelebration(seen === undefined ? undefined : count > seen);
  const text = (n: AppNotification) => {
    const p = { ...n.params } as Record<string, unknown>;
    if (typeof p.start_at === 'string') p.time = formatTime(new Date(p.start_at), prefs);
    if (Array.isArray(p.signals))
      p.signals = (p.signals as string[]).map((x) => t(`signal.${x}`)).join(', ');
    return t(`message.${n.message_key}`, { ...p, defaultValue: n.message_key });
  };
  const openItem = (n: AppNotification) => {
    if (!n.read_at) read.mutate(n.id);
    setOpen(false);
    if (n.link) navigate(n.link);
  };

  return (
    <div className={styles.wrap} ref={box}>
      <button
        type="button"
        className={styles.bell}
        onClick={toggle}
        aria-label={count ? t('labelUnread', { count }) : t('label')}
        aria-expanded={open}
      >
        <motion.span
          key={ring}
          className={styles.bellIcon}
          initial={{ rotate: 0 }}
          animate={ring ? { rotate: [0, -18, 15, -10, 6, 0] } : undefined}
          transition={{ duration: 0.8, ease: 'easeInOut' }}
        >
          <Bell size={18} />
        </motion.span>
        <AnimatePresence>
          {count ? (
            <motion.b
              key={count}
              className={styles.dot}
              initial={{ scale: 0.3 }}
              animate={{ scale: 1 }}
              exit={{ scale: 0, opacity: 0 }}
              transition={{ type: 'spring', stiffness: 600, damping: 16 }}
            >
              {count > 9 ? '9+' : count}
            </motion.b>
          ) : null}
        </AnimatePresence>
      </button>
      {createPortal(
        <AnimatePresence>
          {open ? (
            <motion.div
              ref={panel}
              className={styles.panel}
              style={pos}
              initial={{ opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              role="dialog"
              aria-label={t('label')}
            >
              <div className={styles.head}>
                <strong>{t('label')}</strong>
                {count ? (
                  <button type="button" onClick={() => readAll.mutate()}>
                    <CheckCheck size={14} /> {t('readAll')}
                  </button>
                ) : null}
              </div>
              {list.data?.results.length ? (
                <ul>
                  {list.data.results.map((n) => (
                    <li key={n.id}>
                      <button
                        type="button"
                        onClick={() => openItem(n)}
                        data-unread={!n.read_at || undefined}
                      >
                        <span>{text(n)}</span>
                        <small>{formatTime(new Date(n.created_at), prefs)}</small>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className={styles.empty}>{list.isLoading ? '…' : t('empty')}</p>
              )}
            </motion.div>
          ) : null}
        </AnimatePresence>,
        document.body,
      )}
    </div>
  );
}
