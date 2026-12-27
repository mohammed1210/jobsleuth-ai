'use client';

import { useEffect, useLayoutEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import type { Session } from '@supabase/supabase-js';

import type { EvidenceCard, RequirementAnalysis, VacancyAnalysis } from '@/lib/applyApi';
import { buildApplication, type ApplicationType } from '@/lib/applicationBuilderApi';
import { applicationDraftKey, type ApplicationDrafts, type SavedApplicationDraft } from '@/lib/applicationDraftState';
import type { createExtractionGate } from '@/lib/extractionGate';
import { detectApplicationInstructions } from '@/lib/applicationInstructions';
import { savePilotFeedback } from '@/lib/pilotFeedbackApi';
import {
  binaryPilotAnswer,
  EMPTY_PILOT_FEEDBACK,
  isPilotFeedbackComplete,
  type BinaryPilotAnswer,
  type PilotFeedbackDraft,
} from '@/lib/pilotFeedbackForm';

type Props = {
  session: Session;
  analysis: VacancyAnalysis;
  evidence: EvidenceCard[];
  vacancyText: string;
  originalAdvertUrl?: string | null;
  draftContext: string;
  drafts: ApplicationDrafts;
  saveDraft: (part: string, draft: SavedApplicationDraft) => void;
  generation: ReturnType<typeof createExtractionGate>;
  analysisStale: boolean;
};

const EVIDENCE_TARGET_KEY = 'jobsleuth.evidence.target.v1';

const statusLabel: Record<string, string> = {
  covered: 'Covered',
  'partially-covered': 'Partial',
  'evidence-gap': 'Evidence gap',
  'not-used': 'No verified prose',
};

const normalise = (value: string) => value.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();

export default function ApplicationDraftPanel({ session, analysis, evidence, vacancyText, originalAdvertUrl, draftContext, drafts, saveDraft, generation, analysisStale }: Props) {
  const instructions = useMemo(() => detectApplicationInstructions(vacancyText), [vacancyText]);
  const [roleTitle, setRoleTitle] = useState('');
  const [organisation, setOrganisation] = useState('');
  const [selectedPartId, setSelectedPartId] = useState('');
  const [applicationType, setApplicationType] = useState<ApplicationType>('statement_of_suitability');
  const [wordLimitInput, setWordLimitInput] = useState('500');
  const [wordLimitEdited, setWordLimitEdited] = useState(false);
  const [draftAnyway, setDraftAnyway] = useState(false);
  const [building, setBuilding] = useState(false);
  const [attemptWarnings, setAttemptWarnings] = useState<string[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [pilotFeedback, setPilotFeedback] = useState<PilotFeedbackDraft>(() => ({ ...EMPTY_PILOT_FEEDBACK }));
  const [feedbackSaved, setFeedbackSaved] = useState(false);
  const [savingFeedback, setSavingFeedback] = useState(false);

  const selectedPart = useMemo(
    () => instructions.applicationParts.find((part) => part.id === selectedPartId) ?? instructions.applicationParts[0],
    [instructions.applicationParts, selectedPartId],
  );

  const partKey = applicationDraftKey(draftContext, selectedPart?.id ?? 'application');
  const currentKeys = new Set(instructions.applicationParts.map((part) => applicationDraftKey(draftContext, part.id)));
  currentKeys.add(partKey);
  const previousDrafts = Object.entries(drafts).filter(([key, item]) => !currentKeys.has(key) && item.text);
  const saved = drafts[partKey];
  const draft = saved?.text ?? '';
  const result = saved?.audit;
  const employerWordLimit = selectedPart?.wordLimit ?? null;
  const belowMinimumBudget = employerWordLimit !== null && employerWordLimit < 100;
  const displayWordLimit = result && Math.min(result.word_limit, employerWordLimit ?? 5000);
  const evidenceChanged = useMemo(() => {
    const byId = new Map(evidence.map((card) => [card.id, card]));
    return result?.paragraphs.some((paragraph) => paragraph.supporting_facts.some((fact) => {
      const card = byId.get(fact.evidence_id);
      const value = card?.[fact.field as keyof EvidenceCard];
      const values = Array.isArray(value) ? value : [value];
      return !values.some((source) => typeof source === 'string' && source.includes(fact.text));
    }));
  }, [evidence, result]);

  // Invalidate at commit as well as at the page's synchronous input boundaries.
  useLayoutEffect(() => {
    setBuilding(false);
    return () => generation.invalidate();
  }, [generation, analysis, evidence, analysisStale, vacancyText, partKey, applicationType, wordLimitInput, roleTitle, organisation]);

  useEffect(() => {
    setRoleTitle(instructions.roleTitle);
    setOrganisation(instructions.organisation);
    const first = instructions.applicationParts[0];
    setSelectedPartId(first?.id ?? '');
    setApplicationType(first?.kind === 'criteria' ? 'criteria_response' : first?.kind === 'cover_letter' ? 'cover_letter' : 'statement_of_suitability');
    setWordLimitInput(String(first?.wordLimit ?? 500));
    setWordLimitEdited(false);
    setDraftAnyway(false);
    setBuilding(false);
    setAttemptWarnings([]);
  }, [instructions]);

  useEffect(() => {
    if (!selectedPart) return;
    setApplicationType(
      selectedPart.kind === 'criteria' || selectedPart.kind === 'behaviour'
        ? 'criteria_response'
        : selectedPart.kind === 'cover_letter'
          ? 'cover_letter'
          : 'statement_of_suitability',
    );
    setWordLimitInput(String(selectedPart.wordLimit ?? (selectedPart.kind === 'behaviour' ? 250 : 500)));
    setWordLimitEdited(false);
    setDraftAnyway(false);
    setBuilding(false);
    setAttemptWarnings([]);
    setMessage(null);
    setPilotFeedback({ ...EMPTY_PILOT_FEEDBACK });
    setFeedbackSaved(false);
    setSavingFeedback(false);
  }, [selectedPart, draftContext]);

  const wordLimit = useMemo(() => {
    const parsed = Number(wordLimitInput);
    const maximum = employerWordLimit ?? 5000;
    if (!wordLimitInput || !Number.isFinite(parsed)) return Math.min(500, maximum);
    return Math.min(maximum, Math.max(100, Math.round(parsed)));
  }, [employerWordLimit, wordLimitInput]);

  const activeRequirements = useMemo<RequirementAnalysis[]>(() => {
    if (selectedPart?.kind !== 'behaviour' || !selectedPart.behaviourName) {
      return analysis.requirements.filter((item) => item.category !== 'eligibility');
    }

    const behaviourKey = normalise(selectedPart.behaviourName);
    const matchedCards = evidence.filter((card) =>
      (card.behaviours || []).some((label) => {
        const key = normalise(label);
        return key === behaviourKey;
      }),
    );

    return [{
      requirement: `Civil Service behaviour: ${selectedPart.behaviourName}`,
      category: 'essential',
      blocker: false,
      status: matchedCards.length ? 'matched' : 'evidence-gap',
      match_strength: matchedCards.length ? 'strong' : 'missing',
      confidence: matchedCards.length ? 1 : 0.96,
      why: matchedCards.length
        ? 'Evidence Bank examples are explicitly tagged to this behaviour.'
        : 'No Evidence Bank example is explicitly tagged to this behaviour yet.',
      gaps: matchedCards.length ? [] : [`Add a genuine example demonstrating ${selectedPart.behaviourName}.`],
      evidence: matchedCards.map((card) => ({
        id: card.id,
        title: card.title,
        strength: 'strong' as const,
        score: 100,
        confidence: 1,
        why: `Tagged to ${selectedPart.behaviourName}.`,
        gaps: [],
        supporting_facts: [],
        signals: { concepts: [selectedPart.behaviourName], evidence_quality: 1 },
        matched_terms: [selectedPart.behaviourName],
      })),
    }];
  }, [analysis.requirements, evidence, selectedPart]);

  const liveWordCount = useMemo(() => draft.trim() ? draft.trim().split(/\s+/).length : 0, [draft]);
  const unmetEligibility = useMemo(
    () => analysis.requirements.filter((item) => item.category === 'eligibility' && item.status === 'not-met'),
    [analysis.requirements],
  );

  const readiness = useMemo(() => {
    const essential = activeRequirements.filter((item) => item.category === 'essential');
    const counts = { strong: 0, partial: 0, weak: 0, missing: 0 };
    for (const item of essential) {
      const hasDraftableEvidence = item.evidence.some(
        (match) => match.id && (match.strength === 'strong' || match.strength === 'partial'),
      );
      if (item.profile_support && !hasDraftableEvidence && item.match_strength === 'partial') {
        counts.missing += 1;
        continue;
      }
      if (item.match_strength === 'strong') counts.strong += 1;
      if (item.match_strength === 'partial') counts.partial += 1;
      if (item.match_strength === 'weak') counts.weak += 1;
      if (item.match_strength === 'missing') counts.missing += 1;
    }
    return {
      total: essential.length,
      ...counts,
      needsStrengthening: counts.partial + counts.weak + counts.missing > 0,
    };
  }, [activeRequirements]);

  const build = async () => {
    if (analysisStale || building || belowMinimumBudget) return;
    if (unmetEligibility.length) {
      setMessage('A mandatory eligibility requirement is marked not met. Review your answers and re-analyse before building this vacancy application.');
      return;
    }
    if (readiness.needsStrengthening && !draftAnyway) {
      setMessage('Review the evidence-readiness warning first. Strengthen your Evidence Bank or explicitly choose to draft with current evidence.');
      return;
    }
    if (draft && !window.confirm('Replace the current draft if generation succeeds?')) return;
    const request = generation.begin();
    setBuilding(true);
    setMessage(null);
    setAttemptWarnings([]);
    try {
      const next = await buildApplication(session, {
        roleTitle,
        organisation,
        applicationType,
        wordLimit,
        leadQuestion: selectedPart?.kind === 'statement' ? instructions.leadQuestion : null,
        requirements: activeRequirements,
        evidenceCards: evidence,
      });
      if (!generation.isCurrent(request)) return;
      if (!next.can_generate || !next.draft.trim()) {
        setAttemptWarnings(next.warnings.length ? next.warnings : ['Not enough verified evidence to draft safely. Strengthen the Evidence Bank first.']);
        return;
      }
      const { draft: generatedText, ...audit } = next;
      saveDraft(partKey, {
        text: generatedText, audit, recommendation: analysis.decision,
        roleTitle, partLabel: selectedPart?.label,
      });
      setFeedbackSaved(false);
      setPilotFeedback({ ...EMPTY_PILOT_FEEDBACK });
    } catch (error) {
      if (!generation.isCurrent(request)) return;
      setMessage(error instanceof Error ? error.message : 'Application Builder could not generate a draft. Please try again.');
    } finally {
      if (generation.isCurrent(request)) setBuilding(false);
    }
  };

  const prepareEvidenceTarget = () => {
    const weakest = activeRequirements.find((item) => item.match_strength !== 'strong' && item.match_strength !== 'trainable')
      ?? activeRequirements[0];
    if (!weakest) return;
    window.sessionStorage.setItem(EVIDENCE_TARGET_KEY, JSON.stringify({
      userId: session.user.id,
      requirement: weakest.requirement,
      category: weakest.category,
      matchStrength: weakest.match_strength,
      gaps: Array.isArray(weakest.gaps) ? weakest.gaps : [],
      returnTo: '/apply/vacancy',
      createdAt: new Date().toISOString(),
    }));
  };

  const copyDraft = async () => {
    if (!draft) return;
    await navigator.clipboard.writeText(draft);
    setMessage('Draft copied to clipboard.');
  };

  const submitFeedback = async () => {
    if (!result) return;
    if (!isPilotFeedbackComplete(pilotFeedback)) {
      setMessage('Please answer every pilot feedback question before saving.');
      return;
    }
    setSavingFeedback(true); setMessage(null);
    try {
      await savePilotFeedback(session, {
        provider: result.provider,
        recommendation: saved.recommendation ?? analysis.decision,
        application_type: result.application_type,
        word_count: liveWordCount,
        usefulness: pilotFeedback.usefulness as number,
        would_submit: binaryPilotAnswer(pilotFeedback.wouldSubmit),
        recommendation_trust: binaryPilotAnswer(pilotFeedback.recommendationTrust),
        material_time_saving: binaryPilotAnswer(pilotFeedback.materialTimeSaving),
        would_use_again: binaryPilotAnswer(pilotFeedback.wouldUseAgain),
        payment_signal: pilotFeedback.paymentSignal as 'yes' | 'maybe' | 'no',
      });
      setFeedbackSaved(true);
      setMessage('Pilot feedback saved. Thank you — no vacancy, evidence or draft text was stored with this feedback.');
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not save pilot feedback.');
    } finally { setSavingFeedback(false); }
  };

  return (
    <section className="card p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-gray-400">Step 4</p>
          <h2 className="mt-1 text-xl font-bold text-gray-900">Build the application</h2>
          <p className="mt-1 max-w-2xl text-sm text-gray-500">Draft from evidence JobSleuth can support. Settings and audit detail stay out of the way unless you need them.</p>
        </div>
        {selectedPart && (
          <span className="rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700">
            {selectedPart.label}{selectedPart.wordLimit ? ` · ${selectedPart.wordLimit} words` : ''}
          </span>
        )}
      </div>

      {instructions.applicationParts.length > 1 && (
        <label className="mt-5 block text-sm font-medium text-gray-700">
          Application component
          <select value={selectedPart?.id ?? ''} onChange={(e) => { generation.invalidate(); setSelectedPartId(e.target.value); }} className="mt-1 w-full rounded-xl border px-3 py-2">
            {instructions.applicationParts.map((part) => (
              <option key={part.id} value={part.id}>{part.label}{part.wordLimit ? ` — ${part.wordLimit} words` : ''}</option>
            ))}
          </select>
        </label>
      )}

      <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {([
          ['Strong', readiness.strong],
          ['Partial', readiness.partial],
          ['Weak', readiness.weak],
          ['Missing', readiness.missing],
        ] as const).map(([label, count]) => (
          <div key={label} className="rounded-xl bg-gray-50 px-4 py-3">
            <p className="text-xl font-bold text-gray-900">{count}</p>
            <p className="text-xs font-medium uppercase tracking-wide text-gray-500">{label}</p>
          </div>
        ))}
      </div>

      {selectedPart?.kind === 'behaviour' && (
        <div className="mt-4 rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-900">
          <strong>Behaviour component:</strong> only Evidence Bank examples explicitly tagged <strong>{selectedPart.behaviourName}</strong> will be used.
        </div>
      )}

      {unmetEligibility.length > 0 && (
        <div role="alert" className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">
          <strong>Mandatory eligibility not met.</strong> You marked {unmetEligibility.length} required check(s) as not met.
          This vacancy's draft action is paused. Revisit Eligibility checks in Step 2 and re-analyse only if your answer changes.
        </div>
      )}

      {readiness.needsStrengthening ? (
        <div className="mt-4 rounded-xl border border-amber-300 bg-amber-50 p-4">
          <p className="font-semibold text-amber-950">Some essential evidence needs strengthening</p>
          <p className="mt-1 text-sm text-amber-900">JobSleuth will leave unsupported points uncovered rather than inventing them. CV-only signals still need a verified Evidence Bank example before drafting.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Link href="/apply" onClick={prepareEvidenceTarget} className="btn-secondary px-4 py-2 text-sm">Strengthen evidence</Link>
            {!draftAnyway ? (
              <button type="button" onClick={() => setDraftAnyway(true)} className="btn-ghost text-sm">Draft with current evidence</button>
            ) : (
              <span className="inline-flex items-center rounded-lg border border-amber-300 bg-white px-3 py-2 text-xs font-semibold text-amber-900">Current-evidence drafting enabled</span>
            )}
          </div>
        </div>
      ) : (
        <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
          <strong>Ready to draft.</strong> All {readiness.total} essential criteria have Strong support.
        </div>
      )}

      <div role="note" className="mt-4 rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-950">
        <p className="font-semibold">Confirm the employer's application requirements</p>
        <p className="mt-2">
          {instructions.applicationFormatConfirmed
            ? 'A document type was detected in the vacancy text, but the original employer application form remains authoritative.'
            : 'The imported advert does not clearly specify a required written application format. The statement option is a JobSleuth drafting suggestion, not an employer instruction.'}
        </p>
        <p className="mt-1">
          {employerWordLimit !== null
            ? 'A word allowance was detected for this document. Check it against the original advert.'
            : 'No employer word limit was identified for this document. The allowance is a JobSleuth working default.'}
        </p>
        {selectedPart?.kind === 'statement' && instructions.leadQuestion && (
          <div className="mt-3 border-t border-blue-200 pt-3">
            <p className="font-semibold">Employer's lead question</p>
            <p className="mt-1">{instructions.leadQuestion}</p>
            <p className="mt-1">Prioritise this question. A strong evidence match does not guarantee it is fully answered; review the example and its outcome.</p>
          </div>
        )}
        <p className="mt-1">Before submitting, check the original advert for the required form, documents, selection criteria, closing date and any separate person specification.</p>
        {originalAdvertUrl && /^https?:\/\//i.test(originalAdvertUrl) && (
          <a href={originalAdvertUrl} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex font-semibold underline">
            Review original employer vacancy
          </a>
        )}
      </div>

      <details className="mt-4 rounded-xl border bg-white">
        <summary className="cursor-pointer list-none px-4 py-3 text-sm font-semibold text-gray-800">
          Draft settings
          <span className="ml-2 text-xs font-normal text-gray-500">Role, organisation, format and word limit</span>
        </summary>
        <div className="space-y-4 border-t p-4">
          <div className="rounded-xl bg-gray-50 p-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">
              {instructions.applicationFormatConfirmed ? 'Document references found in advert' : 'Suggested drafting format — not employer-confirmed'}
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              {instructions.applicationParts.map((part) => (
                <span key={part.id} className="rounded-full bg-white px-3 py-1 text-sm font-medium text-gray-800">
                  {part.label}{part.wordLimit ? ` · ${part.wordLimit} words` : ''}
                </span>
              ))}
            </div>
            {instructions.requiredDocuments.length > 0 && (
              <p className="mt-2 text-sm text-gray-600">Required: {instructions.requiredDocuments.join(' + ')}</p>
            )}
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <label className="text-sm font-medium text-gray-700">Role title<input value={roleTitle} onChange={(e) => setRoleTitle(e.target.value)} className="mt-1 w-full rounded-xl border px-3 py-2" placeholder="e.g. Counter Fraud Officer" /></label>
            <label className="text-sm font-medium text-gray-700">Organisation<input value={organisation} onChange={(e) => setOrganisation(e.target.value)} className="mt-1 w-full rounded-xl border px-3 py-2" placeholder="Optional" /></label>
            <label className="text-sm font-medium text-gray-700">Draft format<select value={applicationType} onChange={(e) => setApplicationType(e.target.value as ApplicationType)} className="mt-1 w-full rounded-xl border px-3 py-2"><option value="statement_of_suitability">Personal statement / statement of suitability</option><option value="cover_letter">Cover letter</option><option value="criteria_response">Criteria / behaviour response</option></select></label>
            <label className="text-sm font-medium text-gray-700">Word limit<input inputMode="numeric" value={wordLimitInput} onChange={(e) => { setWordLimitInput(e.target.value.replace(/[^0-9]/g, '')); setWordLimitEdited(true); }} onBlur={() => setWordLimitInput(String(wordLimit))} className="mt-1 w-full rounded-xl border px-3 py-2" placeholder="e.g. 750" /></label>
          </div>
        </div>
      </details>

      {belowMinimumBudget && (
        <p role="status" className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
          The employer allows {employerWordLimit} words for this document. JobSleuth drafts require at least 100 words. Write this document directly in the employer’s form.
        </p>
      )}
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button type="button" onClick={build} disabled={building || analysisStale || belowMinimumBudget || unmetEligibility.length > 0 || (readiness.needsStrengthening && !draftAnyway)} className="btn-primary disabled:cursor-not-allowed disabled:opacity-50">
          {building ? 'Building evidence-backed draft…' : `Build ${selectedPart?.label ?? 'application'} draft`}
        </button>
        <span className="text-xs text-gray-500">{wordLimit} words · {wordLimitEdited ? 'your chosen working limit' : employerWordLimit !== null ? 'advert text (verify)' : 'JobSleuth working default'}{wordLimitEdited && employerWordLimit !== null ? ' (advert maximum ' + employerWordLimit + ')' : ''}</span>
      </div>

      {message && <div className="mt-4 rounded-xl border bg-white px-4 py-3 text-sm text-gray-700">{message}</div>}

      {attemptWarnings.length > 0 && (
        <div role="status" className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm">
          <p className="font-semibold">Draft generation was unsuccessful</p>
          <ul className="mt-2 list-disc pl-5">{attemptWarnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
        </div>
      )}

      {previousDrafts.length > 0 && (
        <details className="mt-4 rounded-xl border bg-white p-4">
          <summary className="cursor-pointer font-semibold">Drafts from a different or unverified vacancy context</summary>
          <p className="my-2 text-sm">These drafts are available for recovery. Their checks do not apply to the current advert and criteria.</p>
          {previousDrafts.map(([key, item], index) => (
            <label key={key} className="mt-3 block text-sm font-medium">
              {[item.roleTitle, item.partLabel].filter(Boolean).join(' · ') || `Recovered draft ${index + 1}`}
              {item.audit?.provider.startsWith('deterministic-grounded') && (
                <span className="block font-normal text-amber-900">Evidence excerpt. Review and tailor it manually.</span>
              )}
              <textarea readOnly value={item.text} className="mt-1 min-h-32 w-full rounded-xl border p-3" />
              {item.audit?.warnings.length > 0 && (
                <span className="block font-normal text-gray-600">{item.audit.warnings.join(' ')}</span>
              )}
            </label>
          ))}
        </details>
      )}

      {saved && (
          <div className="mt-6 border-t pt-6">
            {!result && <p className="mb-2 text-sm text-amber-900">The original generation checks are unavailable. Review and tailor this text manually.</p>}
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-semibold text-gray-900">
                  {result?.provider.startsWith('deterministic-grounded')
                    ? 'Editable evidence-based working draft'
                    : `Editable application draft`}
                </h3>
                <p className="text-xs text-gray-500">Edit freely, then check the facts and relevance before submitting.</p>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-sm text-gray-600">{liveWordCount} / {displayWordLimit ?? wordLimit} words</span>
                <button type="button" onClick={copyDraft} className="btn-secondary px-4 py-2 text-sm">Copy</button>
              </div>
            </div>
            <textarea aria-label="Application draft" readOnly={building} value={draft} onChange={(e) => saveDraft(partKey, { ...saved, text: e.target.value, edited: true })} className="min-h-[22rem] w-full rounded-xl border px-4 py-3 leading-7" placeholder="A supported draft will appear here." />
          </div>
          )}

      {result && (
        <div className="mt-6 space-y-5 border-t pt-6">
          {evidenceChanged && (
            <p role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm">
              Some evidence cited in this draft has changed or is unavailable. Check the draft against your current Evidence Bank before using it.
            </p>
          )}
          {result.warnings.length > 0 && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-4">
              <p className="font-semibold text-amber-900">{result.can_generate ? 'Review before submitting' : 'Full draft not generated — evidence gaps'}</p>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-amber-900">{result.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
            </div>
          )}

          {result.provider.startsWith('deterministic-grounded') && (
            <p role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
              <strong>Evidence excerpt — manual tailoring required.</strong> AI drafting was unavailable or did not pass grounding checks.
              This version assembles your recorded examples; it does not itself explain why they meet the
              advertised role, confirm professional qualifications or replace the employer's application instructions.
            </p>
          )}

          <details className="rounded-xl border bg-white">
            <summary className="cursor-pointer list-none px-4 py-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="font-semibold text-gray-900">Draft checks</p>
                  <p className="text-sm text-gray-500">Criteria coverage and evidence audit for the generated version</p>
                </div>
                <span className="rounded-full bg-gray-100 px-3 py-1 text-xs font-semibold text-gray-600">Optional review</span>
              </div>
            </summary>
            <div className="space-y-5 border-t p-4">
              {saved.edited && <p className="text-sm text-gray-600">Your edits have not been checked against this audit.</p>}
              <div>
                <h3 className="font-semibold text-gray-900">Criteria coverage</h3>
                <div className="mt-3 space-y-2">
                  {result.coverage.map((item, index) => (
                    <div key={`${item.requirement}-${index}`} className="rounded-xl border p-3">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <p className="text-sm font-medium text-gray-900">{item.requirement}</p>
                          <p className="mt-1 text-xs uppercase tracking-wide text-gray-500">{item.category} · {item.match_strength}</p>
                        </div>
                        <span className="rounded-full bg-gray-100 px-3 py-1 text-xs font-semibold text-gray-700">{statusLabel[item.status] || item.status}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {result.paragraphs.length > 0 && (
                <div>
                  <h3 className="font-semibold text-gray-900">Evidence audit</h3>
                  <div className="mt-3 space-y-3">
                    {result.paragraphs.map((paragraph, index) => (
                      <details key={`${paragraph.evidence_ids.join('-')}-${index}`} className="rounded-xl border p-4">
                        <summary className="cursor-pointer text-sm font-semibold text-gray-900">Paragraph {index + 1} · {paragraph.grounding_status}</summary>
                        <div className="mt-3 space-y-2 text-sm text-gray-600">
                          {paragraph.supporting_facts.map((fact, factIndex) => (
                            <div key={`${fact.evidence_id}-${fact.field}-${factIndex}`} className="rounded-lg bg-gray-50 p-3">
                              <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">{fact.field}</p>
                              <p className="mt-1">{fact.text}</p>
                            </div>
                          ))}
                        </div>
                      </details>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </details>

          <details className="rounded-xl border border-brand-100 bg-brand-50/30">
            <summary className="cursor-pointer list-none px-4 py-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="font-semibold text-gray-900">Tester feedback</p>
                  <p className="text-sm text-gray-600">About 1 minute · ratings only, no vacancy or draft text stored</p>
                </div>
                <span className="rounded-full bg-white px-3 py-1 text-xs font-semibold text-brand-700">{feedbackSaved ? 'Saved' : 'Pilot'}</span>
              </div>
            </summary>

            <div className="space-y-4 border-t border-brand-100 p-4">
              <label className="block text-sm font-medium text-gray-700">How useful was this result?
                <select
                  value={pilotFeedback.usefulness ?? ''}
                  onChange={(e) => setPilotFeedback((current) => ({ ...current, usefulness: e.target.value ? Number(e.target.value) : null }))}
                  className="mt-1 w-full rounded-xl border px-3 py-2"
                >
                  <option value="">Choose 1–10</option>
                  {Array.from({ length: 10 }, (_, index) => index + 1).map((score) => <option key={score} value={score}>{score}/10</option>)}
                </select>
              </label>

              <div className="grid gap-3 md:grid-cols-2">
                {([
                  ['Would you submit this after review?', 'wouldSubmit', pilotFeedback.wouldSubmit],
                  ['Did you trust the Apply/Consider/Skip recommendation?', 'recommendationTrust', pilotFeedback.recommendationTrust],
                  ['Did this materially save you time?', 'materialTimeSaving', pilotFeedback.materialTimeSaving],
                  ['Would you use JobSleuth for another vacancy?', 'wouldUseAgain', pilotFeedback.wouldUseAgain],
                ] as const).map(([label, field, value]) => (
                  <label key={field} className="rounded-xl bg-white p-3 text-sm">
                    <span>{label}</span>
                    <select
                      value={value}
                      onChange={(e) => setPilotFeedback((current) => ({ ...current, [field]: e.target.value as BinaryPilotAnswer }))}
                      className="mt-2 w-full rounded-lg border px-3 py-2"
                    >
                      <option value="">Choose</option>
                      <option value="yes">Yes</option>
                      <option value="no">No</option>
                    </select>
                  </label>
                ))}
              </div>

              <label className="block text-sm font-medium text-gray-700">Would you pay for continued access?
                <select
                  value={pilotFeedback.paymentSignal}
                  onChange={(e) => setPilotFeedback((current) => ({ ...current, paymentSignal: e.target.value as PilotFeedbackDraft['paymentSignal'] }))}
                  className="mt-1 w-full rounded-xl border px-3 py-2"
                >
                  <option value="">Choose</option>
                  <option value="yes">Yes</option>
                  <option value="maybe">Maybe</option>
                  <option value="no">No</option>
                </select>
              </label>

              <button type="button" disabled={savingFeedback || feedbackSaved || !isPilotFeedbackComplete(pilotFeedback)} onClick={submitFeedback} className="btn-secondary disabled:opacity-60">
                {feedbackSaved ? 'Feedback saved' : savingFeedback ? 'Saving…' : 'Save tester feedback'}
              </button>
            </div>
          </details>
        </div>
      )}
    </section>
  );
}
