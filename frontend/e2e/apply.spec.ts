import { expect, test } from '@playwright/test';

const authKey = 'sb-127-auth-token';
const advert = 'Records Assistant at Example Services\n\nEssential requirements\nExperience maintaining administrative records.';
const supportingAdvert = advert + '\n\nHow to apply\nSubmit a supporting statement of up to 120 words.';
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

function deferred() {
  let release!: () => void;
  const promise = new Promise<void>((resolve) => { release = resolve; });
  return { promise, release };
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
  let cvUploaded = false;
  let holdDraft: ReturnType<typeof deferred> | null = null;
  let holdEvidence: ReturnType<typeof deferred> | null = null;
  let holdAnalysis: ReturnType<typeof deferred> | null = null;
  const cv = {
    user_id: 'candidate-a', source_filename: 'synthetic-cv.txt', summary: 'Updated synthetic CV',
    skills: ['Record keeping'], experience: [], qualifications: [], extraction_provider: 'synthetic',
  };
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
      case '/evidence': {
        const response = isCandidateA ? [{ ...card, actions: [changed ? 'I also verified the roster.' : action] }] : [];
        if (holdEvidence && isCandidateA) {
          const pending = holdEvidence;
          holdEvidence = null;
          await pending.promise;
        }
        if (bankDown && isCandidateA) return respond({ detail: 'Synthetic outage' }, 503);
        return respond(response);
      }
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
        return respond(isCandidateA && cvUploaded ? cv : null);
      case '/candidate-profile/cv-upload':
        expect(isCandidateA).toBe(true);
        expect(route.request().postData()).toContain('synthetic-cv.txt');
        cvUploaded = true;
        return respond(cv);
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
        expect(route.request().postDataJSON().candidate_profile?.summary ?? null).toBe(cvUploaded ? cv.summary : null);
        const pending = holdAnalysis;
        if (pending) {
          holdAnalysis = null;
          await pending.promise;
        }
        return respond({
          ok: true, analysis_provider: 'synthetic', decision: 'APPLY',
          decision_reasons: pending ? ['Obsolete analysis result'] : [],
          practical_fit: { status: 'unconfirmed', issues: [] },
          requirements: [{
            requirement, category: 'essential', blocker: false, status: 'matched',
            match_strength: 'strong', confidence: 1, why: 'Record keeping', gaps: [],
            evidence: [{ id: card.id, title: card.title, strength: 'strong', score: 100, confidence: 1, why: 'Record keeping', gaps: [], supporting_facts: [], signals: {}, matched_terms: [] }],
          }],
        });
      }
      case '/application-builder': {
        const payload = route.request().postDataJSON();
        expect(payload.application_type).toBe('statement_of_suitability');
        expect(payload.word_limit).toBe(120);
        drafts++;
        const pending = holdDraft;
        if (pending) {
          holdDraft = null;
          await pending.promise;
        }
        return respond({
          ok: true, can_generate: !draftDown,
          provider: draftDown ? 'synthetic-failure' : 'deterministic-grounded-v2',
          application_type: 'statement_of_suitability',
          word_limit: 120, word_count: draftDown ? 0 : 17,
          draft: draftDown ? '' : pending ? 'Obsolete generation response' : draft,
          paragraphs: [],
          coverage: [{
            requirement: draftDown ? 'Failed attempt audit' : requirement,
            category: 'essential', status: draftDown ? 'not-used' : 'covered', match_strength: 'strong', evidence_ids: [card.id],
          }],
          warnings: draftDown ? ['Insufficient evidence.'] : ['Synthetic fallback limitation.'],
        });
      }
      case '/auth/v1/user':
        return respond(syntheticSession('candidate-a').user);
      default:
        return respond({}, 404);
    }
  });

  await page.goto('/apply/vacancy');
  await expect(page.getByText('1 Evidence Bank card loaded.')).toBeVisible();
  await page.getByRole('textbox', { name: 'Vacancy advert' }).fill(supportingAdvert);
  await page.getByRole('button', { name: /Read (updated|this) advert/ }).click();
  await page.getByRole('button', { name: /Show my match/ }).click();
  await expect(page.getByText(/Last analysis used 1 card/)).toBeVisible();
  await page.getByRole('button', { name: /Continue to my application/ }).click();
  await page.getByText('Draft settings', { exact: false }).first().click();
  const cap = page.getByRole('textbox', { name: 'Word limit' });
  await expect(cap).toHaveValue('120');
  await cap.fill('999');
  await cap.press('Tab');
  await expect(cap).toHaveValue('120');
  const build = page.getByRole('button', { name: /^Build .*draft$/ });
  await build.click();
  const editor = page.getByRole('textbox', { name: 'Application draft' });
  await expect(editor).toHaveValue(draft);
  const edited = `${draft} My own edit.`;
  await editor.fill(edited);

  const pendingDraft = deferred();
  holdDraft = pendingDraft;
  page.once('dialog', (dialog) => dialog.accept());
  await build.click();
  await expect.poll(() => drafts).toBe(2);

  const secondTab = await context.newPage();
  await secondTab.goto('/apply');
  await expect(secondTab.getByRole('button', { name: 'Upload CV' })).toBeVisible();
  await secondTab.locator('input[type=file][accept*=".docx"]').first().setInputFiles({
    name: 'synthetic-cv.txt', mimeType: 'text/plain', buffer: Buffer.from('Synthetic record-keeping CV'),
  });
  await expect(secondTab.getByRole('button', { name: 'Replace CV' })).toBeVisible();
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
  const oldDraftResponse = page.waitForResponse('**/application-builder');
  pendingDraft.release();
  await oldDraftResponse;
  await expect(editor).toHaveValue(edited);

  draftDown = true;
  page.once('dialog', (dialog) => dialog.dismiss());
  await build.click();
  await expect(editor).toHaveValue(edited);
  expect(drafts).toBe(2);
  page.once('dialog', (dialog) => dialog.accept());
  await build.click();
  await expect(page.getByText('Insufficient evidence.').first()).toBeVisible();
  await expect(editor).toHaveValue(edited);
  await page.getByText('Draft checks', { exact: true }).click();
  await expect(page.getByText('Your edits have not been checked against this audit.')).toBeVisible();
  await expect(page.getByText('Failed attempt audit')).toHaveCount(0);
  await expect(page.getByText('Synthetic fallback limitation.')).toBeVisible();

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
  await expect(page.getByText('Evidence excerpt — manual tailoring required.')).toBeVisible();
  await expect(page.getByText('Synthetic fallback limitation.')).toBeVisible();
  expect(drafts).toBe(3);

  bankDown = false;
  // Launch analysis with one snapshot, then refresh before its response arrives.
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect(build).toBeEnabled();
  await page.getByRole('button', { name: /Back to my match/ }).click();
  await page.getByRole('button', { name: /Review requirements/ }).click();
  const pendingAnalysis = deferred();
  holdAnalysis = pendingAnalysis;
  await page.getByRole('button', { name: /Show my match/ }).click();
  await expect.poll(() => analyses).toBe(3);
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect(page.getByRole('button', { name: /Show my match/ })).toBeEnabled();
  const oldAnalysisResponse = page.waitForResponse('**/vacancy-analysis');
  pendingAnalysis.release();
  await oldAnalysisResponse;
  await expect(page.getByText('Obsolete analysis result')).toHaveCount(0);
  await expect(page.getByRole('button', { name: /Show my match/ })).toBeVisible();

  // An advert edit also revokes the analysis request before the response.
  const advertAnalysis = deferred();
  holdAnalysis = advertAnalysis;
  await page.getByRole('button', { name: /Show my match/ }).click();
  await expect.poll(() => analyses).toBe(4);
  await page.getByRole('button', { name: /Your job Load the advert/ }).click();
  await page.getByRole('textbox', { name: 'Vacancy advert', exact: true }).fill(`${advert} Work is based in York.`);
  const advertResponse = page.waitForResponse('**/vacancy-analysis');
  advertAnalysis.release();
  await advertResponse;
  await expect(page.getByRole('button', { name: 'Read updated advert' })).toBeVisible();
  await expect(page.getByText('Obsolete analysis result')).toHaveCount(0);

  const pendingEvidence = deferred();
  holdEvidence = pendingEvidence;
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  await expect.poll(() => holdEvidence).toBe(null);
  await secondTab.evaluate(({ key, session }) => {
    localStorage.setItem(key, JSON.stringify(session));
    const channel = new BroadcastChannel(key);
    channel.postMessage({ event: 'SIGNED_IN', session });
    channel.close();
  }, { key: authKey, session: syntheticSession('candidate-b') });
  await expect(page.getByText('0 Evidence Bank cards loaded.')).toBeVisible();
  const oldEvidenceResponse = page.waitForResponse('**/evidence');
  pendingEvidence.release();
  await oldEvidenceResponse;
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

