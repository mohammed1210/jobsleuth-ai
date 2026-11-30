"""Structured evidence-to-requirement matching with explainable fallback scoring."""

from __future__ import annotations

import re
from types import SimpleNamespace
from typing import Any

from lib.application_grounding import field_values
from lib.evidence_language import affirmative_action_clauses
from lib.transferable_capabilities import (
    requires_combined_accuracy_deadline,
    requires_personal_credential,
    transferable_action_support,
    transferable_requirement_gaps,
)

_STOPWORDS = {
    "able", "about", "across", "also", "and", "are", "been", "being", "can", "demonstrate",
    "for", "from", "have", "into", "must", "our", "required", "role", "that", "the", "their",
    "this", "through", "using", "with", "within", "work", "working", "you", "your",
}

_CONCEPTS: dict[str, set[str]] = {
    "analysis": {"analyse", "analyze", "analysis", "assess", "evaluate", "evidence", "information", "data"},
    "decision": {"decision", "decide", "judgement", "judgment", "recommend", "option", "risk", "tradeoff"},
    "stakeholder": {"stakeholder", "partner", "liaise", "consult", "engage", "relationship", "collaborate"},
    "communication": {"communicate", "communicated", "communicating", "communication", "brief", "explain", "present", "write", "wrote", "writing", "written", "report", "verbal"},
    "teamwork": {"team", "teamwork", "colleague", "collaborate", "cooperate", "support"},
    "leadership": {"lead", "leader", "leadership", "manage", "supervise", "coach", "delegate"},
    "improvement": {"improve", "improvement", "change", "streamline", "process", "efficiency", "innovation"},
    "delivery": {"deliver", "delivery", "deadline", "priority", "prioritise", "prioritize", "target", "outcome"},
    "investigation": {"investigate", "investigation", "fraud", "enquiry", "inquiry", "casework", "intelligence"},
    "customer": {"customer", "service", "user", "client", "quality", "complaint"},
    "planning": {"plan", "planning", "organise", "organize", "coordinate", "resource", "logistics"},
    "risk": {"risk", "safety", "security", "control", "mitigate", "contingency", "threat"},
    "authority": {"authority", "accountability", "accountable", "escalate", "escalation", "approval", "approve", "authorise", "authorize", "recommend"},
    "public_service": {"government", "regulatory", "regulator", "public", "operational", "enforcement", "border", "civil", "department"},
}


def _normalise_token(token: str) -> str:
    token = token.lower().strip(".,:;()[]{}!?\"'")
    for suffix in ("ing", "ed", "es", "s"):
        if len(token) > 6 and token.endswith(suffix):
            token = token[: -len(suffix)]
            break
    return token


def _tokens(value: str) -> set[str]:
    return {
        normalised
        for raw in re.findall(r"[A-Za-z0-9'-]+", value)
        if len((normalised := _normalise_token(raw))) > 2 and normalised not in _STOPWORDS
    }


def _concepts(value: str) -> set[str]:
    words = _tokens(value)
    found: set[str] = set()
    for concept, vocabulary in _CONCEPTS.items():
        vocab = {_normalise_token(item) for item in vocabulary}
        if words & vocab:
            found.add(concept)
    return found


def _card_text(card: Any) -> str:
    return " ".join(
        [
            str(getattr(card, "title", "") or ""),
            str(getattr(card, "situation", "") or ""),
            str(getattr(card, "task", "") or ""),
            *[str(value) for value in (getattr(card, "actions", []) or [])],
            str(getattr(card, "outcome", "") or ""),
            str(getattr(card, "reflection", "") or ""),
            str(getattr(card, "authority_context", "") or ""),
            *[str(value) for value in (getattr(card, "tags", []) or [])],
            *[str(value) for value in (getattr(card, "behaviours", []) or [])],
            *[str(value) for value in (getattr(card, "skills", []) or [])],
        ]
    ).strip()


def _quality(card: Any) -> float:
    checks = [
        bool(str(getattr(card, "situation", "") or "").strip()),
        bool(str(getattr(card, "task", "") or "").strip()),
        bool(getattr(card, "actions", []) or []),
        bool(str(getattr(card, "outcome", "") or "").strip()),
        bool(str(getattr(card, "authority_context", "") or "").strip()),
        bool(str(getattr(card, "reflection", "") or "").strip()),
    ]
    return sum(checks) / len(checks)


