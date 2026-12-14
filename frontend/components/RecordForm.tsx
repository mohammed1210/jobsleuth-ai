'use client';

import { FormEvent } from 'react';
import type { EvidenceCard } from '@/lib/applyApi';
import CoreFields from '@/components/forms/CoreFields';
import DetailsFields from '@/components/forms/DetailsFields';
import TagsFields from '@/components/forms/TagsFields';

type Props = {
  initial?: EvidenceCard | null;
  busy?: boolean;
  onSave: (input: Pick<EvidenceCard, 'title'> & Partial<EvidenceCard>) => Promise<unknown> | unknown;
  onCancel?: () => void;
  showCancel?: boolean;
  importReview?: boolean;
  saveError?: string | null;
};

const text = (value: FormDataEntryValue | null) => String(value ?? '').trim();
const list = (value: FormDataEntryValue | null) => text(value).split(/\n|,/).map((item) => item.trim()).filter(Boolean);

export default function RecordForm({ initial, busy = false, onSave, onCancel, showCancel = false, importReview = false, saveError }: Props) {
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const title = text(data.get('title'));
    if (!title) {
      const titleInput = event.currentTarget.elements.namedItem('title') as HTMLInputElement;
      titleInput.setCustomValidity('Enter a title for this example.');
      titleInput.reportValidity();
      return;
    }
    await onSave({
      title,
      situation: text(data.get('situation')),
      task: text(data.get('task')),
      actions: text(data.get('actions')).split(/\r?\n/).map((action) => action.trim()).filter(Boolean),
      authority_context: text(data.get('authority_context')) || null,
      outcome: text(data.get('outcome')),
      reflection: text(data.get('reflection')),
      tags: list(data.get('tags')),
      behaviours: list(data.get('behaviours')),
      skills: list(data.get('skills')),
      confidence: Number(data.get('confidence') ?? 70),
    });
  };

  return (
    <form onSubmit={submit} className="card p-6 space-y-5">
      <CoreFields initial={initial} importReview={importReview} />
      <DetailsFields initial={initial} importReview={importReview} />
      <TagsFields initial={initial} />
      {saveError && (
        <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-800">
          {saveError} Your edits are still here. Review the details and retry. If your session expired, copy your edits before signing in again.
        </p>
      )}
      <div className="flex gap-3">
        <button type="submit" disabled={busy} className="btn-primary disabled:opacity-60">{busy ? 'Saving…' : 'Save evidence'}</button>
        {(initial || showCancel) && onCancel && <button type="button" disabled={busy} onClick={onCancel} className="btn-secondary">Cancel</button>}
      </div>
    </form>
  );
}
