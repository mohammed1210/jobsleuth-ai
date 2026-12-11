'use client';

import { useRef, useState } from 'react';
import type { Session } from '@supabase/supabase-js';

import type { EvidenceCard } from '@/lib/applyApi';
import {
  importEvidenceDocument,
  type EvidenceImportSuggestion,
} from '@/lib/evidenceImportApi';
import {
  canQuickSaveImportedEvidence,
  dedupeImportedEvidence,
} from '@/lib/evidenceImportDedupe';

type Props = {
  session: Session;
  existingRecords: EvidenceCard[];
  busySaving: boolean;
  loadingRecords: boolean;
  reviewing: EvidenceImportSuggestion | null;
  saveError: string | null;
  onReview: (draft: EvidenceImportSuggestion, onSaved: () => void) => void;
  onQuickSave: (draft: EvidenceImportSuggestion) => Promise<boolean>;
};

export default function EvidenceImportPanel({ session, existingRecords, busySaving, loadingRecords, reviewing, saveError, onReview, onQuickSave }: Props) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const statusRef = useRef<HTMLParagraphElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [suggestions, setSuggestions] = useState<EvidenceImportSuggestion[]>([]);
  const [busy, setBusy] = useState(false);
  const [savingKey, setSavingKey] = useState<string | null>(null);
  const [failedKey, setFailedKey] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const markSaved = (draft: EvidenceImportSuggestion) => {
    setSuggestions((current) => current.filter((item) => item !== draft));
    setMessage('Evidence saved. You can keep reviewing the remaining suggestions.');
    requestAnimationFrame(() => statusRef.current?.focus());
  };

  const runImport = async () => {
    if (!files.length) return;
    setBusy(true);
    setMessage(null);
    const next: EvidenceImportSuggestion[] = [];
    const failures: string[] = [];

    for (const [fileIndex, file] of files.slice(0, 10).entries()) {
      try {
        const result = await importEvidenceDocument(session, file);
        next.push(
          ...result.drafts.map((draft, sourceIndex) => ({
            ...draft,
            source_filename: result.source_filename,
            source_index: sourceIndex,
            file_index: fileIndex,
          })),
        );
      } catch (error) {
        failures.push(
          `${file.name}: ${error instanceof Error ? error.message : 'could not extract examples'}`,
        );
      }
    }

    const deduped = dedupeImportedEvidence(next, existingRecords);
    setSuggestions(deduped.unique);
    const duplicateNote = deduped.skipped
      ? ` ${deduped.skipped} likely duplicate${deduped.skipped === 1 ? '' : 's'} hidden.`
      : '';
    if (deduped.unique.length && failures.length) {
      setMessage(`Found ${deduped.unique.length} example(s). ${failures.length} file(s) could not be processed.${duplicateNote}`);
    } else if (deduped.unique.length) {
      setMessage(`Found ${deduped.unique.length} reusable example(s). Review only the ones you want to keep.${duplicateNote}`);
    } else if (deduped.skipped && !failures.length) {
      setMessage(`No new examples found. ${deduped.skipped} likely duplicate${deduped.skipped === 1 ? ' was' : 's were'} already represented in your Evidence Bank.`);
    } else if (failures.length) {
      setMessage(failures.join(' '));
    }
    setBusy(false);
  };

  return (
    <section className="rounded-2xl border border-brand-200 bg-brand-50/60 p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-wide text-brand-700">Fastest way to build your Evidence Bank</p>
          <h2 className="mt-1 text-xl font-bold text-gray-900">Import past applications</h2>
          <p className="mt-2 text-sm text-gray-700">
            Upload old personal statements or applications. JobSleuth will pull out reusable examples so you can review them instead of typing the same experience again.
          </p>
          <p className="mt-1 text-xs text-gray-500">PDF, DOCX or TXT · up to 5 MB each · raw files are processed for extraction and are not saved to your Evidence Bank.</p>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.docx,.txt"
          multiple
          className="hidden"
          onChange={(event) => {
            const selected = Array.from(event.target.files ?? []).slice(0, 10);
            setFiles(selected);
            setSuggestions([]);
            setFailedKey(null);
            setMessage(null);
          }}
        />
        <button type="button" className="btn-secondary" disabled={busy || busySaving || Boolean(reviewing)} onClick={() => inputRef.current?.click()}>
          Choose past applications
        </button>
        {files.length > 0 && (
          <>
            <span className="text-sm text-gray-600">{files.length} file{files.length === 1 ? '' : 's'} selected</span>
            <button type="button" className="btn-primary" onClick={runImport} disabled={busy || busySaving || loadingRecords || Boolean(reviewing)}>
              {busy ? 'Extracting examples…' : 'Find my examples'}
            </button>
          </>
        )}
      </div>

      <p ref={statusRef} role="status" tabIndex={-1} className={message ? 'mt-3 text-sm text-gray-700' : 'sr-only'}>{message}</p>

      {suggestions.length > 0 && (
        <div className="mt-5 grid gap-3 md:grid-cols-2">
          {suggestions.map((draft) => {
            const key = `${draft.file_index}-${draft.source_index}`;
            const canQuickSave = canQuickSaveImportedEvidence(draft);
            return (
              <article key={key} className="rounded-xl border bg-white p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-gray-400">{draft.source_filename}</p>
                <h3 className="mt-1 font-semibold text-gray-900">{draft.title}</h3>
                <p className="mt-2 line-clamp-3 text-sm text-gray-600">
                  {draft.actions.join(' ') || draft.situation || draft.task || draft.outcome}
                </p>
                {draft.source_excerpt && (
                  <details className="mt-3 rounded-lg bg-gray-50 px-3 py-2 text-sm text-gray-600">
                    <summary className="cursor-pointer font-medium text-gray-700">Check original wording</summary>
                    <p className="mt-2 leading-6">{draft.source_excerpt}</p>
                  </details>
                )}
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {draft.skills.slice(0, 4).map((skill) => (
                    <span key={skill} className="rounded-full bg-gray-100 px-2 py-1 text-xs text-gray-600">{skill}</span>
                  ))}
                </div>
                <div className="mt-4 flex flex-wrap gap-2">
                  {canQuickSave && (
                    <button
                      type="button"
                      className="btn-primary px-3 py-2 text-sm"
                      disabled={busySaving || Boolean(savingKey) || Boolean(reviewing)}
                      onClick={async () => {
                        setSavingKey(key);
                        setFailedKey(null);
                        try {
                          if (await onQuickSave(draft)) markSaved(draft);
                          else setFailedKey(key);
                        } finally {
                          setSavingKey(null);
                        }
                      }}
                    >
                      {savingKey === key ? 'Saving…' : 'Looks right — save'}
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn-secondary px-3 py-2 text-sm"
                    disabled={busySaving || Boolean(savingKey) || (reviewing !== null && reviewing !== draft)}
                    onClick={() => {
                      setFailedKey(null);
                      onReview(draft, () => markSaved(draft));
                    }}
                  >
                    {canQuickSave ? 'Review & edit' : 'Complete & save'}
                  </button>
                </div>
                {failedKey === key && (
                  <p role="alert" className="mt-2 text-sm text-red-700">
                    {saveError || 'Could not save this example.'} Review the details and retry. If your session expired, sign in again.
                  </p>
                )}
                {!canQuickSave && (
                  <p className="mt-2 text-xs text-gray-500">A little more detail is needed before this becomes useful verified evidence.</p>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