def _support_signals(requirement: str, card: Any) -> dict[str, Any]:
    wanted = _tokens(requirement)
    card_words = _tokens(_card_text(card))
    overlap = sorted(wanted & card_words)
    wanted_concepts = _concepts(requirement)
    card_concepts = _concepts(_card_text(card))
    concept_overlap = sorted(wanted_concepts & card_concepts)

    tags_text = " ".join([
        *[str(value) for value in (getattr(card, "skills", []) or [])],
        *[str(value) for value in (getattr(card, "behaviours", []) or [])],
        *[str(value) for value in (getattr(card, "tags", []) or [])],
    ])
    tag_overlap = sorted(wanted & _tokens(tags_text))

    action_text = " ".join(clause for action in field_values(card, "actions") for clause in affirmative_action_clauses(action))
    action_overlap = sorted(wanted & _tokens(action_text))
    outcome_overlap = sorted(wanted & _tokens(str(getattr(card, "outcome", "") or "")))
    authority_text = str(getattr(card, "authority_context", "") or "")
    authority_overlap = sorted(wanted & _tokens(authority_text))
    authority_concept_support = "authority" in wanted_concepts and "authority" in _concepts(authority_text)

    lexical_ratio = len(overlap) / max(1, min(len(wanted), 8))
    concept_ratio = len(concept_overlap) / max(1, len(wanted_concepts)) if wanted_concepts else 0.0
    quality = _quality(card)

    score = (
        min(1.0, lexical_ratio) * 26
        + min(1.0, concept_ratio) * 45
        + min(1.0, len(tag_overlap) / 2) * 10
        + min(1.0, len(action_overlap) / 2) * 10
        + min(1.0, len(outcome_overlap)) * 3
        + (15 if authority_concept_support else 0)
        + quality * 6
    )

    sparse_only = bool(overlap) and not (concept_overlap or tag_overlap or action_overlap or outcome_overlap or authority_overlap)
    if sparse_only:
        score = min(score, 39)

    return {
        "score": round(min(100.0, score), 1),
        "overlap": overlap,
        "concepts": concept_overlap,
        "tag_overlap": tag_overlap,
        "action_overlap": action_overlap,
        "outcome_overlap": outcome_overlap,
        "authority_overlap": authority_overlap,
        "authority_concept_support": authority_concept_support,
        "quality": round(quality, 2),
    }


def _strength(score: float) -> str:
    if score >= 72:
        return "strong"
    if score >= 48:
        return "partial"
    if score >= 24:
        return "weak"
    return "missing"


def requires_personal_management_scope(requirement: str) -> bool:
    """Return True only when the requirement asks for the candidate's own management scope."""
    return bool(
        re.search(
            r"\b(?:"
            r"management\s+(?:level|experience|responsibilit(?:y|ies))"
            r"|managerial(?:\s+(?:experience|responsibilit(?:y|ies)))?"
            r"|supervisory(?:\s+(?:experience|responsibilit(?:y|ies)))?"
            r"|supervision"
            r"|experience\s+as\s+(?:a\s+)?manager"
            r"|(?:people|team|staff)\s+(?:management|leadership)"
            r"|(?:manage|managing|lead|leading|supervise|supervising)\s+(?:a\s+)?(?:team|staff|people|employees|officers|direct\s+reports)"
            r")\b",
            requirement,
            flags=re.IGNORECASE,
        )
    )


def has_personal_management_scope(card: Any) -> bool:
    """Require evidence that the candidate personally managed people.

    Management verbs only count when they govern a team, staff, reports or a
    comparable group of people. Managing risks, cases, projects or operations
    therefore cannot bypass a people-management requirement.
    """
    values = [
        str(getattr(card, "task", "") or ""),
        *[str(value) for value in (getattr(card, "actions", []) or [])],
        str(getattr(card, "authority_context", "") or ""),
    ]
    person_scope = r"(?:team(?:\s+members)?|staff|people|employees|officers|colleagues|direct\s+reports|reports)"
    prefix = r"(?:^|[.!?]\s+|\bI\s+)(?:(?:have|had)\s+|(?:was|am)\s+responsible\s+for\s+)?"
    direct_management = re.compile(
        prefix
        + r"(?:managed?|managing|led|lead|leading|supervised?|supervising|coached?|coaching)\s+"
        + r"(?:(?:a|an|the|my|our)\s+)?(?:\d+\s+)?"
        r"(?:(?!(?:with|for|alongside|on|of|to|by|from|and|who|while|under|without)\b)[A-Za-z-]+\s+){0,3}"
        + person_scope
        + r"\b",
        flags=re.IGNORECASE,
    )
    delegated_to_people = re.compile(
        prefix
        + r"(?:delegated?|delegating)\b(?:\s+[A-Za-z0-9'-]+){0,5}\s+to\s+"
        + r"(?:(?:a|an|the|my|our)\s+)?"
        + person_scope
        + r"\b",
        flags=re.IGNORECASE,
    )
    return any(
        direct_management.search(value) or delegated_to_people.search(value)
        for text in values
        for value in affirmative_action_clauses(text)
    )


