"""Conservative polarity and first-person action recognition for recorded facts."""

import re
from collections.abc import Iterator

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
_CONDITION = r"(?:if|unless|provided that|as long as|in case|whether)"
_ADJUNCT = r"(?:because|since|as|though|although|even though|when|while|before|after|until|once|which|despite|without)"
_CLAUSE_JOIN = re.compile(
    rf"\s*(,?\s*\b{_CONDITION}\b|,?\s*\b{_ADJUNCT}\b|,?\s*\b(?:and|but|or|nor|whereas|yet)\b|,)\s*",
    re.I,
)
_CONDITIONAL_JOIN = re.compile(_CONDITION, re.I)
_ADJUNCT_JOIN = re.compile(_ADJUNCT, re.I)
_FIRST_PERSON = re.compile(r"\bI(?:\s+|$)", re.I)
_INTRO = re.compile(r"^(?:at|during|for|in|on|throughout|with)\b", re.I)
_CONTRAST = {"but", "whereas", "yet"}
_MODAL_WORD = r"(?:can|could|may|might|must|shall|should|will|would)(?:n't)?"
_MODAL = re.compile(rf"^{_MODAL_WORD}\b", re.I)
_NEGATED_ARGUMENT = re.compile(r"^(?:no|neither|nor|none|not (?:a|any|one))\b", re.I)
_MODIFIER = r"(?:then|later|also|still|already|ever|just|myself|[a-z]+ly)"
_POLARITY = r"(?:not(?!\s+only\b)|never|no longer)"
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
_PASSIVE_BY_ME = re.compile(
    rf"(?P<subject>.+?)\s+(?P<modal>{_MODAL_WORD}\s+)?(?P<aux>(?:{_POLARITY}\s+)?"
    rf"(?:(?:was|were|is|are)(?:n't)?|(?:has|have|had)(?:n't)?\s+"
    rf"(?:(?:{_MODIFIER}|{_POLARITY})\s+)*been))\s+"
    rf"(?:(?:{_MODIFIER}|(?P<negation>{_POLARITY}))\s+)*(?P<verb>[a-z]+)\s+"
    rf"(?:{_MODIFIER}\s+)*by me(?:\s+.*)?$",
)
_OPENING_PARTICIPLE = re.compile(r"^[a-z]+ing\b")
_IRREGULAR = {"led", "made", "took", "set", "gave", "held", "oversaw", "wrote", "ran", "sent"}
_SUBORDINATE_ACTOR = {"asked", "told", "watched", "observed", "heard", "helped", "had", "let", "said"}


def has_negation(text: str) -> bool:
    return bool(_NEGATION.search(text))


def affirmative_action_clauses(text: str) -> Iterator[str]:
    """Exclude clauses with governed negation before deriving positive evidence."""
    for clause in _BOUNDARY.split(text):
        action = _ABSENT_ERRORS.sub("", clause).strip()
        if action and not has_negation(action):
            yield action


def _first_person_verbs(
    text: str, verbs: set[str], *, allow_fragments: bool, generated: bool,
) -> set[str]:
    """Track the subject and polarity of each predicate, including shared subjects."""
    found = set()
    for sentence in _BOUNDARY.split(text.lower().replace("’", "'")):
        parts = _CLAUSE_JOIN.split(sentence.strip())
        # Ownership and negation can carry through a coordination, but an
        # adjunct has its own predicate. A comma can close that adjunct.
        main = (False, "")
        embedded = None
        conditional = False
        for index in range(0, len(parts), 2):
            clause = parts[index].strip()
            join = parts[index - 1] if index else ""
            relation = join.lstrip(", ")
            next_relation = parts[index + 1].lstrip(", ") if index + 1 < len(parts) else ""
            if join.startswith(",") and relation in _CONTRAST:
                conditional = False
            conditional |= bool(_CONDITIONAL_JOIN.fullmatch(relation))
            adjunct = bool(_ADJUNCT_JOIN.fullmatch(relation))
            if not clause or conditional:
                continue

            subject = _FIRST_PERSON.search(clause)
            opening = clause[:subject.start()] if subject else ""
            after_opening = bool(not parts[0] and adjunct and _OPENING_PARTICIPLE.match(opening))
            explicit = bool(subject and (
                not opening or generated or after_opening or _INTRO.match(opening)
            ))
            adjunct = adjunct and not after_opening
            predicate = clause[subject.end():] if subject and explicit else clause
            continuing_embedded = embedded is not None and not join.startswith(",") and not explicit
            guarded = _CONDITIONAL_JOIN.fullmatch(next_relation)
            passive = _PASSIVE_BY_ME.fullmatch(clause)
            if passive and (not explicit or generated):
                # Generated prose can assert an embedded handoff or approval
                # even when its main predicate is a different personal action.
                embedded_assertion = (not explicit or (
                    not _MODAL.match(predicate) and not has_negation(passive["subject"])
                ))
                if (embedded_assertion and passive["verb"] in verbs and not guarded and not passive["modal"]
                        and not passive["negation"] and not _PREDICATE_NEGATION.search(passive["aux"])
                        and not _NEGATED_ARGUMENT.match(passive["subject"])):
                    found.add(passive["verb"])
            if passive and not explicit:
                # An agent in a passive predicate does not become the subject
                # of the next coordinated predicate.
                if adjunct or continuing_embedded:
                    embedded = (False, "")
                else:
                    main, embedded = (False, ""), None
                continue
            if explicit and not adjunct and not predicate:
                # The subject can precede a comma-delimited modifier.
                main, embedded = (True, ""), None
                continue

            owned, negated_chain = embedded if continuing_embedded else main
            if _MODAL.match(predicate):
                if not adjunct:
                    main = (False, "")
                continue

            head = _PREDICATE.fullmatch(predicate)
            if not head:
                if not adjunct:
                    main = (False, "")
                continue
            verb = head["verb"]
            obj = head["object"] or ""
            inflected = verb.endswith("ed") or verb in _IRREGULAR
            # Bare clauses may be a shorthand source action or a coordinated
            # verb, never an agent introduced by a passive 'by' phrase.
            continuation = owned and not adjunct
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
                  and not _NEW_ACTION.match(predicate) and (relation == "or" or not inflected or negated_chain == "finite")):
                scope = negated_chain
            local_negation = scope or _NEGATED_ARGUMENT.match(obj)
            if candidate and verb in verbs and not local_negation and not guarded:
                found.add(verb)

            chain = (bool(candidate and (inflected or head["aux"] or verb in verbs)
                          and verb not in _SUBORDINATE_ACTOR), scope)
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
    return _first_person_verbs(text, verbs, allow_fragments=allow_fragments, generated=False)


def claimed_authority_verbs(text: str, verbs: set[str]) -> set[str]:
    """Check generated first-person claims even after introductory prose."""
    return _first_person_verbs(text, verbs, allow_fragments=False, generated=True)
