import type { EvidenceCard } from '@/lib/applyApi';

export default function CoreFields({ initial, importReview }: { initial?: EvidenceCard | null; importReview?: boolean }) {
  return (
    <div className="space-y-4">
      <label className="block">
        <span className="text-sm font-semibold text-gray-800">Title</span>
        <input name="title" required maxLength={140} onInput={(event) => event.currentTarget.setCustomValidity('')} defaultValue={initial?.title ?? ''} className="mt-1 w-full rounded-xl border px-4 py-3" />
      </label>
      <label className="block">
        <span className="text-sm font-semibold text-gray-800">Context</span>
        {importReview && !initial?.situation && <p className="text-sm text-gray-600">What was happening, and why did it matter?</p>}
        <textarea name="situation" defaultValue={initial?.situation ?? ''} className="mt-1 min-h-24 w-full rounded-xl border px-4 py-3" />
      </label>
      <label className="block">
        <span className="text-sm font-semibold text-gray-800">Responsibility</span>
        {importReview && !initial?.task && <p className="text-sm text-gray-600">What were you personally responsible for?</p>}
        <textarea name="task" defaultValue={initial?.task ?? ''} className="mt-1 min-h-20 w-full rounded-xl border px-4 py-3" />
      </label>
      <label className="block">
        <span className="text-sm font-semibold text-gray-800">Actions</span>
        {importReview && !initial?.actions.length && <p className="text-sm text-gray-600">What did you personally do? Include the steps, people or tools involved.</p>}
        <textarea name="actions" defaultValue={initial?.actions.join('\n') ?? ''} className="mt-1 min-h-28 w-full rounded-xl border px-4 py-3" placeholder="One action per line" />
      </label>
    </div>
  );
}
