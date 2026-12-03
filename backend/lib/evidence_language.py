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
_FIRST_PERSON_ACTION = re.compile(r"\bI\s+(?:(?:then|later|also|[a-z]+ly)\s+){0,4}([a-z]+)\b", re.I)
_NEW_FIRST_PERSON_CLAUSE = re.compile(r"(?:,\s*|\s+)(?:and|but|whereas)\s+(?=I\s+)", re.I)
# A comma-delimited "which" modifier about an object can carry its own
# negation. Leave modifiers mentioning an explicit candidate unchanged.
_WHICH_QUALIFIER = re.compile(r",\s*which\b[^,]+", re.I)
_CANDIDATE_SUBJECT = re.compile(r"\bI\b", re.I)
# This bounded outcome modifier describes the limit, not the candidate's action.
_WITHOUT_EXCEEDING_QUALIFIER = re.compile(
    r"\s+without\s+exceeding\b[^,]*?(?=,|$|\s+(?:and|but|whereas|or)\b)",
    re.I,
)
_BOUNDARY = re.compile(r"[.!?;\n]+")
_COORDINATOR = re.compile(r",\s*(?:and\s+)?|\s+and\s+", re.I)
_HEAD = re.compile(r"^(?:(i)\s+)?(?:(?:then|personally|directly)\s+)*([a-z]+)(?:\s+(.*))?$", re.I)
_IRREGULAR = {"led", "made", "took", "set", "gave", "held", "oversaw", "wrote", "ran", "sent"}
_SUBORDINATE_ACTOR = {"asked", "told", "watched", "observed", "heard", "helped", "had", "let"}


def has_negation(text: str) -> bool:
    return bool(_NEGATION.search(text))


def affirmative_action_clauses(text: str) -> Iterator[str]:
    """Exclude clauses with governed negation before deriving positive evidence."""
    for clause in _BOUNDARY.split(text):
        action = _ABSENT_ERRORS.sub("", clause).strip()
        if action and not has_negation(action):
            yield action


def owned_authority_verbs(text: str, verbs: set[str], *, allow_fragments: bool = False) -> set[str]:
    """Follow explicit first-person chains only while their subject is clear."""
    found = set()
    for sentence in affirmative_action_clauses(text):
        owned = False
        for index, fragment in enumerate(_COORDINATOR.split(sentence)):
            head = _HEAD.match(fragment.strip())
            if not head:
                owned = False
                continue
            subject, verb, obj = head.groups()
            verb = verb.casefold()
            obj = obj or ""
            finite = verb.endswith("ed") or verb in _IRREGULAR
            inherited = owned and finite and not obj.lower().startswith("by ")
            fragment_owned = allow_fragments and index == 0 and finite and not obj.lower().startswith("by ")
            if verb in verbs and (subject or inherited or fragment_owned):
                found.add(verb)
            # A new actor, reported/observed action, or an unfinished verb
            # phrase cannot carry candidate ownership into the next clause.
            owned = bool((subject and (finite or verb in verbs) or inherited or fragment_owned)
                         and verb not in _SUBORDINATE_ACTOR)
    return found


def _without_unrelated_negation(match: re.Match[str]) -> str:
    qualifier = match[0]
    return "" if has_negation(qualifier) and not _CANDIDATE_SUBJECT.search(qualifier) else qualifier


def claimed_authority_verbs(text: str, verbs: set[str]) -> set[str]:
    """Find generated first-person claims even after an introductory phrase."""
    claimed = set()
    for clause in _NEW_FIRST_PERSON_CLAUSE.split(text):
        for sentence in _BOUNDARY.split(clause):
            # Exclude this unrelated qualifier, but retain independently
            # coordinated actions and any subsequent explicit candidate clause.
            candidate = _WHICH_QUALIFIER.sub(_without_unrelated_negation, sentence)
            candidate = _WITHOUT_EXCEEDING_QUALIFIER.sub("", candidate)
            for action in affirmative_action_clauses(candidate):
                first_person_actions = list(_FIRST_PERSON_ACTION.finditer(action))
                if not first_person_actions:
                    continue
                # A following explicit first-person verb can be direct even when
                # the opening phrase also mentions something the candidate did.
                claimed.update(match[1].casefold() for match in first_person_actions if match[1].casefold() in verbs)
                first_verb = first_person_actions[0].start(1)
                claimed.update(owned_authority_verbs(f"I {action[first_verb:]}", verbs))
    return claimed
