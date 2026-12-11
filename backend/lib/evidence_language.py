"""Conservative polarity and first-person action recognition for recorded facts."""

import re
from collections.abc import Iterator
from typing import NamedTuple

_NEGATION = re.compile(r"\b(?:not|never|no|neither|nor|without)\b|\b\w+n['’]t\b", re.I)
# These modifiers describe an absent error after an action. Remove the
# modifier, leaving the original action intact for polarity and ownership.
_ABSENT_ERRORS = re.compile(
    r"\s+without\s+(?:any\s+)?(?:errors?|mistakes?|discrepancies)(?=\s*(?:[,;]|$)|\s+and\b)"
    r"|\s*(?:,\s*)?\band\s+(?:I\s+)?(?:found|detected|identified)\s+no\s+"
    r"(?:errors?|mistakes?|discrepancies)(?=\s*(?:[,;]|$)|\s+and\b)",
    re.I,
)
_BOUNDARY = re.compile(r"[.!?;\n]+")
_CONDITION = r"(?:if|unless|provided that|as long as|whether)"
_PRECAUTION = "in case"
_ADJUNCT = r"(?:because|since|as|though|although|even though|when|while|before|after|until|once|which|despite|without)"
_CLAUSE_PUNCTUATION = ",:—–"
_RELATIVE_SUBJECTS = {"which", "that", "who"}
_PASSIVE_AUXILIARY = r"(?:was|were|is|are|be|has|have|had)(?:n't)?"
_RECIPIENT_COORDINATORS = {"and", "or", "as well as", "along with", "together with"}
_CLAUSE_JOIN = re.compile(
    rf"\s*([{_CLAUSE_PUNCTUATION}]?\s*\b(?:{_CONDITION}|{_PRECAUTION}|as well as|along with|together with|"
    rf"{_ADJUNCT}|and|but|or|nor|whereas|yet)\b|"
    rf"[{_CLAUSE_PUNCTUATION}]?\s*\b(?:that|who)\b(?=\s+{_PASSIVE_AUXILIARY}\b)|"
    rf"[{_CLAUSE_PUNCTUATION}])\s*",
    re.I,
)
_CONDITIONAL_JOIN = re.compile(_CONDITION, re.I)
_ADJUNCT_JOIN = re.compile(_ADJUNCT, re.I)
_FIRST_PERSON = re.compile(r"\bI(?:\s+|$)", re.I)
_INTRO = re.compile(r"^(?:at|during|for|in|on|throughout|with)\b", re.I)
_CONTRAST = {"but", "whereas", "yet"}
_MODAL_WORD = r"(?:can|could|may|might|must|shall|should|will|would)(?:n't)?"
_NEGATED_ARGUMENT = re.compile(r"^(?:no|neither|nor|none|not (?:a|any|one))\b", re.I)
_MODIFIER = r"(?:then|later|also|still|already|ever|just|myself|[a-z]+ly)"
_POLARITY = r"(?:not(?!\s+only\b)|never|no longer)"
_MODAL = re.compile(rf"^(?:(?:{_MODIFIER}|{_POLARITY})\s+)*{_MODAL_WORD}\b", re.I)
_PREDICATE = re.compile(
    rf"(?:(?:{_MODIFIER}|not only|{_POLARITY})\s+)*"
    rf"(?:(?P<aux>do(?:es)?|did|ha(?:ve|s|d))(?:\s+|n't\s+))?"
    rf"(?:(?:{_MODIFIER}|{_POLARITY})\s+)*"
    r"(?P<verb>[a-z]+)\b(?:\s+(?P<object>.*))?$",
    re.I,
)
_PREDICATE_NEGATION = re.compile(rf"\b{_POLARITY}\b|n't\b", re.I)
_NEW_ACTION = re.compile(r"^(?:then|later|subsequently|afterwards)\b")
_FINITE_WORD = re.compile(r"\b[a-z]+(?:ed|n't)\b")
_OTHER_SUBJECT = re.compile(r"^(?:the|this|that|my|our|it|he|she|we|they|you)\b")
_PASSIVE = re.compile(
    rf"(?P<subject>.+?)\s+(?P<modal>(?:{_MODIFIER}\s+)*{_MODAL_WORD}\s+)?"
    rf"(?P<aux>(?:(?:{_MODIFIER}|{_POLARITY})\s+)*"
    rf"(?:(?:was|were|is|are)(?:n't)?|(?P<bare_be>be)|(?:(?P<bare_have>have)|has|had)(?:n't)?\s+"
    rf"(?:(?:{_MODIFIER}|{_POLARITY})\s+)*been))\s+"
    rf"(?P<predicate>.+)$",
)
_BY_ME = re.compile(
    rf"^(?:to\s+(?:(?!(?:by|no|not|never|without)\b)[a-z0-9'-]+\s+)+)?"
    rf"(?:{_MODIFIER}\s+)*by me\b",
)
_OPENING_PARTICIPLE = re.compile(r"^[a-z]+ing\b")
_IRREGULAR = {"led", "made", "took", "set", "gave", "held", "oversaw", "wrote", "ran", "sent"}
_SUBORDINATE_ACTOR = {"asked", "told", "watched", "observed", "heard", "helped", "had", "let", "said"}
_TARGET_BOUNDARY = re.compile(r"\b(?:to|from|at|during|with|for|by|on|in|afterwards|later|yesterday|today|then|only)\b")
_DETERMINER = re.compile(r"^(?:(?:the|a|an|my|our|this|that|these|those)\s+)+")
_TRAILING_TIME = re.compile(r"\s+(?:this|that|the following|the previous) (?:morning|afternoon|evening|day)$")
_FOLLOWING_PREDICATE = re.compile(
    r"^(?:the|a|an|my|our|their)\s+(?:[a-z'-]+\s+){1,4}[a-z]+ed\s+"
    r"(?:the|a|an|it|them|my|our|their)\b|^(?:it|we|they|he|she|who)\s+\w+",
)
_PARTICIPIAL_ADJUNCT = re.compile(r"^[a-z]+ing\s+(?:the|a|an|it|them|this|these|those|my|our)\b")


