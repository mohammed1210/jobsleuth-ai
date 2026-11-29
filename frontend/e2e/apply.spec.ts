import { expect, test } from '@playwright/test';

const authKey = 'sb-127-auth-token';
const advert = 'Records Assistant at Example Services\n\nEssential requirements\nExperience maintaining administrative records.';
const requirement = 'Experience maintaining administrative records.';
const action = 'I updated staffing records in a shared spreadsheet.';
const draft = 'I maintained staffing records in a shared spreadsheet so that colleagues could plan their shifts.';
const card = {
  id: 'synthetic-record',
  title: 'Maintaining records',
  actions: [action],
  outcome: 'Colleagues could plan their shifts.',
  tags: [], behaviours: [], skills: [], confidence: 100,
};

function syntheticSession(id: string) {
  return {
    access_token: `synthetic-${id}`,
    refresh_token: `refresh-${id}`,
    expires_at: Math.floor(Date.now() / 1000) + 3600,
    token_type: 'bearer',
    user: { id, email: `${id}@example.invalid`, aud: 'authenticated' },
  };
}

test('read advert, analyse, draft and retain edits across refresh failures and account changes', async ({ page, context }) => {
  test.setTimeout(90_000);
  await page.addInitScript(({ key, session }) => {
    if (!localStorage.getItem(key)) localStorage.setItem(key, JSON.stringify(session));
  }, { key: authKey, session: syntheticSession('candidate-a') });

  let changed = false;
  let bankDown = false;
  let draftDown = false;
  let analyses = 0;
  let drafts = 0;
  await context.route('**/*', async (route) => {
    const url = new URL(route.request().url());
    if (url.origin === 'http://127.0.0.1:3100') return route.continue();
    if (!['http://127.0.0.1:3101', 'http://127.0.0.1:3102'].includes(url.origin)) return route.abort();
    const headers = {
      'access-control-allow-origin': '*',
      'access-control-allow-headers': '*',
      'access-control-allow-methods': 'GET, POST, PATCH, OPTIONS',
    };
    const respond = (json: unknown, status = 200) => route.fulfill({ json, status, headers });
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
    const isCandidateA = route.request().headers().authorization === 'Bearer synthetic-candidate-a';
    switch (url.pathname) {
      case '/evidence':
        if (bankDown && isCandidateA) return respond({ detail: 'Synthetic outage' }, 503);
        return respond(isCandidateA
          ? [{ ...card, actions: [changed ? 'I also verified the roster.' : action] }]
          : []);
      case '/evidence/synthetic-record':
        expect(isCandidateA).toBe(true);
        expect(route.request().method()).toBe('PATCH');
        changed = true;
        return respond({ ...card, actions: ['I also verified the roster.'] });
      case '/jobs/42':
        return respond({
          id: 42, title: 'Archive Clerk', company: 'Example Archives', location: 'Bristol',
          description: 'Maintain the document register and respond to archive requests.',
        });
      case '/candidate-profile':
        return respond(null);
      case '/vacancy-intelligence':
        return respond({
          ok: true, provider: 'synthetic', eligibility: [], practical: [],
          requirements: [{ text: requirement, category: 'essential', source_text: requirement, confidence: 100, explicit_blocker: false }],
          summary: { items: 1, eligibility: 0, requirements: 1, practical: 0, low_confidence: 0 },
        });
      case '/vacancy-analysis': {
        analyses++;
        expect(isCandidateA).toBe(true);
        expect(route.request().postDataJSON().evidence_cards[0].actions).toEqual([
          changed ? 'I also verified the roster.' : action,
        ]);
        return respond({
          ok: true, analysis_provider: 'synthetic', decision: 'APPLY',
          practical_fit: { status: 'unconfirmed', issues: [] },
          requirements: [{
            requirement, category: 'essential', blocker: false, status: 'matched',
            match_strength: 'strong', confidence: 1, why: 'Record keeping', gaps: [],
            evidence: [{ id: card.id, title: card.title, strength: 'strong', score: 100, confidence: 1, why: 'Record keeping', gaps: [], supporting_facts: [], signals: {}, matched_terms: [] }],
          }],
        });
      }
      case '/application-builder':
        drafts++;
        return respond({
          ok: true, can_generate: !draftDown, provider: 'synthetic', application_type: 'statement_of_suitability',
          word_limit: 500, word_count: draftDown ? 0 : 17, draft: draftDown ? '' : draft,
          paragraphs: [], coverage: [], warnings: draftDown ? ['Insufficient evidence.'] : [],
        });
      case '/auth/v1/user':
        return respond(syntheticSession('candidate-a').user);
      default:
        return respond({}, 404);
    }
  });

  await page.goto('/apply/vacancy');
  await expect(page.getByText('1 Evidence Bank card loaded.')).toBeVisible();
  await page.getByRole('textbox', { name: 'Vacancy advert' }).fill(advert);
  await page.getByRole('button', { name: /Read (updated|this) advert/ }).click();
  await page.getByRole('button', { name: /Show my match/ }).click();
  await expect(page.getByText(/Last analysis used 1 card/)).toBeVisible();
  await page.getByRole('button', { name: /Continue to my application/ }).click();
  const build = page.getByRole('button', { name: /^Build .*draft$/ });
  await build.click();
  const editor = page.getByRole('textbox', { name: 'Application draft' });
  await expect(editor).toHaveValue(draft);
  const edited = `${draft} My own edit.`;
  await editor.fill(edited);

  const secondTab = await context.newPage();
  await secondTab.goto('/');
  await secondTab.evaluate(async () => {
    const response = await fetch('http://127.0.0.1:3101/evidence/synthetic-record', {
      method: 'PATCH',
      headers: { Authorization: 'Bearer synthetic-candidate-a', 'Content-Type': 'application/json' },
      body: JSON.stringify({ actions: ['I also verified the roster.'] }),
    });
    if (!response.ok) throw new Error('Synthetic evidence edit failed');
  });
  await page.bringToFront();
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  const reanalyse = page.getByRole('button', { name: 'Reanalyse with updated evidence' });
  await expect(reanalyse).toBeVisible();
  await expect(build).toBeDisabled();
  expect(analyses).toBe(1);
  await reanalyse.click();
  await expect(build).toBeEnabled();
  await expect(editor).toHaveValue(edited);

  draftDown = true;
  page.once('dialog', (dialog) => dialog.dismiss());
  await build.click();
  await expect(editor).toHaveValue(edited);
  expect(drafts).toBe(1);
  page.once('dialog', (dialog) => dialog.accept());
  await build.click();
  await expect(page.getByText('Insufficient evidence.').first()).toBeVisible();
  await expect(editor).toHaveValue(edited);

  bankDown = true;
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect(page.getByText(/Your Evidence Bank could not be refreshed/)).toBeVisible();
  await expect(build).toBeDisabled();
  await expect(editor).toHaveValue(edited);
  await page.goto('/apply/vacancy?job=42');
  await expect(page.getByRole('button', { name: 'Use Archive Clerk and replace saved draft' })).toBeVisible();
  await page.getByRole('button', { name: 'Keep my existing draft instead' }).click();
  await page.getByRole('button', { name: /Continue to my application/ }).click();
  await expect(editor).toHaveValue(edited);
  expect(drafts).toBe(2);

  await secondTab.evaluate(({ key, session }) => {
    localStorage.setItem(key, JSON.stringify(session));
    const channel = new BroadcastChannel(key);
    channel.postMessage({ event: 'SIGNED_IN', session });
    channel.close();
  }, { key: authKey, session: syntheticSession('candidate-b') });
  await expect(page.getByText('0 Evidence Bank cards loaded.')).toBeVisible();
  await page.getByText('View or edit the imported advert (optional)').click();
  await expect(page.getByRole('textbox', { name: 'Imported vacancy advert' })).toHaveValue(/Archive Clerk/);
  await expect(page.getByText(/Last analysis used/)).toHaveCount(0);
  await expect(editor).toHaveCount(0);
});

test('signed-out visitors see sign-in without loading account evidence', async ({ page }) => {
  await page.goto('/apply/vacancy');
  await expect(page.getByRole('heading', { name: 'Sign in to analyse a vacancy' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Evidence Bank status' })).toHaveCount(0);
});
