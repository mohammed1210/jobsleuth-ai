import test from 'node:test';
import assert from 'node:assert/strict';
import { applicationDraftKey, LEGACY_DRAFT_PART, restoreApplicationDrafts } from '../lib/applicationDraftState';

test('legacy draft is recovered without assigning it to a document or claiming a provider', () => {
  assert.deepEqual(restoreApplicationDrafts(undefined, 'Original candidate text'), {
    [LEGACY_DRAFT_PART]: { text: 'Original candidate text', audit: null },
  });
});

test('a saved fallback keeps its warnings and originating format beside the edited text', () => {
  const draft = {
    text: 'Edited candidate text',
    edited: true,
    audit: {
      ok: true, can_generate: true, provider: 'deterministic-grounded-cover-letter-v1',
      application_type: 'cover_letter', word_limit: 300, word_count: 10,
      fallback_reason: 'no_api_key', warnings: ['Review and tailor this excerpt.'],
      paragraphs: [], coverage: [],
    },
  };
  assert.deepEqual(restoreApplicationDrafts({ 'cover-letter': draft }, ''), { 'cover-letter': draft });
});

test('component keys change when the vacancy or criteria context changes', () => {
  assert.notEqual(applicationDraftKey('old advert', 'main-statement'), applicationDraftKey('new advert', 'main-statement'));
  assert.notEqual(applicationDraftKey('same context', 'cover-letter'), applicationDraftKey('same context', 'main-statement'));
});
