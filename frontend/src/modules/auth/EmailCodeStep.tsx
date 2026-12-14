import { KeyRound, MailCheck } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import { authApi } from '@/shared/api/auth';
import { Alert, Button, TextField } from '@/shared/components/ui';
import { useErrorMessage } from '@/shared/hooks/useErrorMessage';

import styles from './auth.module.css';
import { useCompleteSignIn } from './useCompleteSignIn';

const RESEND_SECONDS = 60; // the server accepts a new code request once a minute

export const CODE_PATTERN = /^\d{6}$/;

/** "Send again" with a countdown; `onResend` throws to show an error. */
export function ResendButton({
  onResend,
  onError,
}: {
  onResend: () => Promise<void>;
  onError: (error: unknown) => void;
}) {
  const { t } = useTranslation('auth');
  const [left, setLeft] = useState(RESEND_SECONDS);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (left <= 0) return;
    const timer = setTimeout(() => setLeft((s) => s - 1), 1000);
    return () => clearTimeout(timer);
  }, [left]);

  const resend = async () => {
    setSending(true);
    try {
      await onResend();
      setLeft(RESEND_SECONDS);
    } catch (error) {
      onError(error);
    } finally {
      setSending(false);
    }
  };

  return (
    <Button type="button" variant="ghost" disabled={left > 0} loading={sending} onClick={resend}>
      {left > 0 ? t('code.resendIn', { count: left }) : t('code.resend')}
    </Button>
  );
}

export function CodeField({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}) {
  const { t } = useTranslation('auth');
  return (
    <TextField
      label={t('fields.code')}
      inputMode="numeric"
      autoComplete="one-time-code"
      autoFocus
      maxLength={6}
      placeholder="123456"
      icon={<KeyRound size={16} />}
      value={value}
      onChange={(e) => onChange(e.target.value.replace(/\D/g, '').slice(0, 6))}
    />
  );
}

/** Second step of sign-up (or of signing in to an unconfirmed account): the emailed code. */
export default function EmailCodeStep({ email }: { email: string }) {
  const { t } = useTranslation('auth');
  const toMessage = useErrorMessage();
  const completeSignIn = useCompleteSignIn();
  const [code, setCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!CODE_PATTERN.test(code)) {
      setError(t('code.sixDigits'));
      return;
    }
    setError(null);
    setBusy(true);
    try {
      completeSignIn(await authApi.verifyEmail(email, code));
    } catch (err) {
      setError(toMessage(err));
      setBusy(false);
    }
  };

  return (
    <form className={styles.form} onSubmit={submit} noValidate>
      <div className={styles.heading}>
        <h1>{t('code.title')}</h1>
        <p>{t('code.sent', { email })}</p>
      </div>
      {error ? <Alert>{error}</Alert> : null}
      <CodeField value={code} onChange={setCode} />
      <Button
        type="submit"
        size="lg"
        block
        loading={busy}
        icon={busy ? undefined : <MailCheck size={17} />}
        className={styles.submit}
      >
        {t('code.submit')}
      </Button>
      <ResendButton
        onResend={() => authApi.resendCode(email)}
        onError={(err) => setError(toMessage(err))}
      />
    </form>
  );
}
