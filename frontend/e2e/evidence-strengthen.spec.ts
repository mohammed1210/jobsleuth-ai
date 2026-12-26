import { expect, test } from '@playwright/test';

test('strengthens a linked saved example in place and retains edits on a failed save', async ({ page, context }) => {
  const card = {
    id: 'matched-card', title: 'Covering a depot supervisor',
    situation: 'The depot supervisor was absent.', task: 'I allocated the daily work.',
    actions: ['I reviewed staffing and allocated shifts.'], outcome: '', reflection: '',
    authority_context: 'Final approval remained with the manager.',
    confidence: 70, skills: [], behaviours: [], tags: [],
  };
  await page.addInitScript(() => {
    const key = 'sb-127-auth-token';
    if (!localStorage.getItem(key)) localStorage.setItem(key, JSON.stringify({
      access_token: 'synthetic-token', refresh_token: 'synthetic-refresh',
      expires_at: Math.floor(Date.now() / 1000) + 3600, token_type: 'bearer',
      user: { id: 'candidate-a', email: 'candidate-a@example.invalid' },
    }));
    if (location.pathname === '/apply' && !sessionStorage.getItem('test-target-initialised')) {
      sessionStorage.setItem('test-target-initialised', 'yes');
      sessionStorage.setItem('jobsleuth.evidence.target.v1', JSON.stringify({
        userId: 'candidate-a', requirement: 'Experience leading compliance services',
        category: 'essential', matchStrength: 'partial',
        gaps: ['No measurable outcomes provided', 'Temporary role limits authority'],
        evidenceIds: ['matched-card', 'unavailable-card'], returnTo: '/apply/vacancy',
      }));
    }
  });
  let attempts = 0;
  let creates = 0;
  const outcome = 'The shift team finished the checks before handover.';
  await context.route('**/*', async (route) => {
    const url = new URL(route.request().url());
    if (url.origin === 'http://127.0.0.1:3100') return route.continue();
    if (url.origin !== 'http://127.0.0.1:3101') return route.abort();
    const headers = {
      'access-control-allow-origin': '*', 'access-control-allow-headers': '*',
      'access-control-allow-methods': 'GET, POST, PATCH, OPTIONS',
    };
    const respond = (json: unknown, status = 200) => route.fulfill({ json, status, headers });
    const method = route.request().method();
    if (method === 'OPTIONS') return route.fulfill({ status: 204, headers });
    if (url.pathname === '/candidate-profile') return respond(null);
    if (url.pathname === '/evidence' && method === 'GET') return respond([card]);
    if (url.pathname === '/evidence' && method === 'POST') { creates++; return respond({}, 400); }
    if (url.pathname === '/evidence/matched-card' && method === 'PATCH') {
      attempts++;
      const payload = route.request().postDataJSON();
      expect(payload.actions).toEqual(card.actions);
      expect(payload.authority_context).toBe(card.authority_context);
      expect(payload.outcome).toBe(outcome);
      return attempts === 1 ? respond({ detail: 'Synthetic save unavailable' }, 503)
        : respond({ ...card, ...payload });
    }
    return respond({}, 404);
  });

  await page.goto('/apply');
  const strengthen = page.getByRole('button', { name: 'Strengthen: Covering a depot supervisor' });
  await expect(strengthen).toBeVisible();
  await expect(page.getByText('Only include numbers if you know them.', { exact: false })).toBeVisible();
  await expect(page.getByText('A temporary role is valid experience', { exact: false })).toBeVisible();
  await expect(page.locator('textarea[name=actions]')).toHaveCount(0);
  await strengthen.click();
  await expect(page.locator('textarea[name=actions]')).toHaveValue(card.actions[0]);
  await page.locator('textarea[name=outcome]').fill(outcome);
  await page.getByRole('button', { name: 'Save evidence' }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'Synthetic save unavailable' })).toBeVisible();
  await expect(page.locator('textarea[name=outcome]')).toHaveValue(outcome);
  await page.getByRole('button', { name: 'Save evidence' }).click();
  await expect(page).toHaveURL(/\/apply\/vacancy$/);
  expect(attempts).toBe(2);
  expect(creates).toBe(0);
  expect(await page.evaluate(() => sessionStorage.getItem('jobsleuth.evidence.target.v1'))).toBeNull();
});
