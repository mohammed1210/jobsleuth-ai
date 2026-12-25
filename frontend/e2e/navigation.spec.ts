import { expect, test } from '@playwright/test';

const destinations = [
  ['Apply', '/apply/vacancy'],
  ['Evidence', '/apply'],
  ['Jobs', '/jobs'],
  ['Saved', '/saved'],
  ['Pricing', '/pricing'],
  ['Account', '/account'],
] as const;

for (const width of [390, 393, 1440]) {
  test.describe(`navigation at ${width}px`, () => {
    test.use({ viewport: { width, height: 852 }, hasTouch: width < 1024 });

    for (const signedIn of [false, true]) {
      test(`shows the existing destinations when ${signedIn ? 'signed in' : 'signed out'}`, async ({ page }) => {
        if (signedIn) {
          await page.addInitScript(() => localStorage.setItem('sb-127-auth-token', JSON.stringify({
            access_token: 'synthetic-navigation', refresh_token: 'synthetic-refresh',
            expires_at: Math.floor(Date.now() / 1000) + 3600, token_type: 'bearer',
            user: { id: 'synthetic-navigation', email: 'nav@example.invalid', aud: 'authenticated' },
          })));
        }
        await page.goto('/');
        const header = page.getByRole('navigation', { name: 'Main navigation' });
        await expect(header.getByRole(signedIn ? 'button' : 'link', { name: signedIn ? 'Sign out' : 'Sign in', exact: true })).toBeVisible();
        const menu = header.locator('summary');
        if (width < 1024) {
          if (signedIn) {
            await menu.tap();
          } else {
            await menu.focus();
            await page.keyboard.press('Enter');
          }
        } else {
          await expect(menu).toBeHidden();
        }
        for (const [label, path] of destinations) {
          const link = header.getByRole('link', { name: label, exact: true });
          await expect(link).toBeVisible();
          await expect(link).toHaveAttribute('href', path);
        }
        const evidence = header.getByRole('link', { name: 'Evidence', exact: true });
        if (width < 1024) {
          await evidence.focus();
          await page.keyboard.press('Escape');
          await expect(menu).toBeFocused();
          await expect(evidence).toBeHidden();
          await menu.tap();
          await evidence.tap();
        } else {
          await evidence.click();
        }
        await expect(page).toHaveURL(/\/apply$/);
        if (width < 1024) await expect(evidence).toBeHidden();
      });
    }
  });
}

for (const width of [390, 393, 1440]) {
  test.describe(`homepage controls at ${width}px`, () => {
    test.use({ viewport: { width, height: 852 }, hasTouch: width < 1024 });

    test('opens jobs and pricing with real pointer input', async ({ page }) => {
      await page.route('http://127.0.0.1:3101/jobs?**', (route) => route.fulfill({
        json: { jobs: [], total: 0, page: 1, per_page: 20 },
        headers: { 'Access-Control-Allow-Origin': 'http://127.0.0.1:3100' },
      }));
      for (const [name, path] of [['Browse All Jobs', '/jobs'], ['View Pricing', '/pricing']]) {
        await page.goto('/');
        const link = page.getByRole('link', { name, exact: true });
        if (width < 1024) await link.tap({ timeout: 7000 });
        else await link.click({ timeout: 7000 });
        await expect(page).toHaveURL(new RegExp(`${path}$`));
      }
    });
  });
}
