"""Conservative polarity and first-person action recognition for recorded facts."""

import re
from collections.abc import Iterator

_NEGATION = re.compile(r"\b(?:not|never|no|neither|nor|without)\b|\b\w+n['’]t\b", re.I)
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
        if (clause := clause.strip()) and not has_negation(clause):
            yield clause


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