class PersonalAction(NamedTuple):
    verb: str
    target: str
    recipients: frozenset[str] = frozenset()


def _action_target(phrase: str, antecedent: str = "") -> str:
    """Preserve the named object, leaving adjuncts outside its identity."""
    words = " ".join(re.findall(r"[a-z0-9'-]+", phrase.casefold()))
    target = _DETERMINER.sub("", _TARGET_BOUNDARY.split(words, maxsplit=1)[0].strip())
    target = _TRAILING_TIME.sub("", target)
    if target in {"it", "them", "this", "that", "those", "these"}:
        return antecedent
    if target and words.startswith("the ") and antecedent.endswith(f" {target}"):
        return antecedent
    return target


class _PassiveScope(NamedTuple):
    subject_negated: bool
    verb_negated: bool
    hypothetical: bool


class _Chain(NamedTuple):
    candidate_subject: bool = False
    active_negation: str = ""
    active_hypothetical: bool = False
    passive: _PassiveScope | None = None
    target: str = ""


def has_negation(text: str) -> bool:
    return bool(_NEGATION.search(text))


def affirmative_action_clauses(text: str) -> Iterator[str]:
    """Exclude clauses with governed negation before deriving positive evidence."""
    for clause in _BOUNDARY.split(text):
        action = _ABSENT_ERRORS.sub("", clause).strip()
        if action and not has_negation(action):
            yield action


def _passive_scope(passive: re.Match[str], first_person: re.Match[str] | None) -> _PassiveScope:
    subject = passive["subject"]
    reporting_uncertainty = False
    if first_person and subject != "i":
        # The noun phrase inside an embedded passive follows the reporting
        # predicate. Inspect its determiner independently of matrix polarity.
        matrix_text = subject[first_person.end():]
        matrix = _PREDICATE.fullmatch(matrix_text)
        reporting_uncertainty = (not matrix or bool(_MODAL.match(matrix_text))
                                 or bool(_PREDICATE_NEGATION.search(matrix_text[:matrix.end("verb")])))
        if matrix:
            subject = (matrix["object"] or "").removeprefix("that ")
    return _PassiveScope(
        subject_negated=bool(_NEGATED_ARGUMENT.match(subject)),
        verb_negated=bool(_PREDICATE_NEGATION.search(passive["aux"])),
        hypothetical=bool(passive["modal"]) or reporting_uncertainty,
    )


