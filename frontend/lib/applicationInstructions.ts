import type { ApplicationType } from '@/lib/applicationBuilderApi';

export type ApplicationPart = {
  id: string;
  kind: 'statement' | 'cover_letter' | 'criteria' | 'behaviour';
  label: string;
  wordLimit: number | null;
  behaviourName?: string;
};

export type ApplicationInstructions = {
  roleTitle: string;
  organisation: string;
  applicationType: ApplicationType;
  applicationTypeLabel: string;
  wordLimit: number | null;
  requiredDocuments: string[];
  applicationParts: ApplicationPart[];
  /** True when an advertised document requirement or application form field was identified. */
  applicationFormatConfirmed: boolean;
  /** True when a word limit was actually found in the vacancy text. */
  wordLimitConfirmed: boolean;
  leadQuestion: string | null;
};

const cleanLines = (text: string) => text
  .split(/\r?\n/)
  .map((line) => line.trim())
  .filter(Boolean);

const statementPattern = 'personal\\s+statement|supporting\\s+statement|statement\\s+of\\s+suitability';
const coverLetterPattern = 'cover(?:ing)?\\s+letter';
const allDocumentNames = 'CV|curriculum\\s+vitae|' + statementPattern + '|' + coverLetterPattern;
const countPattern = '([1-9],\\d{3}|\\d{1,4})';
const limitPattern = '(?:(?:maximum(?:\\s+of)?|up\\s+to|no\\s+more\\s+than)\\s+' + countPattern + '\\s+words\\b'
  + '|word\\s+limit\\s*[:\\-]?\\s*' + countPattern + '\\b(?!,\\d)(?:\\s+words\\b)?'
  + '|' + countPattern + '\\s+words\\s+(?:maximum|max)\\b)';
const instructionClauses = (text: string) => text.split(/(?<=[.!?;])\s+|\r?\n+/).map((clause) => clause.trim());
const limitFromMatch = (match: RegExpMatchArray) => Number((match[1] ?? match[2] ?? match[3]).replace(',', ''));

function scopedLimits(text: string, documentPattern: string, direct = false): Set<number> {
  const source = '\\b(?:' + documentPattern + ')\\b\\s*(?:[,:(–-]\\s*)?(?:of\\s+)?' + limitPattern;
  const pattern = new RegExp(source, 'gi');
  const heading = new RegExp('^(?:[-•]\\s*)?' + source + '\\s*\\)?\\s*\\.?$', 'i');
  return new Set(instructionClauses(text).flatMap((clause) => {
    if (/^(?:[-•]\s*)?behaviours?\s*:/i.test(clause)) return [];
    if (hasNegatedDocumentInstruction(clause, documentPattern)
        || (!heading.test(clause) && !hasExplicitDocumentRequest(clause, documentPattern, direct))) return [];
    return [...clause.matchAll(pattern)].map(limitFromMatch);
  }));
}

function validUnambiguousLimit(limits: Set<number>): number | null {
  const [value] = limits;
  return limits.size === 1 && value >= 1 && value <= 5000 ? value : null;
}

function firstMatch(text: string, patterns: RegExp[]): string | null {
  for (const pattern of patterns) {
    const match = text.match(pattern);
    if (match?.[1]) return match[1].trim();
  }
  return null;
}