def requires_school_setting_experience(requirement: str) -> bool:
    """Detect a *specific* direct-experience requirement, not general school knowledge.

    A requirement such as "leadership experience within a primary school setting"
    cannot be fulfilled by unrelated operations leadership.
    """
    return bool(
        re.search(r"\b(?:experience|worked|working|employed|taught)\b", requirement, re.I)
        and re.search(
            r"\b(?:within|in|at)\s+(?:(?:a|an|the)\s+)?(?:primary|secondary)\s+schools?\b",
            requirement, re.I,
        )
    )


def has_school_setting_experience(card: Any, requirement: str = "") -> bool:
    """Require an explicit school-setting work example, not generic transferable skills."""
    title = str(getattr(card, "title", "") or "")
    task = str(getattr(card, "task", "") or "")
    actions = [str(v) for v in (getattr(card, "actions", []) or [])]
    situation = str(getattr(card, "situation", "") or "")
    authority = str(getattr(card, "authority_context", "") or "")
    # A school is named as the candidate's role/workplace, or their actions
    # explicitly describe working in that type of school.
    kinds = re.findall(r"\b(primary|secondary)\s+schools?\b", requirement.casefold())
    setting = rf"(?:{'|'.join(dict.fromkeys(kinds)) if kinds else 'primary|secondary'})\s+schools?"
    if re.search(rf"\b{setting}\b", title, re.I):
        return True
    workplace_action = re.compile(
        r"\b(?:worked|working|taught|teaching|led|managed|supervised|coached|supported)\b"
        rf"[^.!?\n]{{0,100}}\b{setting}\b", re.I,
    )
    personal_role = re.compile(
        r"\b(?:I\s+(?:was|am|served|held|worked|taught|led)\b|my\s+(?:role|position)\s+(?:was|at)\b)"
        rf"[^.!?\n]{{0,120}}\b{setting}\b", re.I,
    )
    facts = [task, situation, authority, *actions]
    return any(workplace_action.search(value) or personal_role.search(value) for value in facts)


def _explicit_criterion_parts(requirement: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in re.split(
        r"\s+(?:and|as well as)\s+(?=(?:(?:the\s+)?ability\s+to|experience\s+(?:of|in|with)|knowledge\s+of)\b)",
        requirement, flags=re.I,
    ))


def independent_criterion_parts(requirement: str) -> tuple[str, ...]:
    """Identify clauses with an explicit new capability or experience requirement."""
    explicit = _explicit_criterion_parts(requirement)
    if len(explicit) > 1:
        return explicit
    # Shared "ability to" applies to two parallel action verbs. Connective
    # phrases such as "with staff and families" do not start another action.
    if re.match(r"\s*(?:the\s+)?ability\s+to\b", requirement, re.I):
        first, *rest = re.split(
            r"\s+and\s+(?=(?:administer|analyse|assess|audit|check|communicate|deliver|explain|"
            r"interpret|lead|maintain|manage|operate|prepare|prescribe|review|supervise|verify)\s)",
            requirement, flags=re.I,
        )
        return first, *(f"ability to {part}" for part in rest)
    return explicit