def _past_form(verb: str) -> bool:
    return verb.endswith("ed") or verb in _IRREGULAR


def _recipient_list(phrase: str, parts: list[str], index: int) -> tuple[frozenset[str], int]:
    """Keep a coordinated destination list attached to its handoff predicate."""
    destination = re.split(r"\bto\s+", phrase, maxsplit=1)
    first = _action_target(destination[1].removeprefix("both ")) if len(destination) == 2 else ""
    if not first:
        return frozenset(), index
    recipients = {first}
    while index + 2 < len(parts):
        join = parts[index + 1].strip()
        item = parts[index + 2].strip()
        relation = join.lstrip(", ")
        if relation == "but" and item.startswith("also "):
            item = item.removeprefix("also ")
        elif join != "," and relation not in _RECIPIENT_COORDINATORS:
            break
        head = _PREDICATE.fullmatch(item)
        perfect_participle = _PREDICATE.fullmatch(item[7:]) if item.startswith("having ") else None
        # A new personal/finite predicate begins a clause, not a destination.
        if (not item or _FIRST_PERSON.search(item) or _MODAL.match(item)
                or _FOLLOWING_PREDICATE.match(item) or (head and (head["aux"] or _past_form(head["verb"])))
                or (join == "," and (_PARTICIPIAL_ADJUNCT.match(item) or (
                    perfect_participle and _past_form(perfect_participle["verb"])
                )))):
            break
        destination = _action_target(item.removeprefix("to "))
        if not destination:
            break
        recipients.add(destination)
        index += 2
    return frozenset(recipients), index


