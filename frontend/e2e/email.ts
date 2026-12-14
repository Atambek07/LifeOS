import { expect, type Page } from '@playwright/test';

/** Mailpit catches the stack's outgoing mail in dev and CI (infra/compose/docker-compose.yml). */
const MAILPIT = process.env.E2E_MAILPIT_URL ?? 'http://localhost:27344';

/** The newest six-digit code emailed to `email`. */
export async function emailedCode(page: Page, email: string): Promise<string> {
  let code = '';
  await expect
    .poll(
      async () => {
        const search = await page.request.get(
          `${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:${email}`)}`,
        );
        const { messages } = (await search.json()) as { messages?: { ID: string }[] };
        if (!messages?.length) return '';
        const message = await page.request.get(`${MAILPIT}/api/v1/message/${messages[0]!.ID}`);
        const { Text } = (await message.json()) as { Text: string };
        code = /\b(\d{6})\b/.exec(Text)?.[1] ?? '';
        return code;
      },
      { timeout: 15_000 },
    )
    .not.toBe('');
  return code;
}

/** Second step of sign-up: type the emailed code. */
export async function confirmEmail(page: Page, email: string): Promise<void> {
  await page.getByLabel('Код из письма').fill(await emailedCode(page, email));
  await page.getByRole('button', { name: 'Подтвердить' }).click();
}