def distributable_criterion_parts(requirement: str) -> tuple[str, ...]:
    """Limit cross-card proof to self-contained capabilities without a shared episode or scope."""
    parts = _explicit_criterion_parts(requirement)
    if not 2 <= len(parts) <= 3:
        return ()
    if not re.match(r"^(?:(?:the\s+)?ability\s+to|experience|knowledge\s+of)\b", parts[0], re.I):
        return ()
    if (requires_personal_credential(requirement) or requires_personal_management_scope(requirement)
            or requires_school_setting_experience(requirement)
            or requires_combined_accuracy_deadline(requirement)):
        return ()
    if re.search(r"\b(?:same|both|together|simultaneously|while|that|those|these|such|it|them)\b", requirement, re.I):
        return ()
    return parts


def _specific_personal_action(requirement: str, card: Any) -> bool:
    """Recognise the same concrete verb/object pair in a completed first-person action."""
    requested = re.fullmatch(
        r"\s*(?:experience(?:\s+(?:in|of|with))?|ability\s+to)\s+([a-z-]+)\s+([a-z -]+?)\s*[.!]?",
        requirement, re.I,
    )
    if not requested or re.search(r"\b(?:and|or|without)\b", requested[2], re.I):
        return False
    wanted = [_normalise_token(word) for word in re.findall(r"[a-z-]+", requested[2], re.I)
              if word.lower() not in _STOPWORDS | {"a", "an"}]
    # A generic action/object or credential label is insufficient.
    if len(wanted) < 2 or len(wanted) > 6:
        return False
    if requested[1].casefold() in {"hold", "possess", "have", "maintain"} and re.search(
        r"\b(?:licen[cs]e|credentials?|registration|clearance)\b", requested[2], re.I,
    ):
        return False
    verb = _normalise_token(requested[1])
    for action in field_values(card, "actions"):
        for clause in affirmative_action_clauses(action):
            evidence = re.match(r"^\s*I\s+([a-z-]+)\s+([^,]+)", clause, re.I)
            if not evidence or not evidence[1].casefold().endswith("ed"):
                continue
            if verb != _normalise_token(evidence[1]):
                continue
            direct_object = re.split(r"\b(?:and|or|with|without|alongside|by|for|about|regarding)\b", evidence[2], maxsplit=1, flags=re.I)[0]
            words = [_normalise_token(word) for word in re.findall(r"[a-z-]+", direct_object, re.I)]
            if any(words[start:start + len(wanted)] == wanted for start in range(min(len(words), 4))):
                return True
    return False


def complete_action_support(requirement: str, card: Any) -> str | None:
    """A complete capability proof can make evidence strong independently of wording overlap."""
    if requires_personal_credential(requirement):
        return None
    if not field_values(card, "outcome") or not (field_values(card, "task") or field_values(card, "situation")):
        return None
    if transferable_requirement_gaps(requirement, card):
        return None
    parts = independent_criterion_parts(requirement)
    if len(parts) > 1:
        proofs = [complete_action_support(part, card) for part in parts]
        return "demonstrating each stated capability" if all(proofs) else None

    actions = field_values(card, "actions")
    owned_actions = SimpleNamespace(actions=actions)
    school = requires_school_setting_experience(requirement)
    if school and not has_school_setting_experience(card, requirement):
        return None
    if has_personal_management_scope(owned_actions):
        people_scope = r"(?:team|staff|people|employees|officers|direct reports)"
        if re.fullmatch(
            rf"(?:experience(?:\s+of|\s+in)?\s+)?(?:{people_scope}\s+(?:management|leadership|supervision)"
            rf"|(?:managing|leading|supervising)\s+(?:a\s+)?{people_scope})[.!]?", requirement, re.I,
        ):
            return "personally managing, leading or supervising staff"
        if school and re.fullmatch(
            r"(?:significant\s+)?(?:successful\s+)?leadership\s+experience\s+(?:in|within|at)\s+"
            r"(?:a\s+)?(?:primary|secondary)\s+schools?(?:\s+setting)?[.!]?", requirement, re.I,
        ):
            return "personally leading colleagues in the required school setting"
    if (not school and not requires_personal_management_scope(requirement)
            and _specific_personal_action(requirement, card)):
        return "performing the specified action on the relevant subject"

    transferable = transferable_action_support(requirement, card)
    return transferable[1] if transferable and transferable[0] >= 72 else None


