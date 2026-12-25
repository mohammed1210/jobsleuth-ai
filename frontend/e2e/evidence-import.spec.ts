import { expect, test } from '@playwright/test';

const action = 'I checked dispatch records, corrected an error, and notified the team.';
const otherTopics = ['rotas', 'training', 'enquiries', 'stock', 'invoices', 'rooms', 'travel', 'surveys'];
const suggestions = Array.from({ length: 9 }, (_, index) => ({
  title: 'Imported example ' + (index + 1),
  situation: index ? 'The office needed help with ' + otherTopics[index - 1] + '.' : 'The depot was preparing its handover log.',
  task: index ? '' : 'I was responsible for checking dispatch records.',
  actions: index ? ['I updated ' + otherTopics[index - 1] + '.'] : [action, 'I reconciled the record before handover.'],
  outcome: '',
  source_excerpt: action,
  reflection: '', skills: [], behaviours: [], tags: [], confidence: 55,
}));

for (const viewport of [{ width: 1440, height: 960 }, { width: 390, height: 844 }]) {
  test('completes an imported example at ' + viewport.width + 'px', async ({ page, context }) => {
    await page.setViewportSize(viewport);
    await page.addInitScript(() => {
      const key = 'sb-127-auth-token';
      if (!localStorage.getItem(key)) localStorage.setItem(key, JSON.stringify({
        access_token: 'synthetic-token', refresh_token: 'synthetic-refresh',
        expires_at: Math.floor(Date.now() / 1000) + 3600,
        token_type: 'bearer', user: { id: 'candidate-a', email: 'candidate-a@example.invalid' },
      }));
    });
    const saved: Array<Record<string, unknown>> = [];
    let attempts = 0;
    await context.route('**/*', async (route) => {
      const url = new URL(route.request().url());
      if (url.origin === 'http://127.0.0.1:3100') return route.continue();
      if (url.origin !== 'http://127.0.0.1:3101') return route.abort();
      const headers = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*',
        'access-control-allow-methods': 'GET, POST, OPTIONS' };
      const respond = (json: unknown, status = 200) => route.fulfill({ json, status, headers });
      const method = route.request().method();
      if (method === 'OPTIONS') return route.fulfill({ status: 204, headers });
      if (url.pathname === '/candidate-profile') return respond(null);
      if (url.pathname === '/evidence/import') {
        expect(route.request().postData()).toContain('synthetic.txt');
        return respond({ source_filename: 'synthetic.txt', extraction_provider: 'synthetic', drafts: suggestions });
      }
      if (url.pathname === '/evidence' && method === 'GET') return respond(saved);
      if (url.pathname === '/evidence' && method === 'POST') {
        attempts++;
        if (attempts === 1) return respond({ detail: 'Synthetic save unavailable' }, 503);
        const record = { ...route.request().postDataJSON(), id: 'evidence-1' };
        saved.push(record);
        return respond(record, 201);
      }
      return respond({}, 404);
    });

    await page.goto('/apply');
    await page.locator('input[type=file][accept*=".txt"]').last().setInputFiles({
      name: 'synthetic.txt', mimeType: 'text/plain', buffer: Buffer.from(action),
    });
    await page.getByRole('button', { name: 'Find my examples' }).click();
    const complete = page.getByRole('button', { name: 'Complete & save' }).first();
    await complete.click();
    const heading = page.getByRole('heading', { name: suggestions[0].title, level: 2 });
    await expect(heading).toBeFocused();
    await expect(heading).toBeInViewport();
    expect(attempts).toBe(0);
    await expect(page.getByText('What changed after your actions?', { exact: false })).toBeVisible();
    await page.getByRole('button', { name: 'Cancel', exact: true }).click();
    await expect(complete).toBeFocused();
    await complete.click();
    await expect(page.locator('textarea[name=actions]')).toHaveValue(suggestions[0].actions.join('\n'));
    await page.locator('textarea[name=outcome]').fill('The team used the corrected handover log.');
    await page.getByRole('button', { name: 'Save evidence' }).click();
    await expect(page.getByRole('alert').filter({ hasText: 'Synthetic save unavailable' })).toContainText('Your edits are still here');
    await expect(page.locator('textarea[name=outcome]')).toHaveValue('The team used the corrected handover log.');
    await page.getByRole('button', { name: 'Save evidence' }).click();
    await expect(page.getByText('Evidence saved.', { exact: false })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Complete & save' })).toHaveCount(8);
    expect(saved[0].actions).toEqual(suggestions[0].actions);
    await page.reload();
    await expect(page.getByText('The team used the corrected handover log.')).toBeVisible();
  });
}