function hasNegatedDocumentInstruction(text: string, documentPattern: string): boolean {
  const segments = text
    .split(/(?<=[.!?;])\s+|\r?\n+|[,;]\s*(?=(?:instead|but|however)\b)|\s+(?=(?:instead|but|however)\b)|\s+and\s+(?=(?:(?:do\s+not|don't|must\s+not|should\s+not)\s+)?(?:submit|provide|include|attach|upload|complete)\b)/i)
    .map((segment) => segment.replace(/^(?:instead|but|however)\s*,?\s*/i, '').trim())
    .filter(Boolean);

  let sawNegatedMention = false;
  let sawPositiveAction = false;

  const documentMention = new RegExp(`(?:${documentPattern})\\b`, 'i');
  const requirementNegation = new RegExp(
    `(?:${documentPattern})\\b\\s*(?:(?:is|are)\\s*)?(?:not\\s+required|not\\s+necessary|optional)\\b`,
    'i',
  );

  const knownDocument = '(?:' + allDocumentNames + ')';
  const documentSeparator = '(?:\\s*,\\s*(?:(?:and|or)\\s+)?|\\s+(?:and|or)\\s+)';
  const documentObject = `(?:(?:an?|the|your)\\s+)?${knownDocument}`;
  const documentObjectList = `(?:either\\s+)?${documentObject}(?:${documentSeparator}${documentObject})*`;
  const actionVerb = '(?:submit|provide|include|attach|upload|complete)';
  const passiveActionVerb = '(?:submitted|provided|included|attached|uploaded|completed)';

  const negatedAction = new RegExp(
    `(?:(?:do\\s+not|don't|must\\s+not|should\\s+not)\\s+${actionVerb}|(?:you\\s+)?(?:do|does)\\s+not\\s+(?:need|have)\\s+to\\s+${actionVerb}|(?:you\\s+)?(?:will\\s+)?not\\s+be\\s+(?:required|expected|needed)\\s+to\\s+${actionVerb}|(?:you\\s+)?(?:are|is)\\s+not\\s+(?:required|expected|needed)\\s+to\\s+${actionVerb})\\s+(${documentObjectList})`,
    'ig',
  );
  const positiveAction = new RegExp(
    `${actionVerb}\\s+(${documentObjectList})`,
    'ig',
  );
  const passivePositiveAction = new RegExp(
    `(${documentObjectList})\\s+(?:(?:must|should)\\s+be|(?:is|are)\\s+required\\s+to\\s+be)\\s+${passiveActionVerb}\\b`,
    'ig',
  );
  const listRequirementNegation = new RegExp(
    `(${documentObjectList})\\s+(?:is|are)\\s+(?:optional|not\\s+required|not\\s+necessary)\\b`,
    'ig',
  );
  const leadingNoRequirement = new RegExp(
    `\\bno\\s+(${documentObjectList})\\s+(?:is|are)\\s+(?:required|necessary)\\b`,
    'ig',
  );

  for (const segment of segments) {
    if (!documentMention.test(segment)) continue;

    if (requirementNegation.test(segment)) {
      sawNegatedMention = true;
    }

    listRequirementNegation.lastIndex = 0;
    for (const match of segment.matchAll(listRequirementNegation)) {
      if (documentMention.test(match[1] ?? '')) {
        sawNegatedMention = true;
      }
    }

    leadingNoRequirement.lastIndex = 0;
    for (const match of segment.matchAll(leadingNoRequirement)) {
      if (documentMention.test(match[1] ?? '')) {
        sawNegatedMention = true;
      }
    }

    // Remove fully-negated action phrases before looking for affirmative
    // instructions. Otherwise a phrase such as "not required to submit a CV"
    // would also be rediscovered as the bare positive substring "submit a CV".
    let positiveCandidate = segment;
    negatedAction.lastIndex = 0;
    positiveCandidate = positiveCandidate.replace(negatedAction, (match, objectList: string) => {
      if (documentMention.test(objectList ?? '')) {
        sawNegatedMention = true;
      }
      return ' '.repeat(match.length);
    });

    positiveAction.lastIndex = 0;
    for (const match of positiveCandidate.matchAll(positiveAction)) {
      const objectList = match[1] ?? '';
      if (documentMention.test(objectList)) {
        sawPositiveAction = true;
      }
    }

    passivePositiveAction.lastIndex = 0;
    for (const match of positiveCandidate.matchAll(passivePositiveAction)) {
      const objectList = match[1] ?? '';
      if (documentMention.test(objectList)) {
        sawPositiveAction = true;
      }
    }
  }

  // Neutral references must not override an explicit prohibition. If the
  // advert also contains a genuine positive action for the same document,
  // keep it as required.
  return sawNegatedMention && !sawPositiveAction;
}

function hasExplicitDocumentRequest(text: string, documentPattern: string, direct = false): boolean {
  // A passing mention of a CV, cover letter or statement is not an instruction.
  const document = '(?:' + documentPattern + ')';
  const nearAction = new RegExp(
    (direct
      ? '^(?:[-•]\\s*)?(?:(?:how to apply|to apply)[, :]+)?(?:please\\s+|you\\s+(?:must|should|need to|are required to)\\s+)?'
      : '\\b')
      + '(?:submit|provide|include|attach|upload|complete|prepare|write|send|supply)\\b'
      + (direct
        ? '\\s+(?:(?:an?|the|your)\\s+)?(?:(?:CV|curriculum\\s+vitae|' + coverLetterPattern + ')'
          + '(?:\\s*\\(\\s*' + limitPattern + '\\s*\\)|\\s+(?:of\\s+)?' + limitPattern + ')?'
          + '(?:\\s*,\\s*(?:and\\s+)?|\\s+(?:and|plus)\\s+)(?:(?:an?|the|your)\\s+)?)*'
        : '[^.!?\\n]{0,95}')
      + document + '\\b',
    'i',
  );
  const explicitlyRequired = new RegExp(
    document + '\\s+(?:is|will be|must be)\\s+(?:required|needed|submitted|uploaded|provided|included)\\b',
    'i',
  );
  const specificallyAsked = new RegExp(
    '\\b(?:you (?:must|should|need to|are required to)|we (?:require|ask for|expect))\\s+(?:\\w+\\s+){0,8}' + document,
    'i',
  );
  if (direct) return instructionClauses(text).some((clause) => nearAction.test(clause) || explicitlyRequired.test(clause));
  return nearAction.test(text) || explicitlyRequired.test(text) || specificallyAsked.test(text);
}

function hasRequiredAtsDocumentField(text: string, documentPattern: string): boolean {
  if (!/indicates a required field/i.test(text)) return false;
  const requiredField = new RegExp('^(?:' + documentPattern + ')\\s*\\*\\s*$', 'i');
  return cleanLines(text).some((line) => requiredField.test(line));
}

function hasOptionalAtsDocumentField(text: string, documentPattern: string): boolean {
  if (!/indicates a required field/i.test(text)) return false;
  const lines = cleanLines(text);
  const optionalField = new RegExp(`^(?:${documentPattern})\\s*$`, 'i');
  const requiredField = new RegExp(`^(?:${documentPattern})\\s*\\*\\s*$`, 'i');
  return lines.some((line) => optionalField.test(line)) && !lines.some((line) => requiredField.test(line));
}

export function detectApplicationInstructions(vacancyText: string): ApplicationInstructions {
  const text = vacancyText.trim();
  const lines = cleanLines(text);

  const explicitTitle = firstMatch(text, [
    /(?:^|\n)Job title\s*\n\s*([^\n]+)/i,
    /(?:^|\n)Role title\s*\n\s*([^\n]+)/i,
    /\bis seeking (?:an?\s+)?(?:experienced\s+)?([^,.\n]{3,100}?)\s+to\s+join\b/i,
  ]);

  const genericLeadLine = /^(?:skip to content|job details|here['’]s how the job details align with your profile\.?|pay|job type|shift and schedule|location|estimated commute|job address|benefits|pulled from the full job description|full job description|about the role|home office logo|details|reference number|salary|contents|about the job)$/i;
  const roleTitle = explicitTitle || lines.find((line) => !genericLeadLine.test(line)) || '';

  const explicitOrganisationCandidate = firstMatch(text, [
    /(?:^|\n)(?:Organisation|Employer|Department)\s*\n\s*([^\n]+)/i,
    /(?:^|\n)([A-Z][^,\n]{2,100}),[^\n]{0,160}\bis seeking\b/i,
    /(?:^|\n)At\s+([A-Z][A-Za-z0-9&'’.,\- ]{1,80}),\s+(?:our|we)\b/i,
    /(?:^|\n)([A-Z][A-Za-z0-9&'’.,\- ]{1,80})\s+is\s+(?:the|a|an)\b/i,
  ]);
  const genericOrganisationSubject = /^(?:(?:the|this|our|your)\s+)?(?:role|job|position|location|team|company)$/i;
  const explicitOrganisation = explicitOrganisationCandidate && !genericOrganisationSubject.test(explicitOrganisationCandidate.trim())
    ? explicitOrganisationCandidate.trim()
    : '';
  const fallbackOrganisation = lines.find(
    (line, index) => index > 0
      && !genericOrganisationSubject.test(line.trim())
      && /home office|nhs|council|university|department|agency|service|company|limited|ltd\.?$/i.test(line),
  ) || '';
  const organisation = explicitOrganisation || fallbackOrganisation.trim();

  const personalStatementMentioned = /personal statement/i.test(text);
  const personalStatementNegated = hasNegatedDocumentInstruction(text, 'personal\\s+statement');
  const personalStatementOptionalField = hasOptionalAtsDocumentField(text, 'personal\\s+statement');
  const personalStatement = personalStatementMentioned && !personalStatementNegated;
  const personalStatementRequired = personalStatement && !personalStatementOptionalField
    && (hasExplicitDocumentRequest(text, 'personal\\s+statement')
      || hasRequiredAtsDocumentField(text, 'personal\\s+statement'));
  const supportingStatements = [
    { pattern: 'supporting\\s+statement', label: 'Supporting statement', document: 'Supporting Statement' },
    { pattern: 'statement\\s+of\\s+suitability', label: 'Statement of suitability', document: 'Statement of Suitability' },
  ].map((statement) => {
    const optional = hasOptionalAtsDocumentField(text, statement.pattern);
    const required = !optional && !hasNegatedDocumentInstruction(text, statement.pattern)
      && (hasExplicitDocumentRequest(text, statement.pattern, true)
        || hasRequiredAtsDocumentField(text, statement.pattern));
    return { ...statement, optional, required };
  }).filter((statement) => statement.required || statement.optional);
  const supportingStatement = supportingStatements[0];
  const statementPresent = personalStatement || Boolean(supportingStatement);
  const statementLabel = personalStatement
    ? personalStatementOptionalField ? 'Personal statement (optional)' : 'Personal statement'
    : supportingStatement
      ? supportingStatement.label + (supportingStatement.optional ? ' (optional)' : '')
      : 'Statement of suitability';
  const criteriaResponse = /essential criteria response|criteria response/i.test(text);
  const coverLetterMentioned = /cover(?:ing)? letter/i.test(text);
  const coverLetterNegated = hasNegatedDocumentInstruction(text, 'cover(?:ing)?\\s+letter');
  const coverLetterOptionalField = hasOptionalAtsDocumentField(text, 'cover(?:ing)?\\s+letter');
  const coverLetter = coverLetterMentioned && !coverLetterNegated;
  const coverLetterRequired = coverLetter && !coverLetterOptionalField
    && (hasExplicitDocumentRequest(text, 'cover(?:ing)?\\s+letter')
      || hasRequiredAtsDocumentField(text, 'cover(?:ing)?\\s+letter'));
  const applicationType: ApplicationType = criteriaResponse
    ? 'criteria_response'
    : statementPresent
      ? 'statement_of_suitability'
      : coverLetter
        ? 'cover_letter'
        : 'statement_of_suitability';
  const applicationTypeLabel = criteriaResponse
      ? 'Essential criteria response'
      : applicationType === 'cover_letter'
        ? coverLetterOptionalField ? 'Cover letter (optional)' : 'Cover letter'
        : statementLabel;

  const statementLimits = new Set<number>([
    ...(personalStatementRequired || personalStatementOptionalField ? scopedLimits(text, 'personal\\s+statement') : []),
    ...supportingStatements.flatMap((statement) => [...scopedLimits(text, statement.pattern, true)]),
  ]);
  const coverLimits = coverLetterRequired || coverLetterOptionalField ? scopedLimits(text, coverLetterPattern) : new Set<number>();
  const criteriaLimits = criteriaResponse ? scopedLimits(text, '(?:essential\\s+)?criteria\\s+response') : new Set<number>();
  const primaryLimits = applicationType === 'cover_letter' ? coverLimits
    : applicationType === 'criteria_response' ? criteriaLimits : statementLimits;
  const standaloneLimit = new RegExp('^' + limitPattern + '\\.?$', 'i');
  // A separate sentence may introduce the questions for the requested
  // statement. Restrict this to an explicit adjacent document instruction
  // and a question-introduction phrase, not arbitrary mentions of word counts.
  const questionIntroLimit = new RegExp(
    '^in\\s+' + limitPattern + ',?\\s+please\\s+(?:carefully\\s+)?(?:consider|address|answer)\\s+(?:the\\s+)?(?:following questions|questions below)\\.?$', 'i',
  );
  const standaloneLimits = new Set<number>();
  const draftableDocuments = Number(statementPresent) + Number(coverLetter) + Number(criteriaResponse);
  const clauses = text.split(/\r?\n/).flatMap((line, lineIndex) =>
    instructionClauses(line).filter(Boolean).map((clause) => ({ clause, lineIndex })),
  );
  if (draftableDocuments === 1) {
    const primaryPattern = applicationType === 'cover_letter' ? coverLetterPattern
      : applicationType === 'criteria_response' ? '(?:essential\\s+)?criteria\\s+response' : statementPattern;
    const documentInClause = new RegExp('\\b(?:' + allDocumentNames + '|(?:essential\\s+)?criteria\\s+response)\\b', 'gi');
    const primaryDocument = new RegExp('^(?:' + primaryPattern + ')$', 'i');
    for (let index = 1; index < clauses.length; index++) {
      const current = clauses[index];
      const match = current.clause.match(standaloneLimit)
        || (applicationType === 'statement_of_suitability' ? current.clause.match(questionIntroLimit) : null);
      const previous = clauses[index - 1];
      // Only an adjacent instruction for this document can own a
      // standalone limit. After a list, recognise only a same-line suffix
      // for the final document when it does not already have a named cap.
      if (!match || !hasExplicitDocumentRequest(previous.clause, primaryPattern)
          || hasNegatedDocumentInstruction(previous.clause, primaryPattern)) continue;
      const documents = [...previous.clause.matchAll(documentInClause)].map(([name]) => name);
      const owner = documents.at(-1);
      if (owner && primaryDocument.test(owner) && (documents.length === 1
          || (current.lineIndex === previous.lineIndex && !primaryLimits.size))) {
        standaloneLimits.add(limitFromMatch(match));
      }
    }
  }
  const wordLimit = validUnambiguousLimit(new Set([...primaryLimits, ...standaloneLimits]));

  const requiredDocuments: string[] = [];
  const applicationParts: ApplicationPart[] = [];

  applicationParts.push({
    id: applicationType === 'criteria_response' ? 'criteria-response' : applicationType === 'cover_letter' ? 'cover-letter' : 'main-statement',
    kind: applicationType === 'criteria_response' ? 'criteria' : applicationType === 'cover_letter' ? 'cover_letter' : 'statement',
    label: applicationTypeLabel,
    wordLimit,
  });

  // Some adverts request more than one drafted document. Keep each as its own
  // selectable component instead of only listing the second document as metadata.
  if (statementPresent && applicationType !== 'statement_of_suitability') {
    applicationParts.push({
      id: 'main-statement',
      kind: 'statement',
      label: statementLabel,
      wordLimit: validUnambiguousLimit(statementLimits),
    });
  }
  if (coverLetter && applicationType !== 'cover_letter') {
    applicationParts.push({
      id: 'cover-letter',
      kind: 'cover_letter',
      label: 'Cover letter',
      wordLimit: validUnambiguousLimit(coverLimits),
    });
  }
  const cvMentioned = /\b(?:a\s+)?CV\b/i.test(text);
  const cvNegated = hasNegatedDocumentInstruction(text, '(?:a\\s+)?CV');
  if (cvMentioned && !cvNegated && /application process|asked to complete|submit|sift|scored/i.test(text)) {
    requiredDocuments.push('CV');
  }
  if (personalStatementRequired) requiredDocuments.push('Personal Statement');
  for (const statement of supportingStatements) {
    if (statement.required) requiredDocuments.push(statement.document);
  }

  if (coverLetterRequired) requiredDocuments.push('Cover Letter');

  // Civil Service vacancies can require one or more separately-scored behaviour
  // examples in addition to the CV/personal statement. Preserve the behaviour
  // name and its own word budget so the user does not mistake it for part of the
  // main statement allowance.
  const behaviourPattern = /Behaviour(?:s)?\s*:\s*([^\n(]+?)\s*\(\s*maximum\s+([1-9]\d{0,3})\s+words\s*\)/gi;
  for (const match of text.matchAll(behaviourPattern)) {
    const behaviourName = match[1]?.trim();
    const behaviourLimit = Number(match[2]);
    if (!behaviourName || !Number.isFinite(behaviourLimit)) continue;
    requiredDocuments.push(`Behaviour: ${behaviourName} (${behaviourLimit} words)`);
    applicationParts.push({
      id: `behaviour-${behaviourName.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`,
      kind: 'behaviour',
      label: `Behaviour: ${behaviourName}`,
      wordLimit: behaviourLimit,
      behaviourName,
    });
  }

  // The employer explicitly labels the initial sift question. Preserve the
  // full question, including follow-ups, rather than inferring a lead criterion.
  const explicitLeadQuestions = cleanLines(text).flatMap((line) => {
    const match = line.match(/^(?:[-•]\s*)?(.{10,1200}\?)\s*\(lead question\)\s*$/i);
    return match ? [match[1]] : [];
  });
  const uniqueLeadQuestions = [...new Set(explicitLeadQuestions)];
  const leadQuestion = personalStatementRequired && uniqueLeadQuestions.length === 1
    ? uniqueLeadQuestions[0] : null;
  return {
    leadQuestion,
    roleTitle,
    organisation,
    applicationType,
    applicationTypeLabel,
    wordLimit,
    requiredDocuments: [...new Set(requiredDocuments)],
    applicationFormatConfirmed: Boolean(
      personalStatementRequired || supportingStatement || coverLetterRequired || personalStatementOptionalField ||
      coverLetterOptionalField || (criteriaResponse && /\b(?:submit|provide|write|complete|answer)\b.{0,80}\bcriteria\b/i.test(text)),
    ),
    wordLimitConfirmed: wordLimit !== null,
    applicationParts: applicationParts.filter((part, index, parts) => parts.findIndex((candidate) => candidate.id === part.id) === index),
  };
}