def deterministic_match(requirement: str, card: Any) -> dict[str, Any]:
    signals = _support_signals(requirement, card)
    score = signals["score"]
    # Lexical fallback misses skills expressed as real administrative actions
    # (rosters, auditing, shifting priorities). Only use an action-grounded
    # floor, never a bare skill label or an inferred qualification.
    proof = complete_action_support(requirement, card)
    transferable = None if proof else transferable_action_support(requirement, card)
    if proof:
        score = max(score, 75.0)
    elif transferable is not None:
        score = max(score, transferable[0])

    # Scope-sensitive management requirements must be supported by the candidate's
    # own management/leadership actions, not merely by words such as "security",
    # "operations" or references to senior management in the surrounding context.
    management_requirement = requires_personal_management_scope(requirement)
    has_management_scope = has_personal_management_scope(card)
    if management_requirement and not has_management_scope:
        score = min(score, 39.0)
    school_setting_gap = requires_school_setting_experience(requirement) and not has_school_setting_experience(card, requirement)
    if school_setting_gap:
        score = min(score, 39.0)
    transferable_gaps = transferable_requirement_gaps(requirement, card)
    if len(independent_criterion_parts(requirement)) > 1 and not proof:
        transferable_gaps.append("Which example demonstrates each explicitly stated part of this requirement?")
    if transferable_gaps:
        score = min(score, 69.0)

    credential = requires_personal_credential(requirement)
    if credential:
        score = 0.0
    strength = _strength(score)
    has_actions = any(clause for action in field_values(card, "actions") for clause in affirmative_action_clauses(action))
    has_outcome = bool(str(getattr(card, "outcome", "") or "").strip())
    if strength == "strong" and not (has_actions and has_outcome):
        strength = "partial"
        score = min(score, 69.0)

    support_parts: list[str] = []
    if proof and strength == "strong":
        support_parts.append("recorded personal actions demonstrate " + proof)
    elif transferable is not None and score >= transferable[0]:
        support_parts.append("recorded personal actions demonstrate " + transferable[1])
    if signals["concepts"]:
        support_parts.append("related capability: " + ", ".join(signals["concepts"][:3]))
    if signals["action_overlap"]:
        support_parts.append("personal actions align with: " + ", ".join(signals["action_overlap"][:4]))
    if signals["authority_concept_support"]:
        support_parts.append("recorded authority and escalation context supports the requirement")
    if signals["outcome_overlap"]:
        support_parts.append("the recorded outcome supports the requirement")
    if signals["tag_overlap"]:
        support_parts.append("explicit evidence labels align")
    if not support_parts and signals["overlap"]:
        support_parts.append("limited wording overlap only")

    gaps: list[str] = []
    if not has_actions:
        gaps.append("Personal actions are not recorded clearly enough.")
    if not has_outcome:
        gaps.append("Outcome or impact is not recorded.")
    if management_requirement and not has_management_scope:
        gaps.append("The evidence does not demonstrate management or supervisory responsibility at the required level.")
    if school_setting_gap:
        gaps.append("The evidence does not establish experience working in the required primary or secondary school setting.")
    gaps.extend(transferable_gaps)
    if signals["concepts"] == [] and strength != "missing" and not proof and not (transferable and score >= transferable[0]):
        gaps.append("The evidence does not clearly demonstrate the underlying capability, only related wording.")
    if strength == "missing":
        gaps.append("No sufficiently relevant evidence is recorded for this requirement.")

    why = "; ".join(support_parts) if support_parts else "No meaningful support found in this Evidence Card."
    if school_setting_gap:
        why = "Some transferable skills may overlap, but the required school-setting experience is not evidenced."
    if credential:
        why = "A qualification, licence or registration needs explicit candidate confirmation."
        gaps = [why]
    confidence = round(min(0.96, 0.48 + (signals["quality"] * 0.2) + (abs(score - 50) / 100)), 2)

    return {
        "strength": strength,
        "score": round(score, 1),
        "confidence": confidence,
        "why": why,
        "gaps": gaps[:3],
        "supporting_facts": [],
        "signals": {
            "concepts": signals["concepts"],
            "matched_terms": signals["overlap"][:8],
            "evidence_quality": signals["quality"],
            "transferable_capability": (
                proof if strength == "strong" and proof
                else transferable[1] if transferable and score >= transferable[0] else None
            ),
        },
    }


def rank_evidence(requirement: str, cards: list[Any]) -> list[tuple[Any, dict[str, Any]]]:
    ranked = [(card, deterministic_match(requirement, card)) for card in cards]
    return sorted(ranked, key=lambda item: item[1]["score"], reverse=True)
