import type { ApplicationDraftResult } from './applicationBuilderApi';
import type { VacancyAnalysis } from './applyApi';

export type SavedApplicationDraft = {
  text: string;
  audit: Omit<ApplicationDraftResult, 'draft'> | null;
  recommendation?: VacancyAnalysis['decision'];
  edited?: boolean;
  roleTitle?: string;
  partLabel?: string;
};

export type ApplicationDrafts = Record<string, SavedApplicationDraft>;

export const LEGACY_DRAFT_PART = 'legacy-unassigned';

export function restoreApplicationDrafts(parts: unknown, legacy: unknown): ApplicationDrafts {
  if (!parts || typeof parts !== 'object' || Array.isArray(parts)) {
    return typeof legacy === 'string' && legacy
      ? { [LEGACY_DRAFT_PART]: { text: legacy, audit: null } }
      : {};
  }

  const drafts: Array<[string, SavedApplicationDraft]> = [];
  for (const [part, value] of Object.entries(parts)) {
    if (!value || typeof value.text !== 'string') continue;
    const audit = value.audit;
    const auditUsable = audit?.can_generate === true && typeof audit.provider === 'string'
      && Array.isArray(audit.warnings) && Array.isArray(audit.coverage) && Array.isArray(audit.paragraphs);
    if (auditUsable) {
      drafts.push([part, value]);
    } else if (value.text) {
      drafts.push([part, { text: value.text, audit: null }]);
    }
  }
  return Object.fromEntries(drafts);
}

/** Exact context matching avoids treating a different advert as the same component. */
export function applicationDraftKey(context: string, part: string): string {
  return JSON.stringify([context, part]);
}
