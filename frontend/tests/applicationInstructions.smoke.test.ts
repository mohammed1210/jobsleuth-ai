import test from 'node:test';
import assert from 'node:assert/strict';

import { detectApplicationInstructions } from '../lib/applicationInstructions';

test('Greenhouse-style optional cover letter stays draftable but is not required', () => {
  const vacancy = `
Customer Success Manager
London

The Company You'll Join
Carta is the connected platform for private capital.

About You
- 5+ years of experience in Customer Success or Account Management.

* indicates a required field
Resume/CV*
Cover Letter
Submit application
`;

  const result = detectApplicationInstructions(vacancy);

  assert.equal(result.roleTitle, 'Customer Success Manager');
  assert.equal(result.organisation, 'Carta');
  assert.equal(result.applicationType, 'cover_letter');
  assert.equal(result.applicationTypeLabel, 'Cover letter (optional)');
  assert.ok(result.applicationParts.some((part) => part.kind === 'cover_letter'));
  assert.ok(result.requiredDocuments.includes('CV'));
  assert.ok(!result.requiredDocuments.includes('Cover Letter'));
});

test('explicitly requested cover letter remains required', () => {
  const vacancy = `
Operations Manager
Example Security Ltd

To apply, please submit your CV and cover letter.
`;

  const result = detectApplicationInstructions(vacancy);

  assert.equal(result.applicationType, 'cover_letter');
  assert.equal(result.applicationTypeLabel, 'Cover letter');
  assert.ok(result.requiredDocuments.includes('CV'));
  assert.ok(result.requiredDocuments.includes('Cover Letter'));
});


test('descriptive role sentence cannot override a valid employer fallback', () => {
  const vacancy = `
Operations Manager
Example Security Ltd

The role is a permanent position supporting regional operations.
`;

  const result = detectApplicationInstructions(vacancy);

  assert.equal(result.roleTitle, 'Operations Manager');
  assert.equal(result.organisation, 'Example Security Ltd');
});


test('generic company heading does not block the real employer fallback', () => {
  const vacancy = `
Operations Manager
The Company
Example Security Ltd

About the role
We support regional operations.
`;

  const result = detectApplicationInstructions(vacancy);

  assert.equal(result.roleTitle, 'Operations Manager');
  assert.equal(result.organisation, 'Example Security Ltd');
});


test('DfE-style employer excerpt without application instructions labels 500 words as a draft default', () => {
  const text = `Job title
Head of School
Employer
Example Primary Academy
Salary: £68,000–£77,000
Applications close: 10 December
About You
• Qualified Teacher Status
• Leadership experience within a primary school setting
`;
  const result = detectApplicationInstructions(text);
  assert.equal(result.wordLimit, null);
  assert.equal(result.wordLimitConfirmed, false);
  assert.equal(result.applicationFormatConfirmed, false);
  assert.deepEqual(result.requiredDocuments, []);
});

test('explicit employer requirements are distinguished from generic statements', () => {
  const result = detectApplicationInstructions(
    'Operations Manager\nPlease submit your CV and a personal statement. Maximum 750 words.'
  );
  assert.equal(result.applicationFormatConfirmed, true);
  assert.equal(result.wordLimitConfirmed, true);
  assert.equal(result.wordLimit, 750);
  assert.ok(result.requiredDocuments.includes('Personal Statement'));
});

test('passing mention of personal statements cannot imply employer has requested one', () => {
  const result = detectApplicationInstructions(
    'We help staff with personal statement coaching during their professional development. No application guidance is provided.'
  );
  assert.equal(result.applicationFormatConfirmed, false);
  assert.ok(!result.requiredDocuments.includes('Personal Statement'));
});

test('optional cover letter field is known optional, not an employer requirement', () => {
  const result = detectApplicationInstructions(
    'Role\n* indicates a required field\nResume/CV*\nCover Letter\nSubmit application'
  );
  assert.equal(result.applicationFormatConfirmed, true);
  assert.ok(!result.requiredDocuments.includes('Cover Letter'));
});

test('explicitly negated document instructions are not required documents', () => {
  const result = detectApplicationInstructions('Do not submit a cover letter. Please send a CV only.');
  assert.ok(!result.requiredDocuments.includes('Cover Letter'));
});


