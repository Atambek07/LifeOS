import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { AuthLayout } from '@/app/layouts/AuthLayout';
import ForgotPasswordPage from '@/modules/auth/ForgotPasswordPage';
import LoginPage from '@/modules/auth/LoginPage';
import RegisterPage from '@/modules/auth/RegisterPage';
import { useAuthStore } from '@/shared/store/authStore';
import { apiError, mockFetch, sampleProfile } from '@/test/fetchMock';

afterEach(() => vi.unstubAllGlobals());

const signedIn = () => ({ status: 200, body: { access: 'tok', profile: sampleProfile } });
const codeSent = () => ({
  status: 202,
  body: { verification_required: true, email: 'aibek@example.com' },
});

function renderAt(path: string) {
  useAuthStore.setState({ status: 'anonymous', accessToken: null });
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route element={<AuthLayout />}>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        </Route>
        <Route path="/" element={<h1>dashboard-home</h1>} />
      </Routes>
    </MemoryRouter>,
  );
}

async function signUp() {
  await userEvent.type(screen.getByLabelText('Имя'), 'Айбек');
  await userEvent.type(screen.getByLabelText('Email'), 'aibek@example.com');
  await userEvent.type(screen.getByLabelText('Пароль'), 'Str0ng-Passw0rd!');
  await userEvent.click(screen.getByRole('button', { name: 'Создать аккаунт' }));
}

async function enterCode(code = '123456') {
  const input = await screen.findByLabelText('Код из письма');
  await userEvent.clear(input);
  await userEvent.type(input, code);
}

describe('email code', () => {
  it('asks for the emailed code after sign-up, then signs in', async () => {
    const { calls } = mockFetch({
      'POST /auth/register/': codeSent,
      'POST /auth/email/verify/': signedIn,
    });
    renderAt('/register');
    await signUp();

    expect(await screen.findByText(/aibek@example\.com/)).toBeInTheDocument();
    await enterCode();
    await userEvent.click(screen.getByRole('button', { name: 'Подтвердить' }));

    expect(await screen.findByRole('heading', { name: 'dashboard-home' })).toBeInTheDocument();
    const verify = calls.find((c) => c.url.includes('/auth/email/verify/'))!;
    expect(verify.body).toEqual({ email: 'aibek@example.com', code: '123456' });
    expect(useAuthStore.getState().accessToken).toBe('tok');
  });

  it('shows a wrong code and lets the person try again', async () => {
    mockFetch({
      'POST /auth/register/': codeSent,
      'POST /auth/email/verify/': [() => apiError(400, 'CODE_INVALID'), signedIn],
    });
    renderAt('/register');
    await signUp();

    await enterCode('000000');
    await userEvent.click(screen.getByRole('button', { name: 'Подтвердить' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Неверный код');

    await enterCode('123456');
    await userEvent.click(screen.getByRole('button', { name: 'Подтвердить' }));
    expect(await screen.findByRole('heading', { name: 'dashboard-home' })).toBeInTheDocument();
  });

  it('asks for the code when an unconfirmed account signs in', async () => {
    mockFetch({
      'POST /auth/login/': () => apiError(403, 'EMAIL_NOT_VERIFIED'),
      'POST /auth/email/verify/': signedIn,
    });
    renderAt('/login');

    await userEvent.type(screen.getByLabelText('Email'), 'aibek@example.com');
    await userEvent.type(screen.getByLabelText('Пароль'), 'Str0ng-Passw0rd!');
    await userEvent.click(screen.getByRole('button', { name: 'Войти' }));

    await enterCode();
    await userEvent.click(screen.getByRole('button', { name: 'Подтвердить' }));
    expect(await screen.findByRole('heading', { name: 'dashboard-home' })).toBeInTheDocument();
  });

  it('resets a forgotten password with a code', async () => {
    const { calls } = mockFetch({
      'POST /auth/password/reset/': () => ({ status: 204 }),
      'POST /auth/password/reset/confirm/': signedIn,
    });
    renderAt('/login');

    await userEvent.click(screen.getByRole('link', { name: 'Забыли пароль?' }));
    await userEvent.type(await screen.findByLabelText('Email'), 'aibek@example.com');
    await userEvent.click(screen.getByRole('button', { name: 'Получить код' }));

    await enterCode();
    await userEvent.type(screen.getByLabelText('Новый пароль'), 'An0ther-Str0ng-Pass');
    await userEvent.click(screen.getByRole('button', { name: 'Сменить пароль' }));

    expect(await screen.findByRole('heading', { name: 'dashboard-home' })).toBeInTheDocument();
    const confirm = calls.find((c) => c.url.includes('/password/reset/confirm/'))!;
    expect(confirm.body).toEqual({
      email: 'aibek@example.com',
      code: '123456',
      new_password: 'An0ther-Str0ng-Pass',
    });
  });
});
