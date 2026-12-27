import test from 'node:test';
import assert from 'node:assert/strict';

import { isFutureEmploymentCheck, parseVacancyText } from '../lib/vacancyParser';

test('local fallback excludes benefits, recruitment dates, and employer contacts', () => {
  const advert = `Afternoon Receptionist
Essential criteria
- Excellent organisational skills
- Administration experience
- Outstanding telephone communication skills
- Free gym membership to all employees
- Eye Care Voucher Scheme
- Closing Date for applications: Tuesday 1st December 2026
- We reserve the right to make an appointment before the closing date
Benefits
- Heavily subsidised childcare at the nursery
- Bike 2 work scheme
- Interviews: TBC`;
  const result = parseVacancyText(advert);
  assert.deepEqual(result.requirements.map((item) => item.text), [
    'Excellent organisational skills',
    'Administration experience',
    'Outstanding telephone communication skills',
  ]);
});

test('local fallback does not treat an advert with no candidate criteria as a positive match', () => {
  const advert = `Exam Invigilator
Working pattern
Part Time
12.5 hours per week
Benefits
Free gym membership
Closing Date for applications: 5 December 2026`;
  const result = parseVacancyText(advert);
  assert.equal(result.requirements.length, 0);
  assert.ok(result.practicalIssues.some((item) => item.includes('12.5 hours')));
});

test('real experience and support skills are retained when explicitly advertised', () => {
  const advert = `Essential criteria
- Experience supporting vulnerable children
- Ability to organise transport for pupils
- Strong communication skills`;
  assert.equal(parseVacancyText(advert).requirements.length, 3);
});

test('local fallback resumes after Benefits with a new About you heading', () => {
  const advert = `Benefits
- Free gym membership
About you
- Experience supporting vulnerable children
- Ability to arrange transport for pupils`;
  const result = parseVacancyText(advert);
  assert.equal(result.requirements.length, 2);
  assert.deepEqual(result.requirements.map((item) => item.text), [
    'Experience supporting vulnerable children',
    'Ability to arrange transport for pupils',
  ]);
});

test('local fallback retains metadata values under their headings', () => {
  const advert = `Location
London
Working pattern
Monday to Friday
12.5 hours per week
Essential criteria
- Strong communication skills`;
  const result = parseVacancyText(advert);
  assert.deepEqual(result.practicalIssues, ['London', 'Monday to Friday', '12.5 hours per week']);
  assert.equal(result.requirements.length, 1);
});


test('future screening belongs in practical notes rather than candidate requirements', () => {
  const condition = 'An offer of employment will be subject to pre-employment checks including satisfactory references and Enhanced DBS clearance.';
  const result = parseVacancyText('Essential criteria:\n- Excellent communication skills.\n' + condition);
  assert.ok(result.practicalIssues.includes(condition));
  assert.equal(result.requirements.length, 1);
  assert.equal(isFutureEmploymentCheck('You must hold a current Enhanced DBS certificate.'), false);
  assert.equal(isFutureEmploymentCheck('Experience preparing employment references.'), false);
});


test('screening administration is experience, not an offer condition', () => {
  const criterion = 'Experience carrying out pre-employment checks.';
  const result = parseVacancyText('Essential criteria:\n- ' + criterion);
  assert.deepEqual(result.requirements.map(item => item.text), [criterion]);
  assert.equal(result.practicalIssues.length, 0);
  assert.equal(isFutureEmploymentCheck('You will be required to conduct pre-employment checks.'), false);
  assert.equal(isFutureEmploymentCheck('A full UK driving licence is essential and appointment is subject to Enhanced DBS checks.'), false);
});

test('local fallback preserves qualification alternatives and scoped travel conditions', () => {
  const qualification = 'Professional audit, assurance or compliance qualification, or a commitment to achieving one within 24 months of appointment.';
  const travel = 'You must hold a full UK driving licence.';
  const result = parseVacancyText('Additional Information\n' + qualification + '\nAdditional Travel Requirements for Fraud Investigations Operational Leader only\n' + travel + '\nPerson specification\nExperience leading teams.');
  assert.ok(result.requirements.some((item) => item.category === 'eligibility' && item.text === qualification));
  assert.ok(result.practicalIssues.includes('Only for Fraud Investigations Operational Leader: ' + travel));
  assert.ok(!result.requirements.some((item) => item.text === travel));
  assert.ok(!parseVacancyText('Desirable criteria\n' + qualification).requirements.some((item) => item.category === 'eligibility'));
});