def personal_actions(
    text: str, verbs: set[str], *, allow_fragments: bool, generated: bool,
    quote_span: tuple[int, int] | None = None, collect_recipients: bool = False,
) -> set[PersonalAction]:
    """Read candidate actions in context and optionally limit their asserted spans."""
    found = set()
    for sentence in re.finditer(r"[^.!?;\n]+", text.lower().replace("’", "'")):
        parts = _CLAUSE_JOIN.split(sentence[0])
        offsets = []
        cursor = 0
        for part in parts:
            position = sentence[0].index(part, cursor)
            offsets.append(sentence.start() + position)
            cursor = position + len(part)

        recipient_end = -1

        def record(index: int, predicate: str, head: re.Match[str], target: str,
                   recipients: frozenset[str], last: int) -> None:
            if not generated and any(join.strip().lstrip(", ") == "or" for join in parts[index + 1:last:2]):
                return
            start = offsets[index] + len(parts[index].rstrip()) - len(predicate) + head.start("verb")
            end = offsets[last] + len(parts[last].rstrip())
            if quote_span is None or (quote_span[0] <= start and end <= quote_span[1]):
                found.add(PersonalAction(head["verb"], target, recipients))

        # Ownership and negation can carry through a coordination, but an
        # adjunct has its own predicate. Punctuation can close that adjunct.
        main = _Chain()
        embedded = None
        conditional = False
        precaution = False
        for index in range(0, len(parts), 2):
            if index <= recipient_end:
                continue
            clause = parts[index].strip()
            join = parts[index - 1] if index else ""
            relation = join.lstrip(_CLAUSE_PUNCTUATION + " ")
            next_relation = parts[index + 1].lstrip(_CLAUSE_PUNCTUATION + " ") if index + 1 < len(parts) else ""
            punctuation = bool(join and join[0] in _CLAUSE_PUNCTUATION)
            precaution = relation == _PRECAUTION or (precaution and not punctuation)
            if punctuation and relation in _CONTRAST:
                conditional = False
            conditional |= bool(_CONDITIONAL_JOIN.fullmatch(relation))
            relative = relation in _RELATIVE_SUBJECTS
            adjunct = relative or bool(_ADJUNCT_JOIN.fullmatch(relation))
            if not clause or conditional or precaution:
                continue

            subject = _FIRST_PERSON.search(clause)
            opening = clause[:subject.start()] if subject else ""
            after_opening = bool(not parts[0] and adjunct and _OPENING_PARTICIPLE.match(opening))
            explicit = bool(subject and (
                not opening or generated or after_opening or _INTRO.match(opening)
            ))
            adjunct = adjunct and not after_opening
            predicate = clause[subject.end():] if subject and explicit else clause
            continuing_embedded = embedded is not None and not punctuation and not explicit
            guarded = _CONDITIONAL_JOIN.fullmatch(next_relation)
            prior = embedded if continuing_embedded else main
            # The relative pronoun serves as the passive subject after the
            # clause boundary has separated it from the main predicate.
            passive = _PASSIVE.fullmatch(f"{relation} {clause}" if relative else clause)
            direct_passive = bool(passive and (not explicit or passive["subject"] == "i"))
            passive_continuation = bool(not explicit and not adjunct and prior.passive)
            shared_auxiliary = None
            if passive_continuation:
                shared_auxiliary = _PASSIVE.fullmatch(f"it {clause}")
                if shared_auxiliary and shared_auxiliary["subject"] == "it":
                    passive = shared_auxiliary
                else:
                    shared_auxiliary = None
            if (passive and (direct_passive or generated)) or passive_continuation:
                passive_predicate = passive["predicate"] if passive else clause
                passive_head = _PREDICATE.fullmatch(passive_predicate)
                if passive_head and _past_form(passive_head["verb"]):
                    scope = _passive_scope(passive, subject if explicit else None) if passive else prior.passive
                    if shared_auxiliary:
                        # A repeated bare auxiliary still depends on the
                        # original finite auxiliary for tense and modality.
                        nonfinite = bool(shared_auxiliary["bare_be"] or shared_auxiliary["bare_have"])
                        scope = scope._replace(
                            subject_negated=prior.passive.subject_negated,
                            hypothetical=scope.hypothetical or (nonfinite and prior.passive.hypothetical),
                            verb_negated=scope.verb_negated or (
                                nonfinite and relation not in _CONTRAST and prior.passive.verb_negated
                            ),
                        )
                    patient = passive["subject"] if passive and not shared_auxiliary else ""
                    if relative:
                        antecedent = parts[index - 2].strip()
                        patient = re.split(r"\b(?:for|in|of)\b", antecedent)[-1].strip()
                        head = _PREDICATE.fullmatch(re.sub(r"^i\s+", "", patient))
                        if antecedent.startswith("i ") and patient == antecedent and head:
                            patient = head["object"] or ""
                    elif passive and explicit and patient != "i":
                        matrix = _PREDICATE.fullmatch(patient[subject.end():])
                        patient = (matrix["object"] or "").removeprefix("that ") if matrix else ""
                    target = _action_target(patient, prior.target) if patient else prior.target
                    negated_antecedent = relative and _NEGATED_ARGUMENT.match(parts[index - 2].strip())
                    verb_negated = (
                        (scope.verb_negated and (passive or relation not in _CONTRAST))
                        or bool(_PREDICATE_NEGATION.search(passive_predicate[:passive_head.end("verb")]))
                        or relation == "nor"
                    )
                    passive_object = passive_head["object"] or ""
                    recipients, last = frozenset(), index
                    if collect_recipients and passive_head["verb"] in verbs:
                        recipients, last = _recipient_list(passive_object, parts, index)
                    # The passive agent can follow the whole destination list.
                    agent_phrase = " ".join([passive_object, *parts[index + 1:last + 1]]).replace(",", " ")
                    if (passive_head["verb"] in verbs and _BY_ME.match(agent_phrase)
                            and (generated or not ({relation, next_relation} & {"or"}))
                            and not (guarded or negated_antecedent or scope.subject_negated
                                     or scope.hypothetical or verb_negated)):
                        record(index, passive_predicate, passive_head, target, recipients, last)
                        recipient_end = last
                    if direct_passive or passive_continuation:
                        # Coordination can share the patient and modality.
                        # The agent must be specified for each passive verb.
                        chain = _Chain(passive=scope._replace(verb_negated=verb_negated), target=target)
                        if adjunct or continuing_embedded:
                            embedded = chain
                        else:
                            main, embedded = chain, None
                        continue
            if explicit and not adjunct and not predicate:
                # The subject can precede a comma-delimited modifier.
                main, embedded = _Chain(candidate_subject=True), None
                continue

            if _MODAL.match(predicate):
                chain = _Chain(candidate_subject=explicit or (not adjunct and prior.candidate_subject),
                               active_hypothetical=True)
                if adjunct or continuing_embedded:
                    embedded = chain
                else:
                    main, embedded = chain, None
                continue

            head = _PREDICATE.fullmatch(predicate)
            if not head:
                if not adjunct:
                    main = _Chain()
                continue
            verb = head["verb"]
            obj = head["object"] or ""
            inflected = _past_form(verb)
            # Bare clauses may be a shorthand source action or a coordinated
            # verb, never an agent introduced by a passive 'by' phrase.
            continuation = prior.candidate_subject and not adjunct
            bare = ((continuation and (inflected or head["aux"] or verb in verbs))
                    or (allow_fragments and index == 0 and inflected))
            candidate = explicit or (bare and not obj.startswith("by "))
            # An auxiliary can introduce a direct verb or a noun phrase. In
            # the latter case it cannot transfer ownership to an embedded verb.
            if head["aux"] in {"have", "has", "had"} and not inflected:
                verb = head["aux"]
            scope = ""
            if _PREDICATE_NEGATION.search(predicate[:head.end("verb")]) or relation == "nor":
                scope = "base" if head["aux"] in {"do", "does", "did"} else "finite"
            elif (continuation and not explicit and not head["aux"] and relation not in _CONTRAST
                  and not _NEW_ACTION.match(predicate)
                  and (relation == "or" or not inflected or prior.active_negation == "finite")):
                scope = prior.active_negation
            local_negation = scope or _NEGATED_ARGUMENT.match(obj)
            finite = head["aux"] != "have" if head["aux"] else inflected
            hypothetical = (continuation and not explicit and prior.active_hypothetical
                            and (relation not in _CONTRAST or not finite))
            target = _action_target(obj, prior.target if candidate else "")
            if (candidate and verb in verbs and (generated or not ({relation, next_relation} & {"or"}))
                    and not (local_negation or guarded or hypothetical)):
                recipients, last = _recipient_list(obj, parts, index) if collect_recipients else (frozenset(), index)
                record(index, predicate, head, target, recipients, last)
                recipient_end = last

            chain = _Chain(
                candidate_subject=bool(candidate and (inflected or head["aux"] or verb in verbs)
                                       and verb not in _SUBORDINATE_ACTOR),
                active_negation=scope,
                active_hypothetical=hypothetical,
                target=target if candidate else "",
            )
            if adjunct:
                # A nonfinite modifier has no new subject. An embedded finite
                # clause may own the next unpunctuated coordinated predicate.
                has_subject = explicit or (relation != "without" and (
                    _OTHER_SUBJECT.match(clause) or _FINITE_WORD.search(clause)
                ))
                embedded = chain if has_subject else None
            elif continuing_embedded:
                embedded = chain
            else:
                main, embedded = chain, None
    return found


def owned_authority_verbs(text: str, verbs: set[str], *, allow_fragments: bool = False) -> set[str]:
    """Read affirmative authority from the recorded candidate's own actions."""
    return {claim.verb for claim in personal_actions(text, verbs, allow_fragments=allow_fragments, generated=False)}


def claimed_authority_verbs(text: str, verbs: set[str]) -> set[str]:
    """Check generated first-person claims even after introductory prose."""
    return {claim.verb for claim in personal_actions(text, verbs, allow_fragments=False, generated=True)}