test('starred ATS cover letter and statement fields are required without action verbs', () => {
  const required = detectApplicationInstructions(`Office Administrator
* indicates a required field
Resume/CV*
Cover Letter*
Personal Statement*
Submit application`);
  assert.equal(required.applicationFormatConfirmed, true);
  assert.ok(required.requiredDocuments.includes('Cover Letter'));
  assert.ok(required.requiredDocuments.includes('Personal Statement'));
  assert.ok(required.requiredDocuments.includes('CV'));
});

test('unstarred ATS document field stays optional alongside starred CV', () => {
  const optional = detectApplicationInstructions(`Operations Coordinator
* indicates a required field
Resume/CV*
Personal Statement
Submit application`);
  assert.equal(optional.applicationFormatConfirmed, true);
  assert.ok(!optional.requiredDocuments.includes('Personal Statement'));
});

for (const [role, limit] of [['Dispatch Records Assistant', 120], ['Primary Teacher', 250]] as const) {
  test('confirms the supporting statement format and its employer maximum for ' + role, () => {
    const result = detectApplicationInstructions(role + '\nHow to apply\nSubmit a supporting statement of up to ' + limit + ' words.');
    assert.equal(result.applicationType, 'statement_of_suitability');
    assert.equal(result.applicationTypeLabel, 'Supporting statement');
    assert.equal(result.applicationFormatConfirmed, true);
    assert.equal(result.wordLimitConfirmed, true);
    assert.equal(result.wordLimit, limit);
    assert.equal(result.applicationParts[0].wordLimit, limit);
    assert.ok(result.requiredDocuments.includes('Supporting Statement'));
  });
}

test('incidental and explicitly negated supporting statements keep an unconfirmed default', () => {
  for (const text of [
    'You will help clients write a supporting statement of up to 250 words.',
    'Our supporting statement of up to 250 words explains the policy.',
    'Do not submit a supporting statement of up to 250 words. Please send a CV only.',
    'You may submit a supporting statement of up to 250 words if you wish.',
  ]) {
    const result = detectApplicationInstructions(text);
    assert.equal(result.applicationFormatConfirmed, false, text);
    assert.equal(result.wordLimit, null, text);
    assert.ok(!result.requiredDocuments.includes('Supporting Statement'), text);
  }
});

test('separates statement, cover letter and behaviour word limits', () => {
  const result = detectApplicationInstructions(
    'Submit a supporting statement of up to 120 words and a cover letter (maximum 250 words).\n'
    + 'Behaviour: Making Effective Decisions (maximum 300 words)',
  );
  assert.deepEqual(result.applicationParts.map((part) => [part.kind, part.wordLimit]), [
    ['statement', 120], ['cover_letter', 250], ['behaviour', 300],
  ]);
});

test('keeps defaults for unspecified or conflicting statement limits', () => {
  for (const text of [
    'Submit a supporting statement.\nBehaviour: Making Effective Decisions (maximum 250 words)',
    'Submit a supporting statement of up to 120 words. Submit a supporting statement of up to 250 words.',
    'Submit a supporting statement and a cover letter.\nMaximum 250 words.',
    'Submit a supporting statement of up to 120 words. Maximum 250 words.',
    'Submit a supporting statement. An example supporting statement of up to 250 words is available on our website.',
    'Do not submit a supporting statement of up to 250 words. Submit a supporting statement for a revised vacancy.',
    'Submit a supporting statement.\nBehaviours\nDelivering at Pace\nWord limit: 250',
    'Submit a supporting statement.\nCV\nWord limit: 250',
    'Submit a supporting statement and a CV.\nWord limit: 250',
  ]) {
    const result = detectApplicationInstructions(text);
    assert.equal(result.applicationFormatConfirmed, true, text);
    assert.equal(result.wordLimitConfirmed, false, text);
    assert.equal(result.applicationParts[0].wordLimit, null, text);
  }
});

test('an unstarred supporting statement field is optional', () => {
  const result = detectApplicationInstructions(
    'Primary Teacher\n* indicates a required field\nCV*\nSupporting Statement\nSubmit application',
  );
  assert.equal(result.applicationFormatConfirmed, true);
  assert.equal(result.applicationTypeLabel, 'Supporting statement (optional)');
  assert.ok(!result.requiredDocuments.includes('Supporting Statement'));
});