test('complete multipart applications and recover drafts only in their original context', async ({ page, context }) => {
  test.setTimeout(90_000);
  await page.addInitScript(({ key, session }) => {
    if (!localStorage.getItem(key)) localStorage.setItem(key, JSON.stringify(session));
  }, { key: authKey, session: syntheticSession('candidate-a') });

  const behaviourCard = { ...card, id: 'decisions', behaviours: ['Making Effective Decisions'],
    actions: ['I compared two case records and asked the duty officer to confirm the handover.'],
    outcome: 'The duty officer agreed to correct the record.' };
  const paceCard = { ...card, id: 'pace', behaviours: ['Delivering at Pace'],
    actions: ['I prioritised urgent casework and checked the bundle before the handover.'],
    outcome: 'The checked bundle was submitted before the deadline.' };
  const multipartAdvert = [
    advert, '', 'Application process', 'Submit a supporting statement of up to 250 words and a cover letter.',
    'Submit a cover letter (maximum 180 words).',
    'Behaviour: Making Effective Decisions (maximum 250 words)',
    'Behaviour: Delivering at Pace (maximum 200 words)',
    'Behaviour: Managing a Quality Service (maximum 80 words)',
  ].join('\n');
  const letter = [
    'I am applying for the Records Assistant role at Example Services.',
    'I updated staffing records in a shared spreadsheet so colleagues could plan shifts. I would bring that care to maintaining your records.',
    'Thank you for considering my application.',
  ].join('\n\n');
  let heldCover: ReturnType<typeof deferred> | null = null;
  let draftCalls = 0;
  await context.route('**/*', async (route) => {
    const url = new URL(route.request().url());
    if (url.origin === 'http://127.0.0.1:3100') return route.continue();
    if (!['http://127.0.0.1:3101', 'http://127.0.0.1:3102'].includes(url.origin)) return route.abort();
    const headers = {
      'access-control-allow-origin': '*', 'access-control-allow-headers': '*',
      'access-control-allow-methods': 'GET, POST, OPTIONS',
    };
    const respond = (json: unknown, status = 200) => route.fulfill({ json, status, headers });
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
    switch (url.pathname) {
      case '/evidence': return respond([card, behaviourCard, paceCard]);
      case '/candidate-profile': return respond(null);
      case '/auth/v1/user': return respond(syntheticSession('candidate-a').user);
      case '/vacancy-intelligence': return respond({
        ok: true, provider: 'synthetic', eligibility: [], practical: [],
        requirements: [{ text: requirement, category: 'essential', source_text: requirement, confidence: 100, explicit_blocker: false }],
        summary: { items: 1, eligibility: 0, requirements: 1, practical: 0, low_confidence: 0 },
      });
      case '/vacancy-analysis': return respond({
        ok: true, analysis_provider: 'synthetic', decision: 'APPLY',
        practical_fit: { status: 'unconfirmed', issues: [] },
        requirements: [{
          requirement, category: 'essential', blocker: false, status: 'matched',
          match_strength: 'strong', confidence: 1, why: 'Record keeping', gaps: [],
          evidence: [{ id: card.id, title: card.title, strength: 'strong', score: 100, confidence: 1,
            why: 'Record keeping', gaps: [], supporting_facts: [], signals: {}, matched_terms: [] }],
        }],
      });
      case '/application-builder': {
        draftCalls++;
        const body = route.request().postDataJSON();
        const selected = body.evidence_cards[0];
        expect(body.evidence_cards).toHaveLength(1);
        const pending = heldCover;
        if (pending) {
          heldCover = null;
          expect(body.application_type).toBe('cover_letter');
          await pending.promise;
        }
        if (body.application_type === 'criteria_response') {
          expect(body.word_limit).toBe(selected.id === 'decisions' ? 250 : 200);
          expect(body.requirements[0].text).toBe(`Civil Service behaviour: ${selected.behaviours[0]}`);
        }
        if (body.application_type === 'statement_of_suitability') expect(body.word_limit).toBe(250);
        if (body.application_type === 'cover_letter') expect(body.word_limit).toBe(180);
        const prose = pending ? 'Late cover letter'
          : body.application_type === 'cover_letter' ? letter
          : selected.id === 'synthetic-record' ? draft : `${selected.actions[0]} ${selected.outcome}`;
        return respond({
          ok: true, can_generate: true, provider: 'openai-grounded-v1', fallback_reason: null,
          application_type: body.application_type, word_limit: body.word_limit,
          word_count: prose.split(/\s+/).length, draft: prose,
          paragraphs: [], coverage: [], warnings: [],
        });
      }
      default: return respond({}, 404);
    }
  });

  await page.goto('/apply/vacancy');
  await expect(page.getByText('3 Evidence Bank cards loaded.')).toBeVisible();
  await page.getByRole('textbox', { name: 'Vacancy advert' }).fill(multipartAdvert);
  await page.getByRole('button', { name: /Read (updated|this) advert/ }).click();
  await page.getByRole('button', { name: /Show my match/ }).click();
  await page.getByRole('button', { name: /Continue to my application/ }).click();

  const part = page.getByRole('combobox', { name: 'Application component' });
  const build = page.getByRole('button', { name: /^Build .*draft$/ });
  const editor = page.getByRole('textbox', { name: 'Application draft' });
  const originalByPart = new Map([
    ['main-statement', draft],
    ['cover-letter', letter],
    ['behaviour-making-effective-decisions', `${behaviourCard.actions[0]} ${behaviourCard.outcome}`],
    ['behaviour-delivering-at-pace', `${paceCard.actions[0]} ${paceCard.outcome}`],
  ]);
  for (const [key, original] of originalByPart) {
    await part.selectOption(key);
    await expect(editor).toHaveCount(0);
    await build.click();
    await expect(editor).toHaveValue(original);
    await editor.fill(`${original}\nEdited ${key}.`);
  }

  await part.selectOption('cover-letter');
  const lateCover = deferred();
  heldCover = lateCover;
  page.once('dialog', (dialog) => dialog.accept());
  await build.click();
  await expect.poll(() => draftCalls).toBe(5);
  await part.selectOption('main-statement');
  const lateResponse = page.waitForResponse('**/application-builder');
  lateCover.release();
  await lateResponse;
  await expect(editor).toHaveValue(`${draft}\nEdited main-statement.`);

  await page.reload();
  await page.getByRole('button', { name: /Continue to my application/ }).click();
  for (const [key, original] of originalByPart) {
    await part.selectOption(key);
    await expect(editor).toHaveValue(`${original}\nEdited ${key}.`);
  }
  expect(draftCalls).toBe(5);
  await part.selectOption('behaviour-managing-a-quality-service');
  await expect(page.getByText(/The employer allows 80 words for this document/)).toBeVisible();
  await expect(build).toBeDisabled();
  expect(draftCalls).toBe(5);

  // Keep the same document types and evidence while replacing the advert.
  await page.getByRole('button', { name: /Your job Load the advert/ }).click();
  await page.getByRole('textbox', { name: 'Vacancy advert', exact: true }).fill(
    multipartAdvert.replace('Records Assistant at Example Services', 'Casework Assistant at Other Example Services'),
  );
  await page.getByRole('button', { name: 'Read updated advert' }).click();
  await page.getByRole('button', { name: /Show my match/ }).click();
  await page.getByRole('button', { name: /Continue to my application/ }).click();
  await part.selectOption('main-statement');
  await expect(editor).toHaveCount(0);
  await expect(page.getByText('Draft checks', { exact: true })).toHaveCount(0);
  await page.getByText('Drafts from a different or unverified vacancy context').click();
  await expect(page.getByRole('textbox').filter({ visible: true })).toHaveCount(4);
  await expect(page.getByRole('textbox').filter({ visible: true }).first()).toHaveValue(
    `${draft}\nEdited main-statement.`,
  );
  await build.click();
  await expect(editor).toHaveValue(draft);
  await expect.poll(() => draftCalls).toBe(6);
});