test('a prohibited supporting statement does not override a requested statement of suitability', () => {
  const result = detectApplicationInstructions(
    'Do not submit a supporting statement of up to 120 words. Submit a statement of suitability of up to 250 words.',
  );
  assert.equal(result.applicationTypeLabel, 'Statement of suitability');
  assert.equal(result.wordLimit, 250);
  assert.deepEqual(result.requiredDocuments, ['Statement of Suitability']);
});

test('coordinated document requests and a trailing maximum keep the supporting statement cap', () => {
  for (const advert of [
    'Submit your CV, and a supporting statement of up to 250 words.',
    'Submit a supporting statement (250 words maximum).',
    'Submit a supporting statement of up to 250 words and a CV.\nWord limit: 500',
    'Submit a supporting statement.\nWord limit: 250 words',
  ]) {
    const result = detectApplicationInstructions(advert);
    assert.equal(result.applicationFormatConfirmed, true, advert);
    assert.equal(result.wordLimit, 250, advert);
  }
});

test('recognises a comma-separated word maximum', () => {
  const result = detectApplicationInstructions('Submit a supporting statement of up to 1,000 words.');
  assert.equal(result.wordLimit, 1000);
});

test('a capped cover letter before the statement and a separate CV limit stay separate', () => {
  const result = detectApplicationInstructions(
    'Submit a cover letter (maximum 180 words) and a supporting statement of up to 120 words.\nCV\nWord limit: 250',
  );
  assert.deepEqual(result.applicationParts.map((part) => [part.kind, part.wordLimit]), [
    ['statement', 120], ['cover_letter', 180],
  ]);
});

test('keeps an explicit employer cap below the builder minimum visible', () => {
  const result = detectApplicationInstructions('Submit a supporting statement of up to 80 words.');
  assert.equal(result.wordLimit, 80);
  assert.equal(result.wordLimitConfirmed, true);
});


test('a separate statement-question introduction owns its limit, not the CV recommendation', () => {
  const result = detectApplicationInstructions(`Operational Team Leader
Stage 3 – Curriculum Vitae (CV)
Please complete a CV with your work history (we recommend a maximum of 500 words).
Stage 4 – Personal Statement and Sift
As part of the application process, you will be asked to complete a personal statement detailing the relevant skills and experience you can bring to the role.
In no more than 1,000 words, please carefully consider the questions below.
Describe a time when you led a team through competing priorities.
`);
  assert.equal(result.wordLimit, 1000);
  assert.equal(result.wordLimitConfirmed, true);
  assert.ok(result.requiredDocuments.includes('CV'));
  assert.ok(result.requiredDocuments.includes('Personal Statement'));
});

test('question introduction does not bind an unrelated or competing limit', () => {
  for (const advert of [
    'Submit a CV. In no more than 1000 words, please carefully consider the questions below.',
    'Do not submit a personal statement. In no more than 1000 words, please carefully consider the questions below.',
    'Submit a personal statement and a cover letter. In no more than 1000 words, please carefully consider the questions below.',
    'Submit a personal statement. In no more than 1000 words, please carefully consider the questions below. Submit a personal statement of up to 750 words.',
    'Submit a personal statement. Interview preparation. In no more than 1000 words, please carefully consider the questions below.',
  ]) {
    assert.equal(detectApplicationInstructions(advert).wordLimit, null, advert);
  }
});

test('explicit lead sift question retains every follow-up and is not confused with CV limit', () => {
  const lead = 'Can you tell us about a time when you led a team through competing priorities? How did you engage and motivate your people, communicate your expectations, and ensure key business outcomes were achieved?';
  const advert = 'CV (we recommend a maximum of 500 words).\nYou will be asked to complete a personal statement detailing your relevant skills.\nIn no more than 1000 words, please carefully consider the questions below.\n' + lead + ' (Lead Question)\nDescribe a difficult decision.\n' + lead + ' (Lead Question)';
  const result = detectApplicationInstructions(advert);
  assert.equal(result.wordLimit, 1000);
  assert.equal(result.leadQuestion, lead);
  assert.equal(detectApplicationInstructions(lead + ' (Lead Question)').leadQuestion, null);
});
